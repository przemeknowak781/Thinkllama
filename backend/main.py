"""FastAPI main application with WebSocket support for multi-agent reasoning system."""

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging
from typing import Dict, List
import json
from fastapi.encoders import jsonable_encoder

from config import settings
from models import (
    TaskRequest, TaskResponse, TaskState, TaskStatus,
    WebSocketMessage, ModelInfo, DependencyUpdateRequest, DependencyStatus
)
from reasoning_engine import ReasoningEngine
from ollama_client import ollama_client

# Setup logging
logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# WebSocket connection manager
class ConnectionManager:
    """Manages WebSocket connections for real-time updates."""
    
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
    
    async def connect(self, task_id: str, websocket: WebSocket):
        """Connect a websocket to a task.
        
        Args:
            task_id: Task identifier.
            websocket: WebSocket connection.
        """
        await websocket.accept()
        if task_id not in self.active_connections:
            self.active_connections[task_id] = []
        self.active_connections[task_id].append(websocket)
        logger.info(f"WebSocket connected for task {task_id}")
    
    def disconnect(self, task_id: str, websocket: WebSocket):
        """Disconnect a websocket from a task.
        
        Args:
            task_id: Task identifier.
            websocket: WebSocket connection.
        """
        if task_id in self.active_connections:
            self.active_connections[task_id].remove(websocket)
            if not self.active_connections[task_id]:
                del self.active_connections[task_id]
        logger.info(f"WebSocket disconnected for task {task_id}")
    
    async def broadcast(self, task_id: str, message: WebSocketMessage):
        """Broadcast message to all connections for a task.
        
        Args:
            task_id: Task identifier.
            message: Message to broadcast.
        """
        if task_id in self.active_connections:
            disconnected = []
            for connection in self.active_connections[task_id]:
                try:
                    await connection.send_json(jsonable_encoder(message.model_dump()))
                except Exception as e:
                    logger.error(f"Error sending to WebSocket: {e}")
                    disconnected.append(connection)
            
            # Clean up disconnected clients
            for conn in disconnected:
                self.disconnect(task_id, conn)


