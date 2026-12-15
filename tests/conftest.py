"""Shared pytest fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove application environment variables before a test."""
    for key in (
        "APP_NAME",
        "APP_ENV",
        "LOG_LEVEL",
        "DATA_DIR",
        "DB_PATH",
    ):
        monkeypatch.delenv(key, raising=False)
