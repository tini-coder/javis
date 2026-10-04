"""DETERMINISTIC EVAL — the dashboard reply must not wait on consolidation.

Live bug: "1+1" answered in 14s but the chat card stayed pending for 48s,
because respond() ran memory consolidation (its own model call, 34s on a free
model) before returning. The dashboard now defers it until after 'done'.
"""

import inspect

from tini.app import Tini
from tini.ops import dashboard


class _Memory:
    def __init__(self):
        self.calls = []

    def maybe_consolidate(self, notify=None):
        self.calls.append("consolidate")

    def export_markdown(self):
        self.calls.append("export")


def test_consolidate_runs_memory_steps_in_order():
    tini = object.__new__(Tini)   # no settings, no client: only consolidate() is under test
    tini.memory = _Memory()
    Tini.consolidate(tini)
    assert tini.memory.calls == ["consolidate", "export"]


def test_dashboard_emits_done_before_consolidating():
    src = inspect.getsource(dashboard.chat_stream)
    assert "defer_consolidation=True" in src
    assert src.index('emit("done"') < src.index("agent.consolidate("), (
        "consolidation must run after the reply is delivered, not before")


def test_respond_defaults_to_consolidating():
    """CLI, voice and Telegram still consolidate inside the turn."""
    sig = inspect.signature(Tini.respond)
    assert sig.parameters["defer_consolidation"].default is False
