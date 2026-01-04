"""Tester Agent responsible for executing generated code to validate runtime correctness."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, Optional

from config import settings
from models import AgentType, CodeTestResult
from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class TesterAgent(BaseAgent):
    """Agent that runs generated code in a subprocess (best effort sandbox)."""

    def __init__(self, temperature: float = 0.0):
        super().__init__(
            agent_type=AgentType.TESTER,
            model_name=settings.verifier_model,  # not used for execution, kept for BaseAgent consistency
            temperature=temperature,
        )

    def _get_system_prompt(self) -> str:
        return (
            "You are a Tester Agent. Generate a compact test plan for Python code.\n"
            "Return ONLY raw JSON (no markdown) with keys:\n"
            '- "result_expr": Python expression that computes the main result for the task\n'
            '- "assertions": list of Python boolean expressions that must be True\n'
            '- "notes": short notes\n'
            '- "confidence": number 0-1\n\n'
            "Rules:\n"
            "- Do NOT redefine any functions/classes from the provided code.\n"
            "- Derive expected values from the TASK, not from the provided code.\n"
            "- Prefer deterministic assertions (types, lengths, exact values for small cases).\n"
            "- Use __tester_result__ in assertions when helpful.\n"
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

        if not result_expr and not assertions:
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
            "notes": notes,
            "confidence": confidence,
        }

    async def run_python(self, code: str, test_plan: Optional[Dict[str, Any]] = None, timeout: int = 10) -> CodeTestResult:
        """Execute Python code and capture output (demo + tests)."""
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
                    [sys.executable, candidate_path],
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
                [sys.executable, runner_path],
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
