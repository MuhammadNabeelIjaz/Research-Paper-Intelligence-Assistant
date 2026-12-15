"""Application entry point for the Research Paper Intelligence Assistant."""

from __future__ import annotations

import sys

from research_assistant import __version__
from research_assistant.core.config import get_settings
from research_assistant.core.logging_config import configure_logging
from research_assistant.database import DatabaseManager


def main() -> int:
    """Initialize configuration, logging, and database, then verify startup."""
    settings = get_settings()
    logger = configure_logging(settings.log_level)

    db = DatabaseManager(settings.db_path)
    db.initialize()

    logger.info(
        "Starting %s v%s (env=%s, data_dir=%s, db_path=%s)",
        settings.app_name,
        __version__,
        settings.app_env,
        settings.data_dir,
        settings.db_path,
    )
    logger.info("Application foundation initialized successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
