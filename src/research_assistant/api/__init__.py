"""FastAPI backend package."""

from research_assistant.api.app import create_app, get_default_app
from research_assistant.api.container import AppContainer, build_container

__all__ = ["AppContainer", "build_container", "create_app", "get_default_app"]
