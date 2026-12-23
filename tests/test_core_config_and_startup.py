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
    assert settings.pdf_storage_dir == Path("data/pdfs")
    assert settings.max_pdf_size_mb == 50
    assert settings.max_pdf_size_bytes == 50 * 1024 * 1024
    assert settings.chunk_size == 1000
    assert settings.chunk_overlap == 150


def test_settings_from_env(clean_env: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify settings load overrides from environment variables."""
    monkeypatch.setenv("APP_NAME", "Custom Paper Assistant")
    monkeypatch.setenv("APP_ENV", "Production")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("DATA_DIR", "custom_data")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "custom.db"))
    monkeypatch.setenv("PDF_STORAGE_DIR", str(tmp_path / "pdfs"))
    monkeypatch.setenv("MAX_PDF_SIZE_MB", "25")
    monkeypatch.setenv("CHUNK_SIZE", "800")
    monkeypatch.setenv("CHUNK_OVERLAP", "100")

    settings = get_settings(env_file=tmp_path / ".env.missing")

    assert settings.app_name == "Custom Paper Assistant"
    assert settings.app_env == "production"
    assert settings.log_level == "DEBUG"
    assert settings.data_dir == Path("custom_data")
    assert settings.db_path == tmp_path / "custom.db"
    assert settings.pdf_storage_dir == tmp_path / "pdfs"
    assert settings.max_pdf_size_mb == 25
    assert settings.chunk_size == 800
    assert settings.chunk_overlap == 100


def test_invalid_log_level_raises(clean_env: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify an invalid LOG_LEVEL raises a ValueError."""
    monkeypatch.setenv("LOG_LEVEL", "VERBOSE")

    with pytest.raises(ValueError, match="Invalid LOG_LEVEL"):
        get_settings(env_file=tmp_path / ".env.missing")


@pytest.mark.parametrize("bad_size", ["0", "-5", "abc"])
def test_invalid_max_pdf_size_mb_raises(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    bad_size: str,
) -> None:
    """Verify invalid or non-positive MAX_PDF_SIZE_MB raises a ValueError."""
    monkeypatch.setenv("MAX_PDF_SIZE_MB", bad_size)

    with pytest.raises(ValueError, match="MAX_PDF_SIZE_MB"):
        get_settings(env_file=tmp_path / ".env.missing")


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        ("0", "0"),
        ("-100", "0"),
        ("abc", "100"),
        ("1000", "-1"),
        ("1000", "1000"),
        ("1000", "1200"),
        ("1000", "xyz"),
    ],
)
def test_invalid_chunk_config_raises(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    chunk_size: str,
    chunk_overlap: str,
) -> None:
    """Verify invalid CHUNK_SIZE or CHUNK_OVERLAP raises a ValueError."""
    monkeypatch.setenv("CHUNK_SIZE", chunk_size)
    monkeypatch.setenv("CHUNK_OVERLAP", chunk_overlap)

    with pytest.raises(ValueError, match="CHUNK_"):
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
