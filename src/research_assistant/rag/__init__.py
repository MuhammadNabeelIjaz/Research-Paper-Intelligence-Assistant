"""RAG Q&A, structured summaries, and multi-paper comparison package."""

from research_assistant.rag.exceptions import (
    LLMProviderError,
    RAGError,
)
from research_assistant.rag.llm import (
    GeminiLLMProvider,
    GroundedExtractiveFallbackProvider,
    HuggingFaceLLMProvider,
    LLMProvider,
    OpenAICompatibleLLMProvider,
    create_llm_provider,
)

__all__ = [
    "GeminiLLMProvider",
    "GroundedExtractiveFallbackProvider",
    "HuggingFaceLLMProvider",
    "LLMProvider",
    "LLMProviderError",
    "OpenAICompatibleLLMProvider",
    "RAGError",
    "create_llm_provider",
]
