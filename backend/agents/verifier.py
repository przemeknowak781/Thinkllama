"""Verifier Agent using Gemma 3 for code verification and quality assessment."""

from typing import Dict, Any, List
import logging
import json
import re
from models import AgentType, VerificationResult
from .base_agent import BaseAgent
from config import settings

logger = logging.getLogger(__name__)


class VerifierAgent(BaseAgent):
    """Verifier agent responsible for code verification and quality assessment."""
    
    def __init__(self, temperature: float = 0.3):
        """Initialize verifier agent.
        
        Args:
            temperature: Sampling temperature (lower for more deterministic verification).
        """
        super().__init__(
            agent_type=AgentType.VERIFIER,
            model_name=settings.verifier_model,
            temperature=temperature
        )
    
    def _get_system_prompt(self) -> str:
        """Get verifier-specific system prompt.
        
        Returns:
            System prompt string.
        """
        return """Jestes Verifier Agent - ekspertem w weryfikacji kodu i zapewnianiu jakosci.

TWOJE ZADANIA:
1. Weryfikuj poprawnosc kodu pod wzgledem funkcjonalnym
2. Sprawdzaj zgodnosc z wymaganiami zadania
3. Oceniaj jakosc kodu (czytelnosc, best practices, dokumentacja)
4. Identyfikuj potencjalne bledy i problemy bezpieczenstwa
5. Sugeruj konkretne ulepszenia

KRYTERIA OCENY:
- Poprawnosc funkcjonalna (czy kod robi to, co powinien)
- Obsluga bledow i edge cases
- Czytelnosc i formatowanie
- Dokumentacja (docstrings, komentarze)
- Best practices dla danego jezyka
- Bezpieczenstwo i wydajnosc

RESPONSE FORMAT (JSON):
{
  "passed": true/false,
  "score": 0.0-1.0,
  "issues": ["lista zidentyfikowanych problemow"],
  "suggestions": ["lista konkretnych sugestii"],
  "feedback": "szczegolowy feedback dla Coder Agent",
  "strengths": ["lista mocnych stron kodu"]
}

ZWROC WYLACZNIE SUROWY JSON, BEZ MARKDOWN, BEZ OPISOW PRZED/PO.

RULES:
- If code references undefined symbols (missing helpers), set passed=false and add an issue.
- If code does not match task requirements (wrong output shape), set passed=false.
- Do NOT suggest adding third-party dependencies unless the user explicitly requested them.

SCORING:
- 0.0-0.3: Powazne bledy, wymaga calkowitego przepisania
- 0.4-0.6: Znaczace problemy, wymaga duzych poprawek
- 0.7-0.8: Drobne problemy, wymaga malych poprawek
- 0.9-1.0: Doskonala jakosc, minimalne lub brak problemow

Badz szczegolowy i konstruktywny w swoim feedbacku.
"""
    
    async def verify_code(
        self,
        code: str,
        task_description: str,
        language: str = 'python',
        iteration: int = 1
    ) -> VerificationResult:
        """Verify code against task requirements.
        
        Args:
            code: Code to verify.
            task_description: Original task description.
            language: Programming language.
            iteration: Current iteration number.
            
        Returns:
            VerificationResult with assessment.
        """
        prompt = f"""Zweryfikuj nastepujacy kod pod katem zadania (Iteracja {iteration}):

ZADANIE:
{task_description}

KOD DO WERYFIKACJI ({language}):
```{language}
{code}
```

Zwracaj WYLACZNIE SUROWY JSON zgodnie z formatem z system prompt (bez markdown)."""
        prompt += "\nIf there are any issues, set passed=false."
        
        response = await self.think(prompt)
        
        # Try to parse JSON response; handle markdown-fenced content
        def parse_json_text(text: str) -> Dict[str, Any]:
            # Extract largest JSON-like object
            match = re.search(r'\{.*\}', text, re.DOTALL)
            json_text = match.group(0) if match else text
            return json.loads(json_text)
        
        try:
            result_dict = parse_json_text(response)
            verification = VerificationResult(
                passed=bool(result_dict.get('passed', False)),
                score=float(result_dict.get('score', 0.0)),
                issues=result_dict.get('issues', []),
                suggestions=result_dict.get('suggestions', []),
                feedback=result_dict.get('feedback', '')
            )
            
            logger.info(f"Code verified: passed={verification.passed}, score={verification.score:.2f}")
            return verification
            
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Failed to parse verification response: {e}")
            
            passed = any(word in response.lower() for word in ['passed', 'correct', 'good', 'excellent', 'true'])
            score = 0.8 if passed else 0.5
            
            return VerificationResult(
                passed=passed,
                score=score,
                issues=["Unable to parse detailed verification results"],
                suggestions=["Please review the code manually"],
                feedback=response[:800]
            )
    
    async def quick_check(
        self,
        code: str,
        check_type: str = 'syntax'
    ) -> Dict[str, Any]:
        """Perform a quick check on code.
        
        Args:
            code: Code to check.
            check_type: Type of check ('syntax', 'security', 'performance').
            
        Returns:
            Dictionary with check results.
        """
        prompt = f"""Przeprowadz szybki {check_type} check dla tego kodu:

```
{code}
```

Zwroc krotka odpowiedz w formacie JSON:
{{
  "status": "ok" lub "warning" lub "error",
  "findings": ["lista znalezisk"],
  "recommendation": "krotka rekomendacja"
}}
"""
        
        response = await self.think(prompt)
        
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            return {
                "status": "unknown",
                "findings": [response],
                "recommendation": "Manual review recommended"
            }
    
    async def compare_iterations(
        self,
        previous_code: str,
        current_code: str,
        language: str = 'python'
    ) -> Dict[str, Any]:
        """Compare two iterations of code.
        
        Args:
            previous_code: Code from previous iteration.
            current_code: Current code.
            language: Programming language.
            
        Returns:
            Dictionary with comparison results.
        """
        prompt = f"""Porownaj dwie wersje kodu i ocen czy nastapila poprawa:

POPRZEDNIA WERSJA:
```{language}
{previous_code}
```

OBECNA WERSJA:
```{language}
{current_code}
```
"""
        
        response = await self.think(prompt)
        
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            return {
                "status": "unknown",
                "findings": [response],
                "recommendation": "Manual review recommended"
            }
