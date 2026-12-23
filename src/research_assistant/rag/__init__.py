"""RAG Q&A, structured summaries, and multi-paper comparison package."""

from research_assistant.rag.exceptions import (
    InsufficientPapersError,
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
    ComparisonResult,
    PaperComparisonRow,
    RAGAnswer,
    StructuredSummary,
)
from research_assistant.rag.service import RAGService

__all__ = [
    "Citation",
    "ComparisonResult",
    "GeminiLLMProvider",
    "GroundedExtractiveFallbackProvider",
    "HuggingFaceLLMProvider",
    "InsufficientPapersError",
    "LLMProvider",
    "LLMProviderError",
    "OpenAICompatibleLLMProvider",
    "PaperComparisonRow",
    "RAGAnswer",
    "RAGError",
    "RAGService",
    "StructuredSummary",
    "create_llm_provider",
]
