"""Base agent class with common functionality."""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
import logging
from datetime import datetime
from models import AgentType, AgentMessage, ReasoningStep, StepStatus
from ollama_client import ollama_client

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Abstract base class for all agents."""
    
    def __init__(
        self,
        agent_type: AgentType,
        model_name: str,
        temperature: float = 0.7
    ):
        """Initialize base agent.
        
        Args:
            agent_type: Type of agent (orchestrator, coder, verifier).
            model_name: Name of the Ollama model to use.
            temperature: Sampling temperature for generation.
        """
        self.agent_type = agent_type
        self.model_name = model_name
        self.temperature = temperature
        self.conversation_history: List[Dict[str, str]] = []
        
        logger.info(f"Initialized {agent_type.value} agent with model '{model_name}'")
    
    def add_to_history(self, role: str, content: str) -> None:
        """Add a message to conversation history.
        
        Args:
            role: Role of the message sender (user, assistant, system).
            content: Content of the message.
        """
        self.conversation_history.append({
            'role': role,
            'content': content
        })
    
    def clear_history(self) -> None:
        """Clear conversation history."""
        self.conversation_history = []
        logger.debug(f"{self.agent_type.value} agent history cleared")
    
    def get_system_prompt(self) -> str:
        """Get the system prompt for this agent.
        
        Returns:
            System prompt string.
        """
        return self._get_system_prompt()
    
    @abstractmethod
    def _get_system_prompt(self) -> str:
        """Get agent-specific system prompt.
        
        Returns:
            System prompt string.
        """
        pass
    
    async def think(
        self,
        user_input: str,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """Process input and generate response.
        
        Args:
            user_input: Input prompt/question for the agent.
            context: Additional context information.
            
        Returns:
            Agent's response.
        """
        try:
            start_time = datetime.now()
            
            # Prepare messages
            messages = []
            
            # Add system prompt
            system_prompt = self.get_system_prompt()
            messages.append({
                'role': 'system',
                'content': system_prompt
            })
            
            # Add conversation history
            messages.extend(self.conversation_history)
            
            # Add current user input
            messages.append({
                'role': 'user',
                'content': user_input
            })
            
            # Generate response
            logger.info(f"{self.agent_type.value} agent processing input...")
            response = await ollama_client.chat(
                model=self.model_name,
                messages=messages,
                temperature=self.temperature
            )
            
            # Add to history
            self.add_to_history('user', user_input)
            self.add_to_history('assistant', response)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            logger.info(f"{self.agent_type.value} agent completed in {duration:.0f}ms")
            
            return response
            
        except Exception as e:
            logger.error(f"{self.agent_type.value} agent failed: {e}")
            raise
    
    async def execute(
        self,
        task_description: str,
        context: Optional[Dict[str, Any]] = None
    ) -> AgentMessage:
        """Execute agent's main task.
        
        Args:
            task_description: Description of the task to execute.
            context: Additional context and data.
            
        Returns:
            AgentMessage with the result.
        """
        try:
            response = await self.think(task_description, context)
            
            return AgentMessage(
                agent_type=self.agent_type,
                content=response,
                metadata=context or {}
            )
            
        except Exception as e:
            logger.error(f"{self.agent_type.value} execution failed: {e}")
            raise
    
    def format_output(self, message: AgentMessage) -> str:
        """Format agent output for display.
        
        Args:
            message: Agent message to format.
            
        Returns:
            Formatted string.
        """
        return f"[{self.agent_type.value.upper()}] {message.content}"
    
    def create_reasoning_step(
        self,
        step_id: str,
        input_prompt: str,
        output: Optional[str] = None,
        status: StepStatus = StepStatus.PENDING,
        duration_ms: Optional[int] = None
    ) -> ReasoningStep:
        """Create a reasoning step record.
        
        Args:
            step_id: Unique identifier for the step.
            input_prompt: Input prompt for this step.
            output: Generated output (if completed).
            status: Current status of the step.
            duration_ms: Duration in milliseconds.
            
        Returns:
            ReasoningStep object.
        """
        return ReasoningStep(
            step_id=step_id,
            agent_type=self.agent_type,
            status=status,
            input_prompt=input_prompt,
            output=output,
            duration_ms=duration_ms
        )
