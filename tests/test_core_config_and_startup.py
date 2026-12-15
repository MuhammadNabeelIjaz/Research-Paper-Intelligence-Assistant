"""Tests for the initial project foundation (config, logging, entry point)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from research_assistant.config import get_settings
from research_assistant.logging_config import configure_logging
from research_assistant.main import main


def test_default_settings(clean_env: None, tmp_path: Path) -> None:
    """Verify default settings when no environment overrides are provided."""
    missing_env = tmp_path / ".env.missing"
    settings = get_settings(env_file=missing_env)

    assert settings.app_name == "Research Paper Intelligence Assistant"
    assert settings.app_env == "development"
    assert settings.log_level == "INFO"
    assert settings.data_dir == Path("data")
    assert settings.db_path == Path("data/research_assistant.db")


def test_settings_from_env(clean_env: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify settings load overrides from environment variables."""
    monkeypatch.setenv("APP_NAME", "Custom Paper Assistant")
    monkeypatch.setenv("APP_ENV", "Production")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("DATA_DIR", "custom_data")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "custom.db"))

    settings = get_settings(env_file=tmp_path / ".env.missing")

    assert settings.app_name == "Custom Paper Assistant"
    assert settings.app_env == "production"
    assert settings.log_level == "DEBUG"
    assert settings.data_dir == Path("custom_data")
    assert settings.db_path == tmp_path / "custom.db"


def test_invalid_log_level_raises(clean_env: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify an invalid LOG_LEVEL raises a ValueError."""
    monkeypatch.setenv("LOG_LEVEL", "VERBOSE")

    with pytest.raises(ValueError, match="Invalid LOG_LEVEL"):
        get_settings(env_file=tmp_path / ".env.missing")


def test_configure_logging_sets_level() -> None:
    """Verify configure_logging sets the requested level on the app logger."""
    logger = configure_logging("WARNING")

    assert logger.name == "research_assistant"
    assert logger.level == logging.WARNING


def test_main_entry_point(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify the application entry point initializes and exits cleanly."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    with caplog.at_level(logging.INFO, logger="research_assistant"):
        exit_code = main()

    assert exit_code == 0
    assert (tmp_path / "research_assistant.db").is_file()
    assert "Application foundation initialized successfully." in caplog.text
