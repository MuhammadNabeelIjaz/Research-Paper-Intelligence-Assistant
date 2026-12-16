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
from research_assistant.rag.models import (
    Citation,
    RAGAnswer,
    StructuredSummary,
)
from research_assistant.rag.service import RAGService

__all__ = [
    "Citation",
    "GeminiLLMProvider",
    "GroundedExtractiveFallbackProvider",
    "HuggingFaceLLMProvider",
    "LLMProvider",
    "LLMProviderError",
    "OpenAICompatibleLLMProvider",
    "RAGAnswer",
    "RAGError",
    "RAGService",
    "StructuredSummary",
    "create_llm_provider",
]
