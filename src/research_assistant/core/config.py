"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


@dataclass(frozen=True)
class Settings:
    """Immutable application settings."""

    app_name: str
    app_env: str
    log_level: str
    data_dir: Path
    db_path: Path


def get_settings(env_file: Path | str | None = None) -> Settings:
    """Load and validate application settings from environment variables."""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        load_dotenv(override=False)

    app_name = os.getenv("APP_NAME", "Research Paper Intelligence Assistant")
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper()
    data_dir = Path(os.getenv("DATA_DIR", "data"))

    raw_db_path = os.getenv("DB_PATH", "").strip()
    db_path = Path(raw_db_path) if raw_db_path else data_dir / "research_assistant.db"

    if log_level not in VALID_LOG_LEVELS:
        valid = ", ".join(sorted(VALID_LOG_LEVELS))
        raise ValueError(f"Invalid LOG_LEVEL '{log_level}'. Must be one of: {valid}.")

    return Settings(
        app_name=app_name,
        app_env=app_env,
        log_level=log_level,
        data_dir=data_dir,
        db_path=db_path,
    )
