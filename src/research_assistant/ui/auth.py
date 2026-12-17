"""Password login for the Streamlit UI (D10-03)."""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time

import streamlit as st

MIN_PASSWORD_LENGTH = 8
MAX_FAILURES = 5
LOCK_SECONDS = 60
_LOOPBACK_ADDRESSES = {"127.0.0.1", "localhost", "::1"}


class LoginThrottle:
    """Failure counter shared by all sessions, so opening a new tab does not reset it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures = 0
        self._locked_until = 0.0

    def attempt(self, given: str, expected: str, now: float) -> str:
        """Return "ok", "wrong" or "locked"."""
        with self._lock:
            if now < self._locked_until:
                return "locked"
            if hmac.compare_digest(given.encode(), expected.encode()):
                self._failures = 0
                return "ok"
            self._failures += 1
            if self._failures >= MAX_FAILURES:
                self._failures = 0
                self._locked_until = now + LOCK_SECONDS
                return "locked"
            return "wrong"


@st.cache_resource
def _throttle() -> LoginThrottle:
    return LoginThrottle()


def _fingerprint(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def session_minutes() -> float:
    try:
        minutes = float(os.getenv("UI_SESSION_MINUTES", "30"))
    except ValueError:
        return 30.0
    return minutes if minutes > 0 else 30.0


def config_problem(password: str, token: str, address: str | None) -> str | None:
    """Explain why the UI must not start, or return None."""
    if password:
        if len(password) < MIN_PASSWORD_LENGTH:
            return f"UI_PASSWORD must be at least {MIN_PASSWORD_LENGTH} characters."
        return None
    if token:
        return "API_TOKEN is set, so UI_PASSWORD must be set too."
    if address not in _LOOPBACK_ADDRESSES:
        return (
            "The UI is reachable from other computers. Set UI_PASSWORD, "
            "or start streamlit with --server.address 127.0.0.1."
        )
    return None


def require_login() -> None:
    """Stop the script unless this browser session may use the app."""
    password = os.getenv("UI_PASSWORD", "")
    problem = config_problem(password, os.getenv("API_TOKEN", "").strip(), st.get_option("server.address"))
    if problem:
        st.error(problem)
        st.stop()
    if not password:
        return

    now = time.monotonic()
    session = st.session_state.get("auth")
    if session:
        if session["password"] == _fingerprint(password) and now - session["seen"] < session_minutes() * 60:
            session["seen"] = now
            if st.sidebar.button("Log out"):
                st.session_state.clear()
                st.rerun()
            return
        st.session_state.clear()
        st.info("Your session ended. Please log in again.")

    with st.form("login", clear_on_submit=True):
        given = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in")
    if submitted:
        result = _throttle().attempt(given, password, now)
        if result == "ok":
            st.session_state["auth"] = {"password": _fingerprint(password), "seen": now}
            st.rerun()
        elif result == "locked":
            st.error(f"Too many wrong passwords. Wait {LOCK_SECONDS} seconds.")
        else:
            st.error("Wrong password.")
    st.stop()
