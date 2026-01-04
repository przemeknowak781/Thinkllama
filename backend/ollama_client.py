"""Ollama client wrapper for interacting with local models."""

import logging
import asyncio
from typing import Optional, List, Dict, Any, AsyncIterator
import ollama
from ollama import AsyncClient, Client
from config import settings

logger = logging.getLogger(__name__)


class OllamaClientWrapper:
    """Wrapper for Ollama API with error handling and retries."""
    
    def __init__(self, base_url: Optional[str] = None):
        """Initialize Ollama client.
        
        Args:
            base_url: Base URL for Ollama API. Defaults to settings.
        """
        self.base_url = base_url or settings.ollama_base_url
        self.async_client = AsyncClient(host=self.base_url)
        self.sync_client = Client(host=self.base_url)
        logger.info(f"Initialized Ollama client with base URL: {self.base_url}")
    
    async def check_connection(self) -> bool:
        """Check if Ollama server is accessible.
        
        Returns:
            True if connection successful, False otherwise.
        """
        try:
            models = await self.async_client.list()
            logger.info(f"Successfully connected to Ollama. Available models: {len(models.get('models', []))}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to Ollama: {e}")
            return False
    
    async def list_models(self) -> List[Dict[str, Any]]:
        """List available models.
        
        Returns:
            List of model information dictionaries.
        """
        try:
            response = await self.async_client.list()
            models = response.get('models', [])
            logger.info(f"Listed {len(models)} available models")
            return models
        except Exception as e:
            logger.error(f"Failed to list models: {e}")
            return []
    
    async def check_model_exists(self, model_name: str) -> bool:
        """Check if a specific model is available.
        
        Args:
            model_name: Name of the model to check.
            
        Returns:
            True if model exists, False otherwise.
        """
        models = await self.list_models()
        model_names = [m.get('name', '') for m in models]
        exists = model_name in model_names
        
        if not exists:
            logger.warning(f"Model '{model_name}' not found. Available: {model_names}")
        
        return exists
    
    async def generate(
        self,
        model: str,
        prompt: str,
        temperature: float = 0.7,
        stream: bool = False,
        timeout: float = 120.0,
        **kwargs
    ) -> str:
        """Generate completion from a model.
        
        Args:
            model: Name of the model to use.
            prompt: Input prompt for generation.
            temperature: Sampling temperature (0.0 to 1.0).
            stream: Whether to stream the response.
            timeout: Max seconds to wait for Ollama.
            **kwargs: Additional parameters for Ollama API.
            
        Returns:
            Generated text response.
        """
        try:
            logger.info(f"[ollama.generate] model={model}, stream={stream}, prompt_len={len(prompt)}")
            
            coro = self.async_client.generate(
                model=model,
                prompt=prompt,
                stream=stream,
                options={
                    'temperature': temperature,
                    **kwargs
                }
            )
            response = await asyncio.wait_for(coro, timeout=timeout)
            
            if stream:
                # Handle streaming response
                full_response = ""
                async for chunk in response:
                    if 'response' in chunk:
                        full_response += chunk['response']
                logger.info(f"[ollama.generate] stream complete len={len(full_response)}")
                return full_response
            else:
                # Handle non-streaming response
                result = response.get('response', '')
                logger.info(f"[ollama.generate] complete len={len(result)}")
                return result
                
        except asyncio.TimeoutError:
            logger.error(f"[ollama.generate] Timeout after {timeout}s for model '{model}'")
            raise
        except Exception as e:
            logger.error(f"Generation failed for model '{model}': {e}")
            raise
    
    async def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        stream: bool = False,
        timeout: float = 120.0,
        **kwargs
    ) -> str:
        """Chat completion from a model.
        
        Args:
            model: Name of the model to use.
            messages: List of message dictionaries with 'role' and 'content'.
            temperature: Sampling temperature (0.0 to 1.0).
            stream: Whether to stream the response.
            timeout: Max seconds to wait for Ollama.
            **kwargs: Additional parameters for Ollama API.
            
        Returns:
            Generated response text.
        """
        try:
            logger.info(f"[ollama.chat] model={model}, stream={stream}, messages={len(messages)}")
            
            coro = self.async_client.chat(
                model=model,
                messages=messages,
                stream=stream,
                options={
                    'temperature': temperature,
                    **kwargs
                }
            )
            response = await asyncio.wait_for(coro, timeout=timeout)
            
            if stream:
                # Handle streaming response
                full_response = ""
                async for chunk in response:
                    if 'message' in chunk and 'content' in chunk['message']:
                        full_response += chunk['message']['content']
                logger.info(f"[ollama.chat] stream complete len={len(full_response)}")
                return full_response
            else:
                # Handle non-streaming response
                result = response.get('message', {}).get('content', '')
                logger.info(f"[ollama.chat] complete len={len(result)}")
                return result
                
        except asyncio.TimeoutError:
            logger.error(f"[ollama.chat] Timeout after {timeout}s for model '{model}'")
            raise
        except Exception as e:
            logger.error(f"Chat failed for model '{model}': {e}")
            raise
    
    async def pull_model(self, model_name: str) -> bool:
        """Pull a model from Ollama library.
        
        Args:
            model_name: Name of the model to pull.
            
        Returns:
            True if successful, False otherwise.
        """
        try:
            logger.info(f"Pulling model '{model_name}'...")
            await self.async_client.pull(model_name)
            logger.info(f"Successfully pulled model '{model_name}'")
            return True
        except Exception as e:
            logger.error(f"Failed to pull model '{model_name}': {e}")
            return False


# Global client instance
ollama_client = OllamaClientWrapper()
