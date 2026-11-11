"""Tool registry — the 'Agentic Tools' box on the whiteboard.

A tool is three things: a name+description the model reads, a JSON schema for
its arguments, and a Python function that runs. That's it. (Registry pattern
adapted from launch-agentic-rag's app/agents/tools/registry.py.)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    fn: Callable[..., str]  # tools return a string the model observes
    # A long-running tool can opt in to STREAM progress while it works: set
    # wants_notify=True and accept a `_notify(kind, event)` keyword. The loop's
    # observer is passed through, so gateways/traces see inside the tool
    # (delegate_task uses this to relay pi's live events). The underscore keeps
    # it out of the model-facing schema — the model never supplies it.
    wants_notify: bool = False

    def to_api(self) -> dict[str, Any]:
        """The shape the Messages API expects in its `tools=` parameter."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        # None keeps the existing local gateways unrestricted; the dashboard
        # sets this to the authenticated role's permission set per request.
        self.permissions: set[str] | None = None
        self.actor_id: int | None = None
        # Called after every executed call as journal(name, args, output): the action log
        # (memory/actions.py) that answers "what did I do?". None for registries that keep
        # no history, e.g. a subagent's.
        self.journal: Callable[[str, dict[str, Any], str], None] | None = None

    def frozen_permissions(self) -> tuple[str, ...] | None:
        """The current role's permissions as a value a child agent can keep:
        the live set is swapped per request, a snapshot is not."""
        return None if self.permissions is None else tuple(sorted(self.permissions))

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def schemas(self) -> list[dict[str, Any]]:
        from tini.ops.auth import permission_for_tool

        return [t.to_api() for t in self._tools.values()
            if self.permissions is None
            or (permission := permission_for_tool(t.name)) is None
            or permission in self.permissions]

    def execute(self, name: str, args: dict[str, Any], notify=None) -> str:
        """Run one tool call safely: the model observes errors as text instead
        of crashing the loop (execute_tool_safely pattern)."""
        tool = self._tools.get(name)
        if tool is None:
            return f"Error: unknown tool '{name}'"
        from tini.ops.auth import permission_for_tool

        permission = permission_for_tool(name)
        if self.permissions is not None and permission and permission not in self.permissions:
            return f"Permission denied: role cannot use {name}"
        try:
            if tool.wants_notify:
                output = tool.fn(**args, _notify=notify or (lambda kind, ev: None))
            else:
                output = tool.fn(**args)
        except Exception as exc:  # surface, don't crash — the model can retry
            output = f"Error running {name}: {exc}"
        if self.journal is not None:
            try:
                self.journal(name, args, output)
            except Exception:  # noqa: BLE001 — a logging problem must never cost the tool's result
                pass
        return output
