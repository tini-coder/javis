"""Data contracts for native sub-agent runs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class SubAgentSpec:
    task: str
    label: str = "subagent"
    parent_session_id: str = "default"
    model: str = ""
    system: str = ""
    tool_names: tuple[str, ...] = ()
    cwd: str = ""
    timeout_seconds: int = 300
    max_iterations: int = 10
    depth: int = 0
    inherit_tools: bool = True
    # The requesting user's permissions, captured when the child is spawned.
    # None = unrestricted (local gateways). A child never holds more than this:
    # it may run long after the request that started it, and the parent
    # registry's permissions by then belong to whoever asked next.
    permissions: tuple[str, ...] | None = None


@dataclass
class SubAgentRun:
    run_id: str
    spec: SubAgentSpec
    status: str = "queued"
    created_at: str = field(default_factory=now_iso)
    started_at: str = ""
    finished_at: str = ""
    result: str = ""
    error: str = ""
    usage: dict[str, int] = field(default_factory=lambda: {"in": 0, "out": 0, "calls": 0})
    future: Any = field(default=None, repr=False, compare=False)

    def public(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "label": self.spec.label,
            "parent_session_id": self.spec.parent_session_id,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "result": self.result,
            "error": self.error,
            "usage": self.usage,
        }