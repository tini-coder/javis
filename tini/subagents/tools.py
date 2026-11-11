"""Model-facing tools for the native sub-agent manager."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from tini.config import Settings
from tini.loop.agent import run_loop
from tini.ops.auth import permission_for_tool
from tini.runtime.session import Session
from tini.subagents.manager import SubAgentManager
from tini.subagents.models import SubAgentSpec
from tini.subagents.orchestrator import SpecialistOrchestrator
from tini.subagents.router import route_specialist
from tini.subagents.specialists import default_specialists
from tini.tools.registry import Tool, ToolRegistry


def _permitted(name: str, permissions: set[str] | None) -> bool:
    required = permission_for_tool(name)
    return permissions is None or required is None or required in permissions


def make_tools(settings: Settings, parent_tools: ToolRegistry, client) -> tuple[list[Tool], SubAgentManager]:
    """Build native child tools and a manager sharing the parent's model client."""
    def run_child(spec: SubAgentSpec, cancel: threading.Event) -> tuple[str, dict[str, int]]:
        if spec.cwd and not Path(spec.cwd).expanduser().is_dir():
            raise ValueError(f"working directory '{spec.cwd}' doesn't exist")
        child = ToolRegistry()
        child.permissions = None if spec.permissions is None else set(spec.permissions)
        allowed = set(spec.tool_names)
        if not allowed and spec.inherit_tools:
            subagent_tool_names = {"spawn_subagent", "spawn_subagents", "list_subagents", "get_subagent_result", "cancel_subagent"}
            # inherit only what the requesting role could call itself
            allowed = {name for name in set(parent_tools._tools) - subagent_tool_names
                       if _permitted(name, child.permissions)}
        else:
            unknown = allowed - set(parent_tools._tools)
            if unknown:
                raise ValueError(f"unknown or unavailable tools: {', '.join(sorted(unknown))}")
            denied = {name for name in allowed if not _permitted(name, child.permissions)}
            if denied:
                raise ValueError(f"forbidden tools for this role: {', '.join(sorted(denied))}")
        for name in sorted(allowed):
            child.register(parent_tools._tools[name])
        child_session = Session(settings, memory=None, session_id=f"subagent:{spec.label}")
        messages = child_session.history + [{"role": "user", "content": spec.task}]
        result = run_loop(
            client=client,
            model=spec.model or settings.model,
            system=spec.system or "You are a focused Tini sub-agent. Complete only the assigned task.",
            messages=messages,
            tools=child,
            max_iterations=spec.max_iterations,
            max_tokens=settings.max_tokens,
            observer=None,
        )
        if cancel.is_set():
            raise TimeoutError("sub-agent cancellation requested")
        child_session.add_exchange(spec.task, result.reply)
        return result.reply, result.usage

    manager = SubAgentManager(run_child, state_path=settings.home / "subagents.json")
    orchestrator = SpecialistOrchestrator(
        manager, parent_tools, default_specialists(settings.home / "specialists.json"), max_tasks=4,
        state_path=settings.home / "orchestrations.json",
    )
    manager.orchestrator = orchestrator

    def spawn_subagent(task: str = "", label: str = "subagent", model: str = "",
                       system: str = "", tool_names: list[str] | None = None,
                       cwd: str = "", timeout_seconds: int = 300,
                       background: bool = False,
                       _notify=None) -> str:
        try:
            run = manager.spawn(SubAgentSpec(
                task=task, label=label, model=model, system=system,
                tool_names=tuple(tool_names or ()), cwd=cwd,
                timeout_seconds=timeout_seconds,
                permissions=parent_tools.frozen_permissions()), observer=_notify)
            if background:
                return json.dumps({"run_id": run.run_id, "status": run.status, "label": label})
            result = manager.wait(run.run_id)
            return json.dumps(result, ensure_ascii=True)
        except ValueError as exc:
            return f"spawn_subagent rejected: {exc}"

    def list_subagents(parent_session_id: str = "default") -> str:
        return json.dumps(manager.list(parent_session_id), ensure_ascii=True)

    def spawn_subagents(tasks: list[dict] | None = None, background: bool = False, _notify=None) -> str:
        specs = []
        for task in tasks or []:
            if not isinstance(task, dict):
                return "spawn_subagents rejected: each task must be an object"
            specs.append(SubAgentSpec(
                task=str(task.get("task", "")), label=str(task.get("label", "subagent")),
                model=str(task.get("model", "")), system=str(task.get("system", "")),
                tool_names=tuple(task.get("tool_names") or ()), cwd=str(task.get("cwd", "")),
                timeout_seconds=int(task.get("timeout_seconds", 300)),
                permissions=parent_tools.frozen_permissions(),
            ))
        try:
            runs = manager.spawn_many(specs, observer=_notify)
            if not background:
                runs = [manager.wait(run.run_id) for run in runs]
                return json.dumps({"runs": runs}, ensure_ascii=True)
            return json.dumps({"runs": [run.public() for run in runs]}, ensure_ascii=True)
        except (TypeError, ValueError) as exc:
            return f"spawn_subagents rejected: {exc}"

    def get_subagent_result(run_id: str = "") -> str:
        run = manager.get(run_id)
        return json.dumps(run, ensure_ascii=True) if run else f"No sub-agent run '{run_id}' found."

    def cancel_subagent(run_id: str = "") -> str:
        run = manager.cancel(run_id)
        return json.dumps(run, ensure_ascii=True) if run else f"No sub-agent run '{run_id}' found."

    def orchestrate_specialists(tasks: list[dict] | None = None,
                                parent_session_id: str = "default",
                                _notify=None) -> str:
        try:
            return orchestrator.run_json(tasks or [], parent_session_id=parent_session_id,
                                         observer=_notify)
        except (TypeError, ValueError) as exc:
            return f"orchestrate_specialists rejected: {exc}"

    def route_to_specialist(message: str = "", parent_session_id: str = "default",
                            _notify=None) -> str:
        decision = route_specialist(message, orchestrator.registry)
        if decision is None:
            if _notify:
                _notify("specialist_route", {"decision": "leader", "reason": "ambiguous or unsupported intent"})
            return json.dumps({"decision": "leader", "reason": "ambiguous or unsupported intent"})
        if _notify:
            _notify("specialist_route", {"decision": decision.specialist,
                                          "confidence": decision.confidence,
                                          "reason": decision.reason})
        return orchestrator.run_json([{
            "task_id": "routed",
            "specialist": decision.specialist,
            "task": message,
        }], parent_session_id=parent_session_id, observer=_notify)

    common = {"type": "string"}
    return [
        Tool("spawn_subagent", "Run an isolated child and return its result; use background=true only when you do not need the result now.", {
            "type": "object", "properties": {
                "task": common, "label": common, "model": common, "system": common,
                "tool_names": {"type": "array", "items": common}, "cwd": common,
                "timeout_seconds": {"type": "integer"}, "background": {"type": "boolean"}}, "required": ["task"]},
             spawn_subagent, wants_notify=True),
        Tool("spawn_subagents", "Run independent child agents in parallel and return all results; use background=true only when you do not need them now.", {
            "type": "object", "properties": {
                "tasks": {"type": "array", "items": {"type": "object", "properties": {
                    "task": common, "label": common, "model": common, "system": common,
                    "tool_names": {"type": "array", "items": common}, "cwd": common,
                    "timeout_seconds": {"type": "integer"},
                }, "required": ["task"]}}, "background": {"type": "boolean"}}, "required": ["tasks"]},
             spawn_subagents, wants_notify=True),
        Tool("list_subagents", "List native child-agent runs for this session.", {
            "type": "object", "properties": {"parent_session_id": common}}, list_subagents),
        Tool("get_subagent_result", "Read a native child-agent result by run ID.", {
            "type": "object", "properties": {"run_id": common}, "required": ["run_id"]},
             get_subagent_result),
        Tool("cancel_subagent", "Cancel a queued or running native child agent.", {
            "type": "object", "properties": {"run_id": common}, "required": ["run_id"]},
             cancel_subagent),
        Tool("orchestrate_specialists",
             "Run up to four named specialists in parallel and return ordered findings plus failures.", {
                 "type": "object", "properties": {
                     "tasks": {"type": "array", "items": {"type": "object", "properties": {
                         "task_id": common, "specialist": common, "task": common,
                     }, "required": ["specialist", "task"]}},
                     "parent_session_id": common,
                 }, "required": ["tasks"]}, orchestrate_specialists, wants_notify=True),
        Tool("route_to_specialist",
             "Automatically route a request to the best registered specialist; ambiguous requests stay with the leader.", {
                 "type": "object", "properties": {
                     "message": common, "parent_session_id": common,
                 }, "required": ["message"]}, route_to_specialist, wants_notify=True),
    ], manager