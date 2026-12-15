"""Document chunking package."""

from research_assistant.chunking.chunker import chunk_pages, validate_chunk_config
from research_assistant.chunking.exceptions import (
    ChunkingError,
    DocumentNotReadyError,
    InvalidChunkConfigError,
)
from research_assistant.chunking.models import ChunkingResult, DocumentChunk
from research_assistant.chunking.repository import ChunkRepository
from research_assistant.chunking.service import ChunkingService

__all__ = [
    "ChunkRepository",
    "ChunkingError",
    "ChunkingResult",
    "ChunkingService",
    "DocumentChunk",
    "DocumentNotReadyError",
    "InvalidChunkConfigError",
    "chunk_pages",
    "validate_chunk_config",
]
