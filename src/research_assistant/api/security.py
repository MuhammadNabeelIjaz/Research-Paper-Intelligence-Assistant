"""Request checks: Host allow-list (D10-09) and cross-site write protection (D10-04).

This is not authentication: any non-browser client that can reach the API can still use it.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_WILDCARD = {"0.0.0.0", "::"}
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def allowed_hosts(api_host: str, extra: str) -> frozenset[str]:
    """Loopback names, a specific API_HOST, and the comma-separated API_ALLOWED_HOSTS."""
    names = _LOOPBACK | {api_host} | set(extra.split(","))
    return frozenset(n.strip().lower().strip("[]") for n in names if n.strip()) - _WILDCARD


def _hostname(host: str) -> str | None:
    try:
        return urlsplit(f"//{host}").hostname
    except ValueError:
        return None


def install_request_guard(app: FastAPI, hosts: frozenset[str]) -> None:
    @app.middleware("http")
    async def _guard(request: Request, call_next):
        host = request.headers.get("host", "")
        if _hostname(host) not in hosts:
            return JSONResponse(status_code=400, content={"detail": "Host not allowed. See API_ALLOWED_HOSTS."})
        if request.method not in _SAFE_METHODS:
            origin = request.headers.get("origin")
            cross_site = request.headers.get("sec-fetch-site") in ("cross-site", "same-site")
            if cross_site or (origin is not None and urlsplit(origin).netloc.lower() != host.lower()):
                return JSONResponse(status_code=403, content={"detail": "Cross-site request blocked."})
        return await call_next(request)
