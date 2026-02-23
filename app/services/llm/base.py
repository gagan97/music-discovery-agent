"""Abstract base class for LLM providers."""

from abc import ABC, abstractmethod


class BaseLLMProvider(ABC):
    """Plug-and-play interface for any LLM backend."""

    @abstractmethod
    async def generate(self, prompt: str) -> str:
        """Send *prompt* to the model and return the raw text response."""
