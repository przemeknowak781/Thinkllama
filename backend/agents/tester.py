"""Tester Agent responsible for executing generated code to validate runtime correctness."""

from __future__ import annotations

import ast
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, List, Set

from config import settings
from models import AgentType, CodeTestResult
from .base_agent import BaseAgent

logger = logging.getLogger(__name__)
TESTER_VENV_PATH = Path(__file__).resolve().parent.parent / ".cache" / "tester_venv"
IMPORT_NAME_ALIASES = {
    "pil": "pillow",
    "yaml": "pyyaml",
    "sklearn": "scikit-learn",
    "cv2": "opencv-python",
}


def _load_stdlib_modules() -> Set[str]:
    if hasattr(sys, "stdlib_module_names"):
        return {name.lower() for name in sys.stdlib_module_names}
    return {
        "__future__",
        "abc",
        "argparse",
        "asyncio",
        "base64",
        "collections",
        "csv",
        "datetime",
        "decimal",
        "functools",
        "hashlib",
        "heapq",
        "itertools",
        "json",
        "logging",
        "math",
        "os",
        "pathlib",
        "random",
        "re",
        "statistics",
        "string",
        "subprocess",
        "sys",
        "tempfile",
        "time",
        "typing",
        "uuid",
    }


STDLIB_MODULES = _load_stdlib_modules()


def normalize_dep_name(name: str) -> str:
    base = re.split(r"[<>=!~]", name, 1)[0]
    return base.split(".")[0].strip().lower()


def resolve_pip_name(dep: str) -> str:
    return IMPORT_NAME_ALIASES.get(dep, dep)


def is_stdlib_module(dep: str) -> bool:
    return normalize_dep_name(dep) in STDLIB_MODULES


