"""Orchestrator Agent using Gemma 3 for task planning and coordination."""

from typing import Dict, Any, Optional
import logging
import json
from models import AgentType
from .base_agent import BaseAgent
from config import settings

logger = logging.getLogger(__name__)


class OrchestratorAgent(BaseAgent):
    """Orchestrator agent responsible for task analysis and coordination."""

    def __init__(self, temperature: float = 0.7):
        """Initialize orchestrator agent.

        Args:
            temperature: Sampling temperature for generation.
        """
        super().__init__(
            agent_type=AgentType.ORCHESTRATOR,
            model_name=settings.orchestrator_model,
            temperature=temperature
        )

    def _get_system_prompt(self) -> str:
        """Get orchestrator-specific system prompt.

        Returns:
            System prompt string.
        """
        return (
            "You are the Orchestrator Agent. Analyze tasks and produce precise instructions.\n\n"
            "ALWAYS RETURN STRICT JSON ONLY (NO MARKDOWN). Keys:\n"
            '- "analysis": summary of the task\n'
            '- "plan": list of concrete steps\n'
            '- "instructions": explicit instructions for the Coder agent\n'
            '- "expected_output": required output shape/format\n\n'
            "RULES:\n"
            "- Be explicit and unambiguous.\n"
            "- Require complete, runnable code with all helpers included.\n"
            "- Require a minimal demo entrypoint that prints output.\n"
            "- Never allow completion if verifier issues exist or tester failed.\n\n"
            "OUTPUT EXAMPLE:\n"
            '{\n'
            '  "analysis": "User wants a sorting function",\n'
            '  "plan": ["Define function", "Implement algorithm", "Add demo"],\n'
            '  "instructions": "Write a Python function quick_sort(list) ...",\n'
            '  "expected_output": "Python code with demo printing example output"\n'
            '}\n'
        )

    async def analyze_task(self, task_description: str) -> Dict[str, Any]:
        """Analyze a user task and create execution plan."""
        prompt = (
            "Analyze the following task and return strict JSON as specified:\n\n"
            f"TASK:\n{task_description}\n"
        )

        response = await self.think(prompt)

        try:
            result = json.loads(response)
            logger.info(f"Task analyzed successfully: {len(result.get('plan', []))} steps planned")
            return result
        except json.JSONDecodeError:
            logger.warning("Failed to parse JSON response, using raw text")
            return {
                "analysis": response,
                "plan": ["Generate code based on task"],
                "instructions": task_description,
                "expected_output": "Code implementation"
            }

    async def evaluate_iteration(
        self,
        original_task: str,
        code: str,
        verification_result: Dict[str, Any],
        iteration: int,
        test_result: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Evaluate iteration results and decide next steps."""
        prompt = (
            f"Evaluate iteration {iteration} and return strict JSON decision:\n\n"
            f"TASK:\n{original_task}\n\n"
            "CODE:\n```\n"
            f"{code}\n"
            "```\n\n"
            f"VERIFIER:\n{verification_result}\n\n"
            f"TESTER:\n{test_result}\n\n"
            "JSON FORMAT:\n"
            '{\n'
            '  "decision": "continue" or "complete" or "fail",\n'
            '  "reasoning": "why",\n'
            '  "new_instructions": "required if continue",\n'
            '  "final_assessment": "required if complete"\n'
            '}\n'
            "RULE: never return complete if verifier has issues or tester failed.\n"
        )

        response = await self.think(prompt)

        try:
            result = json.loads(response)
            logger.info(f"Iteration evaluated: decision={result.get('decision', 'unknown')}")
            return result
        except json.JSONDecodeError:
            logger.warning("Failed to parse evaluation response")
            if verification_result.get('passed') and verification_result.get('score', 0) > 0.8:
                return {
                    "decision": "complete",
                    "reasoning": "Verification passed with high score",
                    "final_assessment": "Task completed successfully"
                }
            return {
                "decision": "continue",
                "reasoning": "Needs improvement based on verification",
                "new_instructions": f"Please address these issues: {verification_result.get('issues', [])}"
            }
