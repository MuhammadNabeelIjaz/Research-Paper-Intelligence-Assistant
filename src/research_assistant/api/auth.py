"""API access control (D10-03).

With API_TOKEN set, every request except /health and the documentation pages needs
``Authorization: Bearer <token>``. Without it, only clients on this computer are accepted.
"""

from __future__ import annotations

import hmac
import ipaddress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

MIN_TOKEN_LENGTH = 16
PUBLIC_PATHS = frozenset({"/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})


def validate_token(token: str) -> str:
    """Return the token, or raise when it is too weak to use. Empty means "not configured"."""
    if token and (len(token) < MIN_TOKEN_LENGTH or not token.isascii() or not token.isprintable() or " " in token):
        raise ValueError(f"API_TOKEN must be at least {MIN_TOKEN_LENGTH} ASCII characters without spaces.")
    return token


def _is_loopback(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    return (mapped or ip).is_loopback


def _has_token(header: str, token: str) -> bool:
    scheme, _, given = header.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(given.strip().encode(), token.encode())


def install_auth(app: FastAPI, token: str) -> None:
    """Reject unauthorized requests before their body is read."""
    validate_token(token)

    @app.middleware("http")
    async def _authenticate(request: Request, call_next):
        if request.url.path not in PUBLIC_PATHS:
            if token:
                if not _has_token(request.headers.get("authorization", ""), token):
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Missing or wrong API token."},
                        headers={"WWW-Authenticate": "Bearer"},
                    )
            elif not _is_loopback(request.client.host if request.client else ""):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Set API_TOKEN to allow access from another computer."},
                )
        return await call_next(request)
