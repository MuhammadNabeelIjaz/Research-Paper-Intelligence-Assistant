"""Exceptions for document chunking."""

from __future__ import annotations


class ChunkingError(Exception):
    """Base exception for document chunking errors."""


class InvalidChunkConfigError(ChunkingError, ValueError):
    """Raised when chunk_size or chunk_overlap configuration is invalid."""


class DocumentNotReadyError(ChunkingError):
    """Raised when attempting to chunk a document that is not in READY status."""
