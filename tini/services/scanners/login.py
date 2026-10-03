"""Interactive login for the scanners' browser profiles, started from the dashboard.

When a scan finds its profile logged out (LoginRequired), the dashboard calls
start(channel): a VISIBLE browser opens on this machine at the site's login page,
the user logs in themselves, and the window closes once the session cookie lands.
The page polls status(channel) and re-runs the scan when it reads "connected".
Tini never types credentials; it only waits for the cookie.
"""

from __future__ import annotations

import threading

_lock = threading.Lock()
_state: dict[str, dict] = {}


def _connector(channel: str):
    if channel == "facebook":
        from tini.services.scanners.facebook import connect
    elif channel == "linkedin":
        from tini.services.scanners.linkedin import connect
    else:
        raise ValueError(f"no interactive login for '{channel}'")
    return connect


def status(channel: str) -> dict:
    with _lock:
        return dict(_state.get(channel) or {"state": "idle", "message": ""})


def start(channel: str) -> dict:
    """Open the login window unless one is already waiting. Never raises."""
    try:
        connect = _connector(channel)
    except ValueError as exc:
        return {"state": "failed", "message": str(exc)}
    with _lock:
        if (_state.get(channel) or {}).get("state") == "waiting":
            return dict(_state[channel])
        _state[channel] = {"state": "waiting", "message": "Login window open; log in there"}

    def work() -> None:
        try:
            connect()
            result = {"state": "connected", "message": "Logged in"}
        except Exception as exc:  # noqa: BLE001 — timeout, closed window, no display
            result = {"state": "failed", "message": str(exc)[:300]}
        with _lock:
            _state[channel] = result

    threading.Thread(target=work, daemon=True, name=f"{channel}-login").start()
    return status(channel)