class TesterAgent(BaseAgent):
    """Agent that runs generated code in a subprocess (best effort sandbox)."""

    def __init__(self, temperature: float = 0.0):
        super().__init__(
            agent_type=AgentType.TESTER,
            model_name=settings.verifier_model,  # not used for execution, kept for BaseAgent consistency
            temperature=temperature,
        )
        self.runtime_allowed_deps: Set[str] = set()
        self.runtime_blocked_deps: Set[str] = set()
        self.runtime_auto_install: Optional[bool] = None

    def _get_system_prompt(self) -> str:
        return (
            "You are a Tester Agent. Generate a compact test plan for Python code.\n"
            "Return ONLY raw JSON (no markdown) with keys:\n"
            '- "result_expr": Python expression that computes the main result for the task\n'
            '- "assertions": list of Python boolean expressions that must be True\n'
            '- "deps": optional list of external dependencies used by the code (import names)\n'
            '- "notes": short notes\n'
            '- "confidence": number 0-1\n\n'
            "Rules:\n"
            "- Do NOT redefine any functions/classes from the provided code.\n"
            "- Derive expected values from the TASK, not from the provided code.\n"
            "- Prefer deterministic assertions (types, lengths, exact values for small cases).\n"
            "- Prefer standard-library-only expectations; do NOT assume numpy/third-party libs exist.\n"
            "- If the task is a 'script' task, prefer validating observable artifacts (e.g. output file exists, header bytes) instead of guessing in-memory types.\n"
            "- Use __tester_result__ in assertions when helpful.\n"
            "- If external packages are required, list them in 'deps'.\n"
        )

    async def design_tests(self, task_description: str, code: str, language: str) -> Optional[Dict[str, Any]]:
        """Generate a test plan for the given task/code."""
        if language != "python":
            return None

        prompt = (
            "TASK:\n"
            f"{task_description}\n\n"
            "CODE:\n"
            "```python\n"
            f"{code}\n"
            "```\n\n"
            "Generate a test plan as strict JSON ONLY.\n"
            "The runner will evaluate result_expr and store it in __tester_result__.\n"
            "Provide assertions that validate the task requirements.\n"
            "Do NOT copy/redefine the code.\n"
        )

        response = await self.think(prompt)

        def parse_json_text(text: str) -> Dict[str, Any]:
            match = re.search(r"\{.*\}", text, re.DOTALL)
            json_text = match.group(0) if match else text
            return json.loads(json_text)

        try:
            payload = parse_json_text(response)
        except Exception as e:
            logger.warning(f"Tester failed to parse plan JSON: {e}")
            return None

        result_expr = str(payload.get("result_expr") or "").strip()
        assertions_raw = payload.get("assertions") or []
        if not isinstance(assertions_raw, list):
            assertions_raw = []
        assertions = [str(a).strip() for a in assertions_raw if str(a).strip()]
        deps_raw = payload.get("deps") or []
        if not isinstance(deps_raw, list):
            deps_raw = []
        deps = [str(d).strip() for d in deps_raw if str(d).strip()]

        if not result_expr and not assertions:
            return None

        # Guard against low-signal plans (common failure mode: constant result_expr + arbitrary assertions).
        numeric_expr = bool(re.fullmatch(r"[-+]?\d+(\.\d+)?", result_expr or ""))
        if numeric_expr and assertions:
            logger.warning("Tester produced a low-signal numeric plan; falling back to smoke-run")
            return None
        if any(("__tester_result__" in a) or ("isinstance" in a) or ("len(" in a) for a in assertions):
            if numeric_expr or not result_expr:
                logger.warning("Tester produced a low-signal assertion plan; falling back to smoke-run")
                return None

        notes = str(payload.get("notes") or "")
        confidence = payload.get("confidence")
        try:
            confidence = float(confidence) if confidence is not None else None
        except (TypeError, ValueError):
            confidence = None

        return {
            "result_expr": result_expr,
            "assertions": assertions,
            "deps": deps,
            "notes": notes,
            "confidence": confidence,
        }

    def _normalize_dep_list(self, deps: Optional[List[str]]) -> Set[str]:
        normalized: Set[str] = set()
        for dep in deps or []:
            name = normalize_dep_name(str(dep))
            if name and not is_stdlib_module(name):
                normalized.add(name)
        return normalized

    def _resolve_dependency_policy(self) -> Dict[str, Any]:
        base_allowed = self._normalize_dep_list(settings.tester_allowed_deps or [])
        base_blocked = self._normalize_dep_list(settings.tester_blocked_deps or [])
        allowed = base_allowed | self.runtime_allowed_deps
        blocked = base_blocked | self.runtime_blocked_deps
        auto_install = settings.tester_auto_install if self.runtime_auto_install is None else self.runtime_auto_install
        return {
            "auto_install": bool(auto_install),
            "allowed": sorted(allowed),
            "blocked": sorted(blocked),
            "runtime_allowed": sorted(self.runtime_allowed_deps),
            "runtime_blocked": sorted(self.runtime_blocked_deps),
        }

    def dependency_status(self) -> Dict[str, Any]:
        return self._resolve_dependency_policy()

    def update_dependency_policy(
        self,
        allow: Optional[List[str]] = None,
        block: Optional[List[str]] = None,
        auto_install: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if allow:
            normalized = self._normalize_dep_list(allow)
            self.runtime_allowed_deps.update(normalized)
            self.runtime_blocked_deps.difference_update(normalized)
        if block:
            normalized = self._normalize_dep_list(block)
            self.runtime_blocked_deps.update(normalized)
            self.runtime_allowed_deps.difference_update(normalized)
        if auto_install is not None:
            self.runtime_auto_install = bool(auto_install)
        return self._resolve_dependency_policy()

    def _ensure_venv(self, deps: List[str]) -> (str, List[str], List[str], Dict[str, str]):
        """Create/reuse persistent venv and install allowed deps."""
        python_exec_name = "python.exe" if os.name == "nt" else "python"
        installed: List[str] = []
        failed: List[str] = []
        errors: Dict[str, str] = {}
        TESTER_VENV_PATH.parent.mkdir(parents=True, exist_ok=True)
        python_exec = TESTER_VENV_PATH / ("Scripts" if os.name == "nt" else "bin") / python_exec_name

        if not python_exec.exists():
            subprocess.run([sys.executable, "-m", "venv", str(TESTER_VENV_PATH)], check=True)
            if not python_exec.exists():
                raise RuntimeError("Failed to create tester venv")

        pip_probe = subprocess.run(
            [str(python_exec), "-m", "pip", "--version"],
            capture_output=True,
            text=True,
        )
        if pip_probe.returncode != 0:
            subprocess.run(
                [str(python_exec), "-m", "ensurepip", "--upgrade"],
                capture_output=True,
                text=True,
                timeout=60,
            )

        base_args = ["-m", "pip", "install", "--disable-pip-version-check", "--no-input"]
        max_retries = max(0, int(getattr(settings, "tester_pip_retries", 1)))
        timeout_sec = max(10, int(getattr(settings, "tester_pip_timeout", 120)))

        for dep in deps:
            pip_name = resolve_pip_name(dep)
            show = subprocess.run(
                [str(python_exec), "-m", "pip", "show", pip_name],
                capture_output=True,
                text=True,
            )
            if show.returncode == 0:
                installed.append(dep)
                continue

            last_error = ""
            for attempt in range(max_retries + 1):
                proc = subprocess.run(
                    [str(python_exec), *base_args, pip_name],
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec,
                )
                if proc.returncode == 0:
                    installed.append(dep)
                    last_error = ""
                    break
                last_error = (proc.stderr or proc.stdout or "").strip()
                if attempt < max_retries:
                    continue
            if dep not in installed:
                logger.warning(f"Failed to install {dep}: {last_error[:300]}")
                failed.append(dep)
                if last_error:
                    errors[dep] = last_error[:600]

        return str(python_exec), installed, failed, errors

    def install_dependencies(self, deps: List[str]) -> Dict[str, Any]:
        normalized = sorted(self._normalize_dep_list(deps))
        policy = self._resolve_dependency_policy()
        allowed_deps = set(policy["allowed"])
        blocked_deps = set(policy["blocked"])
        allow_all = not allowed_deps
        blocked = sorted({dep for dep in normalized if dep in blocked_deps or (not allow_all and dep not in allowed_deps)})
        allowed = sorted([dep for dep in normalized if dep not in set(blocked)])
        if blocked:
            return {
                "status": "blocked",
                "requested": normalized,
                "blocked": blocked,
                "allowed": allowed,
            }
        if not allowed:
            return {
                "status": "noop",
                "requested": normalized,
                "installed": [],
            }
        python_exec, installed, failed, errors = self._ensure_venv(allowed)
        status = "ok" if not failed else "partial"
        return {
            "status": status,
            "requested": normalized,
            "installed": installed,
            "failed": failed,
            "errors": errors,
            "python": python_exec,
        }

    async def run_python(self, code: str, test_plan: Optional[Dict[str, Any]] = None, timeout: int = 10) -> CodeTestResult:
        """Execute Python code and capture output (demo + tests)."""
        python_exec_name = "python.exe" if os.name == "nt" else "python"

        def truncate_keep_tail(text: Optional[str], max_chars: int = 20000, tail_chars: int = 6000) -> Optional[str]:
            if text is None:
                return None
            if len(text) <= max_chars:
                return text
            marker = "\n...<truncated>...\n"
            if max_chars <= len(marker) + 10:
                return text[-max_chars:]
            tail_chars = min(tail_chars, max_chars - len(marker) - 10)
            head_chars = max_chars - tail_chars - len(marker)
            if head_chars <= 0:
                return text[-max_chars:]
            return text[:head_chars] + marker + text[-tail_chars:]

        def detect_deps(src: str) -> List[str]:
            deps = set()
            try:
                tree = ast.parse(src)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            if alias.name:
                                deps.add(alias.name.split(".")[0])
                    elif isinstance(node, ast.ImportFrom):
                        if node.level and node.level > 0:
                            continue
                        if node.module:
                            deps.add(node.module.split(".")[0])
            except SyntaxError:
                for match in re.findall(r"^\s*import\s+([A-Za-z0-9_\.]+)", src, re.MULTILINE):
                    deps.add(match.split(".")[0])
                for match in re.findall(r"^\s*from\s+([A-Za-z0-9_\.]+)\s+import", src, re.MULTILINE):
                    deps.add(match.split(".")[0])
            normalized = set()
            for dep in deps:
                dep_name = normalize_dep_name(dep)
                if dep_name and not is_stdlib_module(dep_name):
                    normalized.add(dep_name)
            return sorted(normalized)

        def check_imports(python_exec: str, deps: List[str]) -> List[str]:
            if not deps:
                return []
            payload = json.dumps(deps)
            script = (
                "import importlib.util\n"
                "import json\n"
                f"deps = json.loads({payload!r})\n"
                "missing = [d for d in deps if importlib.util.find_spec(d) is None]\n"
                "print(json.dumps(missing))\n"
            )
            try:
                proc = subprocess.run(
                    [python_exec, "-c", script],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            except Exception:
                return deps
            if proc.returncode != 0:
                return deps
            try:
                missing = json.loads(proc.stdout.strip() or "[]")
                if isinstance(missing, list):
                    return [str(d).strip() for d in missing if str(d).strip()]
            except Exception:
                return deps
            return []

        code_deps = detect_deps(code)
        plan_deps_raw = test_plan.get("deps", []) if test_plan else []
        plan_deps = sorted(self._normalize_dep_list(plan_deps_raw))
        deps = sorted(set(code_deps) | set(plan_deps))

        policy = self._resolve_dependency_policy()
        allowed_deps = set(policy["allowed"])
        blocked_deps = set(policy["blocked"])
        auto_install_enabled = policy["auto_install"]
        allow_all = not allowed_deps
        blocked = sorted({dep for dep in deps if dep in blocked_deps or (not allow_all and dep not in allowed_deps)})
        blocked_set = set(blocked)
        allowed = sorted([dep for dep in deps if dep not in blocked_set])

        if blocked:
            message = "Dependencies blocked: " + ", ".join(blocked)
            logger.warning(message)
            return CodeTestResult(
                passed=False,
                return_code=None,
                stdout=None,
                stderr=message,
                duration_ms=None,
                language="python",
                note="Dependency blocked",
                test_code=(json.dumps(test_plan, ensure_ascii=False)[:4000] if test_plan else None),
                result=None,
                metadata={
                    "deps_requested": deps,
                    "deps_blocked": blocked,
                    "deps_allowed": allowed,
                },
            )

        python_exec = sys.executable
        installed_deps: List[str] = []
        failed_deps: List[str] = []
        pip_errors: Dict[str, str] = {}
        missing_deps: List[str] = []
        use_auto_install = bool(allowed and auto_install_enabled)

        if allowed and not use_auto_install:
            if TESTER_VENV_PATH.exists():
                python_exec = str(TESTER_VENV_PATH / ("Scripts" if os.name == "nt" else "bin") / python_exec_name)
            missing_deps = check_imports(python_exec, allowed)
        else:
            try:
                if allowed:
                    python_exec, installed_deps, failed_deps, pip_errors = self._ensure_venv(allowed)
                elif TESTER_VENV_PATH.exists():
                    python_exec = str(TESTER_VENV_PATH / ("Scripts" if os.name == "nt" else "bin") / python_exec_name)
            except Exception as e:
                logger.warning(f"Venv/deps setup failed: {e}")
                failed_deps = allowed

        if use_auto_install:
            missing_deps = [dep for dep in allowed if dep not in installed_deps]

        if failed_deps or missing_deps:
            message_parts = []
            if failed_deps:
                message_parts.append(f"failed install: {', '.join(sorted(set(failed_deps)))}")
            if missing_deps:
                message_parts.append(f"missing: {', '.join(sorted(set(missing_deps)))}")
            if pip_errors and use_auto_install:
                compact_errors = []
                for dep, err in pip_errors.items():
                    compact = " ".join(err.split())
                    compact_errors.append(f"{dep}: {compact}")
                message_parts.append("pip errors: " + " | ".join(compact_errors))
            prefix = "Dependencies not available: " if use_auto_install else "Dependencies missing (auto-install disabled): "
            message = prefix + "; ".join(message_parts)
            logger.warning(message)
            return CodeTestResult(
                passed=False,
                return_code=None,
                stdout=None,
                stderr=message,
                duration_ms=None,
                language="python",
                note="Dependency installation failed" if use_auto_install else "Dependency installation disabled",
                test_code=(json.dumps(test_plan, ensure_ascii=False)[:4000] if test_plan else None),
                result=None,
                metadata={
                    "deps_requested": deps,
                    "deps_allowed": allowed,
                    "deps_installed": installed_deps,
                    "deps_failed": failed_deps,
                    "deps_missing": missing_deps,
                    "pip_errors": pip_errors,
                },
            )

        tmp_dir = tempfile.mkdtemp(prefix="tester_")
        try:
            candidate_path = os.path.join(tmp_dir, "candidate.py")
            runner_path = os.path.join(tmp_dir, "runner.py")

            with open(candidate_path, "w", encoding="utf-8") as f:
                f.write("# -*- coding: utf-8 -*-\n")
                f.write(code)
                f.write("\n")

            demo_stdout = ""
            demo_stderr = ""
            try:
                demo = subprocess.run(
                    [python_exec, candidate_path],
                    cwd=tmp_dir,
                    capture_output=True,
                    text=True,
                    timeout=max(2, timeout // 2),
                )
                demo_stdout = demo.stdout or ""
                demo_stderr = demo.stderr or ""
            except subprocess.TimeoutExpired:
                demo_stderr = "Demo timeout"

            plan_json = json.dumps(test_plan or {}, ensure_ascii=False)
            runner_src = (
                "# -*- coding: utf-8 -*-\n"
                "import json\n"
                "import sys\n"
                "import traceback\n\n"
                f"PLAN = json.loads({plan_json!r})\n"
                "RESULT = None\n"
                "PASSED = True\n"
                "ERROR = None\n\n"
                "try:\n"
                "    import candidate as candidate\n"
                "    ns = dict(candidate.__dict__)\n"
                "    expr = (PLAN.get('result_expr') or '').strip()\n"
                "    if expr:\n"
                "        RESULT = eval(expr, ns, ns)\n"
                "    ns['__tester_result__'] = RESULT\n"
                "    print('RESULT:', repr(RESULT))\n"
                "    for a in PLAN.get('assertions', []) or []:\n"
                "        ok = eval(str(a), ns, ns)\n"
                "        if not bool(ok):\n"
                "            raise AssertionError(f'Assertion failed: {a}')\n"
                "    print('TESTS_PASSED')\n"
                "except Exception:\n"
                "    PASSED = False\n"
                "    ERROR = traceback.format_exc()\n"
                "    print(ERROR)\n"
                "finally:\n"
                "    payload = {\n"
                "        'passed': PASSED,\n"
                "        'result': (repr(RESULT) if RESULT is not None else None),\n"
                "        'error': ERROR,\n"
                "    }\n"
                "    print('__TESTER_JSON__:' + json.dumps(payload, ensure_ascii=False))\n"
                "sys.exit(0 if PASSED else 1)\n"
            )

            with open(runner_path, "w", encoding="utf-8") as f:
                f.write(runner_src)

            proc = subprocess.run(
                [python_exec, runner_path],
                cwd=tmp_dir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )

            result_value = None
            try:
                matches = re.findall(r"__TESTER_JSON__:(\\{.*\\})", proc.stdout, flags=re.DOTALL)
                if matches:
                    payload = json.loads(matches[-1])
                    result_value = payload.get("result")
            except Exception:
                result_value = None

            combined_stdout = ""
            if demo_stdout.strip() or demo_stderr.strip():
                combined_stdout += "=== DEMO OUTPUT ===\n" + demo_stdout
                if demo_stderr.strip():
                    combined_stdout += "\n=== DEMO STDERR ===\n" + demo_stderr
                combined_stdout += "\n=== TEST OUTPUT ===\n"
            combined_stdout += proc.stdout or ""

            if result_value is not None:
                combined_stdout = combined_stdout.rstrip() + f"\n\nFINAL RESULT: {result_value}\n"

            return CodeTestResult(
                passed=proc.returncode == 0,
                return_code=proc.returncode,
                stdout=truncate_keep_tail(combined_stdout),
                stderr=truncate_keep_tail(proc.stderr or ""),
                duration_ms=None,
                language="python",
                note="Executed with tester plan",
                test_code=plan_json[:4000] if test_plan else None,
                result=result_value,
                metadata={
                    "deps_requested": deps,
                    "deps_allowed": allowed,
                    "deps_installed": installed_deps,
                }
                if deps
                else {},
            )
        except subprocess.TimeoutExpired:
            return CodeTestResult(
                passed=False,
                return_code=None,
                stdout=None,
                stderr=f"Timeout after {timeout}s",
                duration_ms=None,
                language="python",
                note="Timeout during execution",
                test_code=(json.dumps(test_plan, ensure_ascii=False)[:4000] if test_plan else None),
                result=None,
            )
        except Exception as e:
            return CodeTestResult(
                passed=False,
                return_code=None,
                stdout=None,
                stderr=str(e),
                duration_ms=None,
                language="python",
                note="Execution failed",
                test_code=(json.dumps(test_plan, ensure_ascii=False)[:4000] if test_plan else None),
                result=None,
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
