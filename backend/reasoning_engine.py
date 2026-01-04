"""Reasoning Engine - Core orchestration logic for multi-agent feedback loop."""

import logging
import asyncio
import re
from typing import Dict, Any, Optional, Callable, List
from datetime import datetime
import uuid

from models import (
    TaskState, TaskStatus, StepStatus, ReasoningStep,
    CodeGeneration, VerificationResult, FeedbackLoop, WebSocketMessage,
    LogEntry, LogLevel, CodeTestResult
)
from agents import OrchestratorAgent, CoderAgent, VerifierAgent, TesterAgent

logger = logging.getLogger(__name__)


class ReasoningEngine:
    """Core engine managing the multi-agent reasoning feedback loop."""
    
    def __init__(self, max_iterations: int = 5, temperature: float = 0.7):
        """Initialize reasoning engine.
        
        Args:
            max_iterations: Maximum number of feedback iterations.
            temperature: Sampling temperature for agents.
        """
        self.max_iterations = max_iterations
        self.temperature = temperature
        
        # Initialize agents
        self.orchestrator = OrchestratorAgent(temperature=temperature)
        self.coder = CoderAgent(temperature=temperature)
        self.verifier = VerifierAgent(temperature=0.3)  # Lower temp for verification
        self.tester = TesterAgent()
        
        # Task storage
        self.tasks: Dict[str, TaskState] = {}
        
        # Event callbacks
        self.event_callbacks: Dict[str, list] = {
            'step_update': [],
            'task_status': [],
            'error': [],
            'completion': [],
            'log': []
        }
        
        logger.info(f"Reasoning Engine initialized (max_iterations={max_iterations})")
    
    def register_callback(self, event_type: str, callback: Callable) -> None:
        """Register callback for events.
        
        Args:
            event_type: Type of event (step_update, task_status, error, completion).
            callback: Async callback function.
        """
        if event_type in self.event_callbacks:
            self.event_callbacks[event_type].append(callback)
            logger.debug(f"Registered callback for event: {event_type}")
    
    async def emit_event(self, event_type: str, task_id: str, data: Dict[str, Any]) -> None:
        """Emit event to all registered callbacks.
        
        Args:
            event_type: Type of event.
            task_id: Task identifier.
            data: Event data.
        """
        if event_type in self.event_callbacks:
            for callback in self.event_callbacks[event_type]:
                try:
                    await callback(event_type, task_id, data)
                except Exception as e:
                    logger.error(f"Error in event callback: {e}")
    
    async def _log(
        self,
        task_id: str,
        message: str,
        level: LogLevel = LogLevel.INFO,
        source: str = "engine",
        data: Optional[Dict[str, Any]] = None
    ) -> None:
        """Emit structured log entry to storage and websocket."""
        log_entry = LogEntry(
            task_id=task_id,
            level=level,
            source=source,
            message=message,
            data=data or {}
        )
        
        # Persist on task (keep last 500 entries to avoid unbounded growth)
        task = self.tasks.get(task_id)
        if task:
            task.logs.append(log_entry)
            if len(task.logs) > 500:
                task.logs = task.logs[-500:]
            task.updated_at = datetime.now()
        
        # Local server log
        python_level = getattr(logging, level.value.upper(), logging.INFO)
        logger.log(python_level, f"[{task_id}] {source}: {message} | {data or {}}")
        
        # Broadcast to clients
        await self.emit_event('log', task_id, log_entry.model_dump())
    
    async def create_task(
        self,
        description: str,
        max_iterations: Optional[int] = None,
        temperature: Optional[float] = None,
        additional_context: Optional[str] = None
    ) -> str:
        """Create a new reasoning task.
        
        Args:
            description: Task description from user.
            max_iterations: Override default max iterations.
            temperature: Override default temperature.
            additional_context: Additional context for the task.
            
        Returns:
            Task ID.
        """
        task_id = str(uuid.uuid4())
        
        task = TaskState(
            task_id=task_id,
            description=description,
            status=TaskStatus.PENDING,
            max_iterations=max_iterations or self.max_iterations,
            temperature=temperature or self.temperature
        )
        
        self.tasks[task_id] = task
        
        logger.info(f"Created task {task_id}: {description[:50]}...")
        
        await self._log(
            task_id,
            "Task created",
            LogLevel.INFO,
            source="engine",
            data={
                "max_iterations": task.max_iterations,
                "temperature": task.temperature,
                "description_preview": description[:120]
            }
        )
        
        await self.emit_event('task_status', task_id, {
            'status': TaskStatus.PENDING.value,
            'message': 'Task created successfully'
        })
        
        return task_id
    
    async def execute_task(self, task_id: str) -> TaskState:
        """Execute a reasoning task.
        
        Args:
            task_id: ID of task to execute.
            
        Returns:
            Final task state.
        """
        if task_id not in self.tasks:
            raise ValueError(f"Task {task_id} not found")
        
        task = self.tasks[task_id]
        task.status = TaskStatus.RUNNING
        task.updated_at = datetime.now()
        
        logger.info(f"Starting execution of task {task_id}")
        await self._log(
            task_id,
            "Execution started",
            LogLevel.INFO,
            source="engine"
        )
        
        await self.emit_event('task_status', task_id, {
            'status': TaskStatus.RUNNING.value,
            'message': 'Task execution started'
        })
        
        try:
            # Step 1: Orchestrator analyzes the task
            analysis = await self._orchestrator_step(task)
            
            # Step 2: Main feedback loop
            await self._feedback_loop(task, analysis)
            
            # Mark as completed
            task.status = TaskStatus.COMPLETED
            task.updated_at = datetime.now()
            
            logger.info(f"Task {task_id} completed successfully")
            await self._log(
                task_id,
                "Task completed successfully",
                LogLevel.INFO,
                source="engine",
                data={
                    "iterations": task.current_iteration,
                    "has_final_code": task.final_code is not None
                }
            )
            
            await self.emit_event('completion', task_id, {
                'status': 'success',
                'final_code': task.final_code.model_dump() if task.final_code else None,
                'iterations': task.current_iteration
            })
            
        except Exception as e:
            logger.error(f"Task {task_id} failed: {e}")
            task.status = TaskStatus.FAILED
            task.error = str(e)
            task.updated_at = datetime.now()
            await self._log(
                task_id,
                f"Task failed: {e}",
                LogLevel.ERROR,
                source="engine"
            )
            
            await self.emit_event('error', task_id, {
                'error': str(e),
                'message': 'Task execution failed'
            })
        
        return task
    
    async def _orchestrator_step(self, task: TaskState) -> Dict[str, Any]:
        """Execute orchestrator analysis step.
        
        Args:
            task: Task state.
            
        Returns:
            Analysis results from orchestrator.
        """
        step_id = f"{task.task_id}_orchestrator_initial"
        
        step = ReasoningStep(
            step_id=step_id,
            agent_type=self.orchestrator.agent_type,
            status=StepStatus.IN_PROGRESS,
            input_prompt=task.description
        )
        
        task.reasoning_steps.append(step)
        
        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'message': 'Orchestrator analyzing task...'
        })
        
        start_time = datetime.now()
        
        # Get analysis from orchestrator
        await self._log(
            task.task_id,
            "Orchestrator analyzing task",
            LogLevel.INFO,
            source="orchestrator",
            data={
                "prompt_preview": task.description[:200],
                "prompt_length": len(task.description)
            }
        )
        
        try:
            analysis = await self.orchestrator.analyze_task(task.description)
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            step.status = StepStatus.FAILED
            step.duration_ms = int(duration)
            step.output = f"error: {e}"
            await self.emit_event('step_update', task.task_id, {
                'step': step.model_dump(),
                'message': f'Orchestrator failed: {e}'
            })
            await self._log(
                task.task_id,
                f"Orchestrator failed: {e}",
                LogLevel.ERROR,
                source="orchestrator",
                data={"duration_ms": int(duration)}
            )
            raise
        
        duration = (datetime.now() - start_time).total_seconds() * 1000
        
        step.output = str(analysis)
        step.status = StepStatus.COMPLETED
        step.duration_ms = int(duration)
        
        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'message': 'Task analysis completed'
        })
        
        logger.info(f"Orchestrator analysis completed in {duration:.0f}ms")
        await self._log(
            task.task_id,
            "Orchestrator completed analysis",
            LogLevel.INFO,
            source="orchestrator",
            data={
                "duration_ms": int(duration),
                "analysis_keys": list(analysis.keys()),
                "plan_items": len(analysis.get('plan', []))
            }
        )
        
        return analysis
    
    async def _feedback_loop(self, task: TaskState, analysis: Dict[str, Any]) -> None:
        """Execute the main feedback loop between Coder and Verifier.
        
        Args:
            task: Task state.
            analysis: Analysis from orchestrator.
        """
        instructions = analysis.get('instructions', task.description)
        expected_output = analysis.get('expected_output', '')
        previous_code = None
        previous_feedback = None
        parse_failures = 0
        stagnant_feedback = None
        unchanged_count = 0
        last_failure_signature = None
        repeat_failure_count = 0
        dependency_waits = 0
        
        iteration = 0
        while True:
            iteration += 1
            task.current_iteration = iteration
            
            limit_label = task.max_iterations if task.max_iterations else "unlimited"
            logger.info(f"Starting iteration {iteration}/{limit_label}")
            await self._log(
                task.task_id,
                f"Iteration {iteration} started",
                LogLevel.INFO,
                source="engine",
                data={
                    "instructions_preview": str(instructions)[:200],
                    "has_previous_code": previous_code is not None,
                    "has_feedback": previous_feedback is not None
                }
            )
            
            # Check if task is paused
            while task.status == TaskStatus.PAUSED:
                await asyncio.sleep(0.5)
            
            # Step A: Coder generates code
            instructions_with_expected = instructions
            if expected_output:
                instructions_with_expected = (
                    f"{instructions}\n\nEXPECTED OUTPUT:\n{expected_output}"
            )
            
            code_generation = await self._coder_step(
                task, instructions_with_expected, previous_code, previous_feedback, iteration
            )
            code_unchanged = bool(previous_code and code_generation.code.strip() == previous_code.strip())
            if code_unchanged:
                unchanged_count += 1
            else:
                unchanged_count = 0
            
            # Step B: Verifier checks code
            verification = await self._verifier_step(
                task, code_generation, iteration
            )
            if verification.issues == ["Unable to parse detailed verification results"] and verification.passed:
                parse_failures += 1
            else:
                parse_failures = 0
            
            # Detect stagnant feedback
            if verification.feedback and verification.feedback == previous_feedback:
                stagnant_feedback = verification.feedback
            else:
                stagnant_feedback = None
            
            # Step C: Tester executes code if verifier passed
            test_result = None
            if verification.passed:
                test_result = await self._tester_step(task, code_generation, iteration)
                if test_result:
                    test_result, dependency_waits = await self._maybe_wait_for_dependencies(
                        task, code_generation, iteration, test_result, dependency_waits
                    )
            
            # Detect repeated tester failure signatures to avoid loops
            if test_result and not test_result.passed:
                signature_raw = (test_result.stderr or "") + "\n" + (test_result.stdout or "")
                module_not_found = None
                if signature_raw:
                    match_mod = re.search(r"ModuleNotFoundError: No module named ['\"]([^'\"]+)['\"]", signature_raw)
                    if match_mod:
                        module_not_found = match_mod.group(1)
                signature = f"ModuleNotFound:{module_not_found}" if module_not_found else (signature_raw or "tester_failure")
                if signature == last_failure_signature:
                    repeat_failure_count += 1
                else:
                    repeat_failure_count = 1
                last_failure_signature = signature
            else:
                repeat_failure_count = 0
                last_failure_signature = None
            
            # Store feedback loop
            feedback_loop = FeedbackLoop(
                iteration=iteration,
                code_generation=code_generation,
                verification=verification,
                test_result=test_result
            )
            task.feedback_loops.append(feedback_loop)
            
            # Step D: Orchestrator evaluates iteration
            decision = await self._evaluate_iteration(
                task, code_generation, verification, iteration, test_result
            )
            
            # Soft-complete if verifier keeps returning unparsable feedback
            if parse_failures >= 2 and verification.passed:
                decision = {
                    "decision": "complete",
                    "reasoning": "Verifier responses could not be parsed but code passed checks twice; completing to avoid stalls",
                    "final_assessment": verification.feedback or "Completed with passing verifier result"
                }
            
            # Soft-complete on stagnant feedback despite passes
            if stagnant_feedback and verification.passed:
                decision = {
                    "decision": "complete",
                    "reasoning": "No new feedback detected across iterations; marking as complete",
                    "final_assessment": verification.feedback
                }

            needs_fix = False
            fix_reasons = []
            if verification.issues:
                needs_fix = True
                fix_reasons.append(f"Verifier issues: {verification.issues}")
            if test_result is not None and not test_result.passed:
                needs_fix = True
                fix_reasons.append(f"Tester failed: {test_result.stderr or 'non-zero return code'}")
            if needs_fix:
                decision = {
                    "decision": "continue",
                    "reasoning": "Fix outstanding issues and tester failures before completion",
                    "new_instructions": (
                        "Address the following problems and provide complete, runnable code with all helpers:\n"
                        + "\n".join(f"- {reason}" for reason in fix_reasons)
                    )
                }

            # If test failed due to missing external module, force stdlib-only rewrite
            missing_module = None
            if test_result and not test_result.passed and test_result.stderr and not self._is_dependency_issue(test_result):
                match_mod = re.search(r"ModuleNotFoundError: No module named ['\"]([^'\"]+)['\"]", test_result.stderr)
                if match_mod:
                    missing_module = match_mod.group(1)
            if missing_module and decision.get("decision") != "complete":
                decision = {
                    "decision": "continue",
                    "reasoning": f"Remove unsupported dependency '{missing_module}' and rewrite with stdlib only",
                    "new_instructions": (
                        f"Your previous attempt failed because the module '{missing_module}' is not available. "
                        "Rewrite the solution using only the Python standard library, no external imports. "
                        "Ensure the code runs without installing anything."
                    ),
                }
            
            if code_unchanged:
                await self._log(
                    task.task_id,
                    "Code unchanged from previous iteration",
                    LogLevel.WARNING,
                    source="engine",
                    data={"iteration": iteration}
                )
                if decision.get("decision") != "complete":
                    decision = {
                        "decision": "continue",
                        "reasoning": "No code changes detected; apply fixes and make meaningful updates",
                        "new_instructions": (
                            "You repeated the previous code without changes. Apply fixes from verifier/tester "
                            "and update the implementation."
                        )
                    }
            
            # If the same tester failure repeats, force a strategy change
            if repeat_failure_count >= 3 and decision.get("decision") != "complete":
                await self._log(
                    task.task_id,
                    "Repeated tester failure detected",
                    LogLevel.WARNING,
                    source="engine",
                    data={
                        "iteration": iteration,
                        "repeat_failure_count": repeat_failure_count,
                        "failure_signature": last_failure_signature[:200] if last_failure_signature else None,
                    }
                )
                decision = {
                    "decision": "continue",
                    "reasoning": "Repeated tester failure; change strategy to avoid the recurring error",
                    "new_instructions": (
                        "Tester keeps failing with the same error. Avoid the previous approach, remove risky imports, "
                        "and implement a simpler, stdlib-only solution that satisfies the task."
                    ),
                }
            
            # If code unchanged multiple times, force simplified restart
            if unchanged_count >= 2 and decision.get("decision") != "complete":
                decision = {
                    "decision": "continue",
                    "reasoning": "Multiple unchanged iterations; reset to a simpler stdlib-only solution",
                    "new_instructions": (
                        "Your last attempts repeated the same code. Start fresh with a minimal, stdlib-only solution "
                        "that directly satisfies the task and removes any optional dependencies."
                    ),
                }
            
            # Check decision
            if decision.get('decision') == 'complete':
                task.final_code = code_generation
                task.final_verification = verification
                logger.info(f"Task completed after {iteration} iteration(s)")
                await self._log(
                    task.task_id,
                    "Task marked as complete",
                    LogLevel.INFO,
                    source="orchestrator",
                    data={
                        "iteration": iteration,
                        "decision": decision,
                        "final_score": verification.score
                    }
                )
                break
            
            elif decision.get('decision') == 'fail':
                await self._log(
                    task.task_id,
                    "Task failed by orchestrator decision",
                    LogLevel.ERROR,
                    source="orchestrator",
                    data={
                        "iteration": iteration,
                        "decision": decision
                    }
                )
                raise Exception(f"Task failed: {decision.get('reasoning', 'Unknown reason')}")
            
            elif decision.get('decision') == 'continue':
                # Prepare for next iteration
                instructions = decision.get('new_instructions', instructions)
                previous_code = code_generation.code
                previous_feedback = verification.feedback
                
                await self._log(
                    task.task_id,
                    "Continuing to next iteration",
                    LogLevel.INFO,
                    source="orchestrator",
                    data={
                        "iteration": iteration,
                        "next_instructions_preview": str(instructions)[:400],
                        "feedback_excerpt": (previous_feedback or "")[:400]
                    }
                )
                
                logger.info(f"Continuing to iteration {iteration + 1}")
                await self._log(
                    task.task_id,
                    f"Preparing iteration {iteration + 1}",
                    LogLevel.DEBUG,
                    source="engine"
                )
            
            else:
                logger.warning(f"Unknown decision: {decision.get('decision')}")
                await self._log(
                    task.task_id,
                    "Unknown decision received from orchestrator",
                    LogLevel.WARNING,
                    source="orchestrator",
                    data=decision
                )
                break
    
    async def _coder_step(
        self,
        task: TaskState,
        instructions: str,
        previous_code: Optional[str],
        feedback: Optional[str],
        iteration: int
    ) -> CodeGeneration:
        """Execute coder generation step.
        
        Args:
            task: Task state.
            instructions: Instructions for coder.
            previous_code: Code from previous iteration.
            feedback: Feedback from previous verification.
            iteration: Current iteration number.
            
        Returns:
            CodeGeneration result.
        """
        step_id = f"{task.task_id}_coder_{iteration}"
        
        step = ReasoningStep(
            step_id=step_id,
            agent_type=self.coder.agent_type,
            status=StepStatus.IN_PROGRESS,
            input_prompt=instructions
        )
        
        task.reasoning_steps.append(step)
        
        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'message': f'Generating code (iteration {iteration})...'
        })
        
        start_time = datetime.now()
        
        # Generate code
        try:
            code_generation = await self.coder.generate_code(
                instructions=instructions,
                previous_code=previous_code,
                feedback=feedback,
                iteration=iteration
            )
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            step.status = StepStatus.FAILED
            step.duration_ms = int(duration)
            step.output = f"error: {e}"
            await self.emit_event('step_update', task.task_id, {
                'step': step.model_dump(),
                'message': f'Coder failed: {e}'
            })
            await self._log(
                task.task_id,
                f"Coder failed: {e}",
                LogLevel.ERROR,
                source="coder",
                data={"duration_ms": int(duration)}
            )
            raise
        
        duration = (datetime.now() - start_time).total_seconds() * 1000
        
        step.output = code_generation.code
        step.status = StepStatus.COMPLETED
        step.duration_ms = int(duration)
        step.metadata = {'language': code_generation.language}
        
        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'code': code_generation.model_dump(),
            'message': f'Code generated (iteration {iteration})'
        })
        
        logger.info(f"Coder completed iteration {iteration} in {duration:.0f}ms")
        await self._log(
            task.task_id,
            "Coder generated code",
            LogLevel.INFO,
            source="coder",
            data={
                "iteration": iteration,
                "duration_ms": int(duration),
                "language": code_generation.language,
                "code_preview": code_generation.code[:500]
            }
        )
        
        return code_generation
    
    async def _verifier_step(
        self,
        task: TaskState,
        code_generation: CodeGeneration,
        iteration: int
    ) -> VerificationResult:
        """Execute verifier step.
        
        Args:
            task: Task state.
            code_generation: Generated code to verify.
            iteration: Current iteration number.
            
        Returns:
            VerificationResult.
        """
        step_id = f"{task.task_id}_verifier_{iteration}"
        
        step = ReasoningStep(
            step_id=step_id,
            agent_type=self.verifier.agent_type,
            status=StepStatus.IN_PROGRESS,
            input_prompt=f"Verify code for: {task.description}"
        )
        
        task.reasoning_steps.append(step)
        
        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'message': f'Verifying code (iteration {iteration})...'
        })
        
        start_time = datetime.now()
        
        # Verify code
        try:
            verification = await self.verifier.verify_code(
                code=code_generation.code,
                task_description=task.description,
                language=code_generation.language,
                iteration=iteration
            )
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            step.status = StepStatus.FAILED
            step.duration_ms = int(duration)
            step.output = f"error: {e}"
            await self.emit_event('step_update', task.task_id, {
                'step': step.model_dump(),
                'message': f'Verifier failed: {e}'
            })
            await self._log(
                task.task_id,
                f"Verifier failed: {e}",
                LogLevel.ERROR,
                source="verifier",
                data={"duration_ms": int(duration)}
            )
            raise
        
        duration = (datetime.now() - start_time).total_seconds() * 1000
        
        step.output = f"Passed: {verification.passed}, Score: {verification.score}"
        step.status = StepStatus.COMPLETED
        step.duration_ms = int(duration)
        step.metadata = {'score': verification.score, 'passed': verification.passed}
        
        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'verification': verification.model_dump(),
            'message': f'Verification completed (iteration {iteration})'
        })
        
        logger.info(f"Verifier completed iteration {iteration} in {duration:.0f}ms: score={verification.score:.2f}")
        await self._log(
            task.task_id,
            "Verifier completed review",
            LogLevel.INFO,
            source="verifier",
            data={
                "iteration": iteration,
                "duration_ms": int(duration),
                "score": verification.score,
                "passed": verification.passed,
                "issues": verification.issues,
                "suggestions": verification.suggestions
            }
        )
        
        return verification
    
    async def _evaluate_iteration(
        self,
        task: TaskState,
        code_generation: CodeGeneration,
        verification: VerificationResult,
        iteration: int,
        test_result: Optional[CodeTestResult]
    ) -> Dict[str, Any]:
        """Orchestrator evaluates iteration results.
        
        Args:
            task: Task state.
            code_generation: Generated code.
            verification: Verification results.
            iteration: Current iteration number.
            
        Returns:
            Decision dictionary from orchestrator.
        """
        decision = await self.orchestrator.evaluate_iteration(
            original_task=task.description,
            code=code_generation.code,
            verification_result=verification.model_dump(),
            iteration=iteration,
            test_result=test_result.model_dump() if test_result else None
        )
        
        await self.emit_event('step_update', task.task_id, {
            'decision': decision,
            'message': f"Iteration {iteration} evaluated: {decision.get('decision', 'unknown')}"
        })
        
        await self._log(
            task.task_id,
            "Orchestrator evaluated iteration",
            LogLevel.INFO,
            source="orchestrator",
            data={
                "iteration": iteration,
                "decision": decision.get('decision'),
                "reasoning": decision.get('reasoning')
            }
        )
        
        return decision
    
    async def _tester_step(
        self,
        task: TaskState,
        code_generation: CodeGeneration,
        iteration: int
    ) -> CodeTestResult:
        """Execute generated code to validate runtime behaviour."""
        step_id = f"{task.task_id}_tester_{iteration}"

        step = ReasoningStep(
            step_id=step_id,
            agent_type=self.tester.agent_type,
            status=StepStatus.IN_PROGRESS,
            input_prompt="Execute generated code"
        )

        task.reasoning_steps.append(step)

        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'message': f'Running tester (iteration {iteration})...'
        })

        start_time = datetime.now()

        if code_generation.language != "python":
            step.status = StepStatus.COMPLETED
            step.duration_ms = 0
            step.output = "Tester skipped: unsupported language"
            await self.emit_event('step_update', task.task_id, {
                'step': step.model_dump(),
                'message': 'Tester skipped (non-Python code)'
            })
            await self._log(
                task.task_id,
                "Tester skipped (non-Python code)",
                LogLevel.INFO,
                source="tester",
                data={"language": code_generation.language}
            )
            return None

        test_plan = await self.tester.design_tests(
            task.description, code_generation.code, code_generation.language
        )
        if test_plan:
            await self._log(
                task.task_id,
                "Tester generated test plan",
                LogLevel.DEBUG,
                source="tester",
                data={
                    "result_expr": test_plan.get("result_expr"),
                    "assertions_count": len(test_plan.get("assertions") or []),
                }
            )
        else:
            # If no test plan is generated, fall back to a smoke-run: import/execute must succeed.
            test_plan = {
                "result_expr": "",
                "assertions": [],
                "notes": "No test plan generated; smoke-run only (import/exec must succeed)",
                "confidence": 0.0,
            }
            await self._log(
                task.task_id,
                "Tester could not generate test plan; using smoke-run fallback",
                LogLevel.WARNING,
                source="tester",
            )

        try:
            test_result = await self.tester.run_python(code_generation.code, test_plan=test_plan)
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            step.status = StepStatus.FAILED
            step.duration_ms = int(duration)
            step.output = f"error: {e}"
            await self.emit_event('step_update', task.task_id, {
                'step': step.model_dump(),
                'message': f'Tester failed: {e}'
            })
            await self._log(
                task.task_id,
                f"Tester failed: {e}",
                LogLevel.ERROR,
                source="tester"
            )
            return None

        duration = (datetime.now() - start_time).total_seconds() * 1000
        test_result.duration_ms = int(duration)

        step.status = StepStatus.COMPLETED
        step.duration_ms = int(duration)
        step.output = f"rc={test_result.return_code}, passed={test_result.passed}"

        await self.emit_event('step_update', task.task_id, {
            'step': step.model_dump(),
            'test_result': test_result.model_dump(),
            'message': f'Tester completed (iteration {iteration})'
        })

        await self._log(
            task.task_id,
            "Tester run completed",
            LogLevel.INFO,
            source="tester",
            data={
                "iteration": iteration,
                "passed": test_result.passed,
                "return_code": test_result.return_code
            }
        )

        task.tester_results.append(test_result)
        if len(task.tester_results) > 50:
            task.tester_results = task.tester_results[-50:]

        return test_result

    def _is_dependency_issue(self, test_result: Optional[CodeTestResult]) -> bool:
        if not test_result:
            return False
        if test_result.note and test_result.note.lower().startswith("dependency"):
            return True
        stderr = (test_result.stderr or "").strip()
        return stderr.startswith("Dependencies ")

    async def _request_dependency_install(self, task: TaskState, test_result: CodeTestResult) -> None:
        data = test_result.metadata or {}
        await self._log(
            task.task_id,
            "Dependency install required",
            LogLevel.WARNING,
            source="dependency",
            data={
                "deps_requested": data.get("deps_requested"),
                "deps_blocked": data.get("deps_blocked"),
                "deps_missing": data.get("deps_missing"),
                "deps_failed": data.get("deps_failed"),
                "note": test_result.note,
            },
        )
        if task.status != TaskStatus.PAUSED:
            task.status = TaskStatus.PAUSED
            task.updated_at = datetime.now()
            await self.emit_event('task_status', task.task_id, {
                'status': TaskStatus.PAUSED.value,
                'message': 'Waiting for dependency install',
                'deps': data.get("deps_missing") or data.get("deps_blocked") or data.get("deps_failed"),
            })
            logger.info(f"Task {task.task_id} paused for dependency install")
        while task.status == TaskStatus.PAUSED:
            await asyncio.sleep(0.5)

    async def _maybe_wait_for_dependencies(
        self,
        task: TaskState,
        code_generation: CodeGeneration,
        iteration: int,
        test_result: CodeTestResult,
        dependency_waits: int
    ) -> tuple[CodeTestResult, int]:
        while test_result and self._is_dependency_issue(test_result):
            dependency_waits += 1
            await self._request_dependency_install(task, test_result)
            if dependency_waits >= 3:
                break
            test_result = await self._tester_step(task, code_generation, iteration)
        if test_result and not self._is_dependency_issue(test_result):
            dependency_waits = 0
        return test_result, dependency_waits

    def dependency_status(self) -> Dict[str, Any]:
        return self.tester.dependency_status()

    def update_dependency_policy(
        self,
        allow: Optional[List[str]] = None,
        block: Optional[List[str]] = None,
        auto_install: Optional[bool] = None
    ) -> Dict[str, Any]:
        return self.tester.update_dependency_policy(allow=allow, block=block, auto_install=auto_install)

    def install_dependencies(self, deps: List[str]) -> Dict[str, Any]:
        return self.tester.install_dependencies(deps)
    
    def get_task(self, task_id: str) -> Optional[TaskState]:
        """Get task by ID.
        
        Args:
            task_id: Task identifier.
            
        Returns:
            TaskState if found, None otherwise.
        """
        return self.tasks.get(task_id)
    
    async def pause_task(self, task_id: str) -> bool:
        """Pause a running task.
        
        Args:
            task_id: Task identifier.
            
        Returns:
            True if paused successfully.
        """
        if task_id in self.tasks:
            task = self.tasks[task_id]
            if task.status == TaskStatus.RUNNING:
                task.status = TaskStatus.PAUSED
                task.updated_at = datetime.now()
                
                await self.emit_event('task_status', task_id, {
                    'status': TaskStatus.PAUSED.value,
                    'message': 'Task paused'
                })
                
                logger.info(f"Task {task_id} paused")
                return True
        
        return False
    
    async def resume_task(self, task_id: str) -> bool:
        """Resume a paused task.
        
        Args:
            task_id: Task identifier.
            
        Returns:
            True if resumed successfully.
        """
        if task_id in self.tasks:
            task = self.tasks[task_id]
            if task.status == TaskStatus.PAUSED:
                task.status = TaskStatus.RUNNING
                task.updated_at = datetime.now()
                
                await self.emit_event('task_status', task_id, {
                    'status': TaskStatus.RUNNING.value,
                    'message': 'Task resumed'
                })
                
                logger.info(f"Task {task_id} resumed")
                return True
        
        return False
