"""Exceptions for RAG Q&A, structured summaries, and multi-paper comparison."""

from __future__ import annotations


class RAGError(Exception):
    """Base exception for RAG, summary, and comparison operations."""


class LLMProviderError(RAGError):
    """Raised when an LLM provider request fails or is misconfigured."""


class InsufficientPapersError(RAGError, ValueError):
    """Raised when fewer than two papers are selected for comparison."""
