"""Pydantic models for API and internal data structures."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum
import uuid


class AgentType(str, Enum):
    """Types of agents in the system."""
    ORCHESTRATOR = "orchestrator"
    CODER = "coder"
    VERIFIER = "verifier"
    TESTER = "tester"


class TaskStatus(str, Enum):
    """Status of a reasoning task."""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


class StepStatus(str, Enum):
    """Status of a reasoning step."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentMessage(BaseModel):
    """Message from/to an agent."""
    agent_type: AgentType
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ReasoningStep(BaseModel):
    """A single step in the reasoning process."""
    step_id: str
    agent_type: AgentType
    status: StepStatus
    input_prompt: str
    output: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.now)
    duration_ms: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CodeGeneration(BaseModel):
    """Generated code from the coder agent."""
    code: str
    language: str = "python"
    explanation: Optional[str] = None
    iteration: int = 1


class VerificationResult(BaseModel):
    """Result from the verifier agent."""
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    issues: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)
    feedback: Optional[str] = None


class CodeTestResult(BaseModel):
    """Result of executing generated code."""
    passed: bool
    return_code: Optional[int] = None
    stdout: Optional[str] = None
    stderr: Optional[str] = None
    duration_ms: Optional[int] = None
    language: str = "python"
    note: Optional[str] = None
    test_code: Optional[str] = None
    result: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class FeedbackLoop(BaseModel):
    """Represents one iteration of the feedback loop."""
    iteration: int
    code_generation: CodeGeneration
    verification: VerificationResult
    test_result: Optional[CodeTestResult] = None
    timestamp: datetime = Field(default_factory=datetime.now)


class LogLevel(str, Enum):
    """Log severity levels."""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class LogEntry(BaseModel):
    """A single structured log entry."""
    log_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_id: str
    level: LogLevel = LogLevel.INFO
    source: str = "engine"
    message: str
    data: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.now)


class TaskRequest(BaseModel):
    """Request to create a new reasoning task."""
    description: str
    max_iterations: Optional[int] = None
    temperature: Optional[float] = None
    additional_context: Optional[str] = None


class DependencyUpdateRequest(BaseModel):
    """Request to update dependency policy or install packages."""
    deps: List[str] = Field(default_factory=list)
    install: bool = False
    auto_install: Optional[bool] = None


class DependencyStatus(BaseModel):
    """Resolved dependency policy and optional install report."""
    auto_install: bool
    allowed: List[str]
    blocked: List[str]
    runtime_allowed: List[str]
    runtime_blocked: List[str]
    install_report: Optional[Dict[str, Any]] = None


class TaskState(BaseModel):
    """Complete state of a reasoning task."""
    task_id: str
    description: str
    status: TaskStatus
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    
    # Configuration
    max_iterations: int = 5
    temperature: float = 0.7
    
    # Progress tracking
    current_iteration: int = 0
    reasoning_steps: List[ReasoningStep] = Field(default_factory=list)
    feedback_loops: List[FeedbackLoop] = Field(default_factory=list)
    tester_results: List[CodeTestResult] = Field(default_factory=list)
    logs: List[LogEntry] = Field(default_factory=list)
    
    # Final results
    final_code: Optional[CodeGeneration] = None
    final_verification: Optional[VerificationResult] = None
    error: Optional[str] = None


class TaskResponse(BaseModel):
    """Response when creating or querying a task."""
    task_id: str
    status: TaskStatus
    message: str


class WebSocketMessage(BaseModel):
    """WebSocket message format."""
    event: Literal["step_update", "task_status", "error", "completion", "log"]
    task_id: str
    data: Dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.now)


class ModelInfo(BaseModel):
    """Information about an available Ollama model."""
    name: str
    size: Optional[str] = None
    modified_at: Optional[datetime] = None
