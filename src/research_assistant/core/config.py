"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
VALID_EMBEDDING_PROVIDERS = frozenset({"local", "gemini", "hash"})
VALID_LLM_PROVIDERS = frozenset({"auto", "gemini", "groq", "openrouter", "huggingface", "extractive"})


@dataclass(frozen=True)
class Settings:
    """Immutable application settings."""

    app_name: str
    app_env: str
    log_level: str
    data_dir: Path
    db_path: Path
    pdf_storage_dir: Path
    max_pdf_size_mb: int
    chunk_size: int = 1000
    chunk_overlap: int = 150
    chroma_persist_dir: Path = Path("data/chroma")
    embedding_provider: str = "local"
    embedding_model: str = "all-MiniLM-L6-v2"
    llm_provider: str = "auto"
    llm_model: str | None = None
    llm_api_key: str | None = field(default=None, repr=False)  # never shown in repr/logs
    llm_base_url: str | None = None
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    grounding_verifier: str = "off"  # "llm" adds a second model call that checks claims (D9-01)
    verifier_llm_provider: str | None = None  # unset: same provider, key, model and URL as the main model
    verifier_llm_model: str | None = None
    verifier_llm_api_key: str | None = field(default=None, repr=False)
    verifier_llm_base_url: str | None = None

    @property
    def max_pdf_size_bytes(self) -> int:
        """Maximum allowed PDF file size in bytes."""
        return self.max_pdf_size_mb * 1024 * 1024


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

    raw_pdf_dir = os.getenv("PDF_STORAGE_DIR", "").strip()
    pdf_storage_dir = Path(raw_pdf_dir) if raw_pdf_dir else data_dir / "pdfs"

    raw_max_size = os.getenv("MAX_PDF_SIZE_MB", "50").strip()
    try:
        max_pdf_size_mb = int(raw_max_size)
    except ValueError as exc:
        raise ValueError(f"Invalid MAX_PDF_SIZE_MB '{raw_max_size}'. Must be a positive integer.") from exc

    if max_pdf_size_mb <= 0:
        raise ValueError(f"Invalid MAX_PDF_SIZE_MB '{max_pdf_size_mb}'. Must be greater than 0.")

    if log_level not in VALID_LOG_LEVELS:
        valid = ", ".join(sorted(VALID_LOG_LEVELS))
        raise ValueError(f"Invalid LOG_LEVEL '{log_level}'. Must be one of: {valid}.")

    raw_chunk_size = os.getenv("CHUNK_SIZE", "1000").strip()
    try:
        chunk_size = int(raw_chunk_size)
    except ValueError as exc:
        raise ValueError(f"Invalid CHUNK_SIZE '{raw_chunk_size}'. Must be a positive integer.") from exc
    if chunk_size <= 0:
        raise ValueError(f"Invalid CHUNK_SIZE '{chunk_size}'. Must be greater than 0.")

    raw_chunk_overlap = os.getenv("CHUNK_OVERLAP", "150").strip()
    try:
        chunk_overlap = int(raw_chunk_overlap)
    except ValueError as exc:
        raise ValueError(
            f"Invalid CHUNK_OVERLAP '{raw_chunk_overlap}'. Must be a non-negative integer."
        ) from exc
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError(
            f"Invalid CHUNK_OVERLAP '{chunk_overlap}'. Must be >= 0 and < CHUNK_SIZE ({chunk_size})."
        )

    raw_chroma_dir = os.getenv("CHROMA_PERSIST_DIR", "").strip()
    chroma_persist_dir = Path(raw_chroma_dir) if raw_chroma_dir else data_dir / "chroma"

    embedding_provider = os.getenv("EMBEDDING_PROVIDER", "local").strip().lower()
    if embedding_provider not in VALID_EMBEDDING_PROVIDERS:
        valid = ", ".join(sorted(VALID_EMBEDDING_PROVIDERS))
        raise ValueError(
            f"Invalid EMBEDDING_PROVIDER '{embedding_provider}'. Must be one of: {valid}."
        )

    embedding_model = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip() or "all-MiniLM-L6-v2"

    llm_provider = os.getenv("LLM_PROVIDER", "auto").strip().lower()
    if llm_provider not in VALID_LLM_PROVIDERS:
        valid = ", ".join(sorted(VALID_LLM_PROVIDERS))
        raise ValueError(f"Invalid LLM_PROVIDER '{llm_provider}'. Must be one of: {valid}.")

    llm_model = os.getenv("LLM_MODEL", "").strip() or None
    llm_api_key = os.getenv("LLM_API_KEY", "").strip() or None
    llm_base_url = os.getenv("LLM_BASE_URL", "").strip() or None
    api_host = os.getenv("API_HOST", "127.0.0.1").strip() or "127.0.0.1"

    raw_api_port = os.getenv("API_PORT", "8000").strip()
    try:
        api_port = int(raw_api_port)
    except ValueError as exc:
        raise ValueError(f"Invalid API_PORT '{raw_api_port}'. Must be a valid port.") from exc
    if not (1 <= api_port <= 65535):
        raise ValueError(f"Invalid API_PORT '{api_port}'. Must be between 1 and 65535.")

    grounding_verifier = os.getenv("GROUNDING_VERIFIER", "off").strip().lower() or "off"
    if grounding_verifier not in ("off", "llm"):
        raise ValueError(f"Invalid GROUNDING_VERIFIER '{grounding_verifier}'. Must be 'off' or 'llm'.")

    return Settings(
        grounding_verifier=grounding_verifier,
        **{
            f"verifier_llm_{k}": os.getenv(f"VERIFIER_LLM_{k.upper()}", "").strip() or None
            for k in ("provider", "model", "api_key", "base_url")
        },
        app_name=app_name,
        app_env=app_env,
        log_level=log_level,
        data_dir=data_dir,
        db_path=db_path,
        pdf_storage_dir=pdf_storage_dir,
        max_pdf_size_mb=max_pdf_size_mb,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        chroma_persist_dir=chroma_persist_dir,
        embedding_provider=embedding_provider,
        embedding_model=embedding_model,
        llm_provider=llm_provider,
        llm_model=llm_model,
        llm_api_key=llm_api_key,
        llm_base_url=llm_base_url,
        api_host=api_host,
        api_port=api_port,
    )
