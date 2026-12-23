"""Backward-compatible re-exports for logging configuration."""

from research_assistant.core.logging_config import DATE_FORMAT, LOG_FORMAT, configure_logging

__all__ = ["DATE_FORMAT", "LOG_FORMAT", "configure_logging"]