# Global instances
reasoning_engine: ReasoningEngine = None
ws_manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler.
    
    Args:
        app: FastAPI application instance.
    """
    global reasoning_engine
    
    # Startup
    logger.info("Starting Multi-Agent Reasoning System...")
    
    # Check Ollama connection
    connected = await ollama_client.check_connection()
    if not connected:
        logger.warning("Could not connect to Ollama - please ensure it's running")
    
    # Initialize reasoning engine
    reasoning_engine = ReasoningEngine(
        max_iterations=settings.max_iterations,
        temperature=settings.default_temperature
    )
    
    # Register WebSocket callback
    async def ws_callback(event_type: str, task_id: str, data: dict):
        """Callback to broadcast events via WebSocket."""
        message = WebSocketMessage(
            event=event_type,
            task_id=task_id,
            data=data
        )
        await ws_manager.broadcast(task_id, message)
    
    for event_type in ['step_update', 'task_status', 'error', 'completion', 'log']:
        reasoning_engine.register_callback(event_type, ws_callback)
    
    logger.info("Reasoning Engine initialized and ready")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Multi-Agent Reasoning System...")


# Create FastAPI app
app = FastAPI(
    title="Multi-Agent Reasoning System",
    description="Ollama-powered multi-agent system with Gemma 3 orchestrator and CodeLlama coder",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ===== REST API Endpoints =====

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Multi-Agent Reasoning System",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/api/health")
async def health_check():
    """Health check endpoint.
    
    Returns:
        Health status including Ollama connectivity.
    """
    ollama_connected = await ollama_client.check_connection()
    
    return {
        "status": "healthy" if ollama_connected else "degraded",
        "ollama": {
            "connected": ollama_connected,
            "base_url": settings.ollama_base_url
        },
        "models": {
            "orchestrator": settings.orchestrator_model,
            "coder": settings.coder_model,
            "verifier": settings.verifier_model
        }
    }


@app.get("/api/models", response_model=List[ModelInfo])
async def list_models():
    """List available Ollama models.
    
    Returns:
        List of available models.
    """
    try:
        models = await ollama_client.list_models()
        return [
            ModelInfo(
                name=m.get('name', ''),
                size=m.get('size'),
                modified_at=m.get('modified_at')
            )
            for m in models
        ]
    except Exception as e:
        logger.error(f"Failed to list models: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/deps", response_model=DependencyStatus)
async def get_dependency_status():
    """Get current dependency policy."""
    status = reasoning_engine.dependency_status()
    return DependencyStatus(**status)


@app.post("/api/deps/allow", response_model=DependencyStatus)
async def allow_dependencies(request: DependencyUpdateRequest):
    """Allow (and optionally install) dependencies at runtime."""
    if not request.deps and request.auto_install is None:
        raise HTTPException(status_code=400, detail="No dependencies provided")
    status = reasoning_engine.update_dependency_policy(
        allow=request.deps,
        auto_install=request.auto_install,
    )
    install_report = None
    if request.install and request.deps:
        install_report = reasoning_engine.install_dependencies(request.deps)
    return DependencyStatus(**status, install_report=install_report)


@app.post("/api/deps/block", response_model=DependencyStatus)
async def block_dependencies(request: DependencyUpdateRequest):
    """Block dependencies at runtime."""
    if not request.deps and request.auto_install is None:
        raise HTTPException(status_code=400, detail="No dependencies provided")
    status = reasoning_engine.update_dependency_policy(
        block=request.deps,
        auto_install=request.auto_install,
    )
    return DependencyStatus(**status)


@app.post("/api/deps/install", response_model=DependencyStatus)
async def install_dependencies(request: DependencyUpdateRequest):
    """Install dependencies into the tester environment."""
    if not request.deps:
        raise HTTPException(status_code=400, detail="No dependencies provided")
    status = reasoning_engine.update_dependency_policy(
        allow=request.deps,
        auto_install=request.auto_install,
    )
    install_report = reasoning_engine.install_dependencies(request.deps)
    return DependencyStatus(**status, install_report=install_report)


@app.post("/api/task", response_model=TaskResponse)
async def create_task(request: TaskRequest):
    """Create a new reasoning task.
    
    Args:
        request: Task request with description and options.
        
    Returns:
        Task response with ID and status.
    """
    try:
        # Validate model availability
        available = await ollama_client.check_model_exists(settings.orchestrator_model)
        if not available:
            raise HTTPException(status_code=400, detail=f"Model '{settings.orchestrator_model}' not available")
        available = await ollama_client.check_model_exists(settings.coder_model)
        if not available:
            raise HTTPException(status_code=400, detail=f"Model '{settings.coder_model}' not available")
        available = await ollama_client.check_model_exists(settings.verifier_model)
        if not available:
            raise HTTPException(status_code=400, detail=f"Model '{settings.verifier_model}' not available")

        task_id = await reasoning_engine.create_task(
            description=request.description,
            max_iterations=request.max_iterations,
            temperature=request.temperature,
            additional_context=request.additional_context
        )
        
        # Start task execution in background
        import asyncio
        asyncio.create_task(reasoning_engine.execute_task(task_id))
        
        return TaskResponse(
            task_id=task_id,
            status=TaskStatus.RUNNING,
            message="Task created and started"
        )
        
    except Exception as e:
        logger.error(f"Failed to create task: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/task/{task_id}", response_model=TaskState)
async def get_task(task_id: str):
    """Get task status and details.
    
    Args:
        task_id: Task identifier.
        
    Returns:
        Complete task state.
    """
    task = reasoning_engine.get_task(task_id)
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    return task


@app.post("/api/task/{task_id}/pause", response_model=TaskResponse)
async def pause_task(task_id: str):
    """Pause a running task.
    
    Args:
        task_id: Task identifier.
        
    Returns:
        Task response with updated status.
    """
    success = await reasoning_engine.pause_task(task_id)
    
    if not success:
        raise HTTPException(status_code=400, detail="Cannot pause task")
    
    return TaskResponse(
        task_id=task_id,
        status=TaskStatus.PAUSED,
        message="Task paused successfully"
    )


@app.post("/api/task/{task_id}/resume", response_model=TaskResponse)
async def resume_task(task_id: str):
    """Resume a paused task.
    
    Args:
        task_id: Task identifier.
        
    Returns:
        Task response with updated status.
    """
    success = await reasoning_engine.resume_task(task_id)
    
    if not success:
        raise HTTPException(status_code=400, detail="Cannot resume task")
    
    return TaskResponse(
        task_id=task_id,
        status=TaskStatus.RUNNING,
        message="Task resumed successfully"
    )


# ===== WebSocket Endpoint =====

@app.websocket("/ws/task/{task_id}")
async def websocket_endpoint(websocket: WebSocket, task_id: str):
    """WebSocket endpoint for real-time task updates.
    
    Args:
        websocket: WebSocket connection.
        task_id: Task identifier to subscribe to.
    """
    await ws_manager.connect(task_id, websocket)
    
    try:
        # Send initial task state
        task = reasoning_engine.get_task(task_id)
        if task:
            initial_message = WebSocketMessage(
                event="task_status",
                task_id=task_id,
                data={"status": task.status.value, "message": "Connected"}
            )
            await websocket.send_json(jsonable_encoder(initial_message.model_dump()))
        
        # Keep connection alive and handle incoming messages
        while True:
            try:
                data = await websocket.receive_text()
                # Echo or handle client messages if needed
                logger.debug(f"Received from client: {data}")
            except WebSocketDisconnect:
                break
            
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        ws_manager.disconnect(task_id, websocket)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
        log_level=settings.log_level.lower()
    )
