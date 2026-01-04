"""Configuration management using Pydantic Settings."""

from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Ollama Configuration
    ollama_base_url: str = "http://localhost:11434"
    
    # Agent Models
    orchestrator_model: str = "gemma3:latest"
    coder_model: str = "codellama:7b"
    verifier_model: str = "gemma3:latest"
    
    # Reasoning Engine Configuration
    max_iterations: int = 5
    default_temperature: float = 0.7
    
    # API Configuration
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: List[str] = ["http://localhost:5173", "http://localhost:3000"]
    
    # Logging
    log_level: str = "INFO"

    # Tester Dependency Management
    tester_auto_install: bool = True
    tester_allowed_deps: List[str] = ["numpy", "pandas", "scipy", "sounddevice"]
    tester_blocked_deps: List[str] = []
    tester_pip_timeout: int = 120
    tester_pip_retries: int = 1
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()
