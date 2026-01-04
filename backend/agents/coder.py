"""Coder Agent using CodeLlama for code generation."""

from typing import Dict, Any, Optional
import logging
import re
from models import AgentType, CodeGeneration
from .base_agent import BaseAgent
from config import settings

logger = logging.getLogger(__name__)


class CoderAgent(BaseAgent):
    """Coder agent responsible for generating code."""
    
    def __init__(self, temperature: float = 0.7):
        """Initialize coder agent.
        
        Args:
            temperature: Sampling temperature for generation.
        """
        super().__init__(
            agent_type=AgentType.CODER,
            model_name=settings.coder_model,
            temperature=temperature
        )
    
    def _get_system_prompt(self) -> str:
        """Get coder-specific system prompt.
        
        Returns:
            System prompt string.
        """
        return """You are a Coding Agent - an expert software developer specialized in writing clean, efficient, and well-documented code.

YOUR RESPONSIBILITIES:
1. Generate high-quality code based on instructions
2. Follow best practices and coding standards
3. Add comprehensive comments and documentation
4. Consider edge cases and error handling
5. Optimize for readability and maintainability

GUIDELINES:
- Write clean, idiomatic code
- Include docstrings for functions and classes
- Add inline comments for complex logic
- Handle errors gracefully
- Follow PEP 8 for Python (or equivalent for other languages)
- Do NOT introduce third-party dependencies unless explicitly requested by the user
- Include example usage when appropriate
- Provide complete, runnable code with all required helper functions included
- If you define functions, include a __main__ guard that runs a minimal demo and prints output

RESPONSE FORMAT:
Always structure your response as:
1. Brief explanation of the approach
2. The complete code implementation
3. Usage example (if applicable)

Use markdown code blocks with language specification.

Think step-by-step and reason about edge cases before implementing.
"""
    
    async def generate_code(
        self,
        instructions: str,
        context: Optional[Dict[str, Any]] = None,
        previous_code: Optional[str] = None,
        feedback: Optional[str] = None,
        iteration: int = 1
    ) -> CodeGeneration:
        """Generate code based on instructions.
        
        Args:
            instructions: Detailed instructions for code generation.
            context: Additional context information.
            previous_code: Code from previous iteration (if any).
            feedback: Feedback from verifier (if any).
            iteration: Current iteration number.
            
        Returns:
            CodeGeneration object with generated code.
        """
        # Build prompt
        prompt_parts = []
        
        if iteration == 1:
            prompt_parts.append(f"TASK:\n{instructions}")
        else:
            prompt_parts.append(f"TASK (Iteration {iteration}):\n{instructions}")
            
            if previous_code:
                prompt_parts.append(f"\nPREVIOUS CODE:\n```\n{previous_code}\n```")
            
            if feedback:
                prompt_parts.append(f"\nFEEDBACK FROM VERIFIER:\n{feedback}")
                prompt_parts.append("\nPlease improve the code based on this feedback.")
        
        if context:
            prompt_parts.append(f"\nADDITIONAL CONTEXT:\n{context}")

        prompt_parts.append(
            "\nIMPORTANT:\n"
            "- Return complete runnable code with all helpers included.\n"
            "- Do not reference undefined functions or variables.\n"
            "- Do not add third-party dependencies unless the user explicitly requested them (stdlib-only by default; DO NOT use numpy, pandas, etc.).\n"
            "- Include a minimal __main__ demo that prints output.\n"
        )
        
        prompt = "\n\n".join(prompt_parts)
        
        # Generate code
        response = await self.think(prompt)
        
        # Extract code and explanation
        code, explanation = self._extract_code_from_response(response)
        
        # Detect language
        language = self._detect_language(code)
        
        logger.info(f"Generated {len(code)} chars of {language} code (iteration {iteration})")
        
        return CodeGeneration(
            code=code,
            language=language,
            explanation=explanation,
            iteration=iteration
        )
    
    def _extract_code_from_response(self, response: str) -> tuple[str, Optional[str]]:
        """Extract code blocks and explanation from response.
        
        Args:
            response: Raw response from model.
            
        Returns:
            Tuple of (code, explanation).
        """
        # Try to find code blocks
        code_block_pattern = r'```(?:\w+)?\n(.*?)```'
        matches = re.findall(code_block_pattern, response, re.DOTALL)
        
        if matches:
            # Use the largest code block
            code = max(matches, key=len).strip()
            
            # Extract explanation (text before first code block)
            explanation_match = re.search(r'^(.*?)```', response, re.DOTALL)
            explanation = explanation_match.group(1).strip() if explanation_match else None
            
            return code, explanation
        else:
            # No code blocks found, assume entire response is code
            logger.warning("No code blocks found in response, using entire text")
            return response.strip(), None
    
    def _detect_language(self, code: str) -> str:
        """Detect programming language from code.
        
        Args:
            code: Code string.
            
        Returns:
            Detected language name.
        """
        # Simple heuristics for language detection
        if 'def ' in code and ':' in code:
            return 'python'
        elif 'function' in code or 'const ' in code or 'let ' in code:
            return 'javascript'
        elif 'public class' in code or 'private ' in code:
            return 'java'
        elif '#include' in code:
            return 'cpp'
        elif 'func ' in code and 'package ' in code:
            return 'go'
        else:
            return 'python'  # Default to Python
    
    async def refine_code(
        self,
        code: str,
        refinement_request: str,
        language: str = 'python'
    ) -> CodeGeneration:
        """Refine existing code based on specific request.
        
        Args:
            code: Existing code to refine.
            refinement_request: Specific refinement instructions.
            language: Programming language.
            
        Returns:
            CodeGeneration with refined code.
        """
        prompt = f"""Please refine the following {language} code based on this request:

REQUEST:
{refinement_request}

CURRENT CODE:
```{language}
{code}
```

Provide the improved version with explanations of changes made."""
        
        response = await self.think(prompt)
        refined_code, explanation = self._extract_code_from_response(response)
        
        return CodeGeneration(
            code=refined_code,
            language=language,
            explanation=explanation,
            iteration=1
        )
