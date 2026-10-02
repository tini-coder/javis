"""DETERMINISTIC EVAL — a failed chat turn must stay on screen.

Live bug: a provider 429 failed the turn before it reached chat_log; the dock's
live poll then replaced CHAT with the server's copy, so the user's message and
the error vanished seconds after sending. The fix marks failed items `unsaved`
and keeps them across the poll. No JS runtime in CI, so pin the contract in
the source, the same way test_static_js_parses reads these files.
"""

from pathlib import Path

JS = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js"


def test_failed_turn_is_marked_unsaved_and_retryable():
    src = (JS / "render.js").read_text(encoding="utf-8")
    assert "markUnsaved(userItem, pending)" in src
    assert "input.value = text" in src, "a failed message must be put back for retry"


def test_live_poll_keeps_unsaved_items():
    src = (JS / "dock.js").read_text(encoding="utf-8")
    assert "CHAT.filter(m => m.unsaved)" in src
    assert "fresh.concat(keep)" in src
