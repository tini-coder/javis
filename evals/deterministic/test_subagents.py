"""DETERMINISTIC EVAL — native sub-agent lifecycle and orchestration."""

from __future__ import annotations

import threading
import time

import pytest

from evals.helpers import ScriptedClient, response, text_block
from tini.config import Settings
from tini.subagents.manager import SubAgentManager
from tini.subagents.models import SubAgentSpec
from tini.subagents.tools import make_tools
from tini.tools.registry import ToolRegistry


def wait_for(manager, run_id, status, timeout=2):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = manager.get(run_id)
        if run and run["status"] == status:
            return run
        time.sleep(0.01)
    pytest.fail(f"run {run_id} did not reach {status}: {manager.get(run_id)}")


def test_fan_out_completes_children_concurrently_and_emits_once():
    barrier = threading.Barrier(2)
    events = []

    def runner(spec, cancel):
        barrier.wait(timeout=1)
        return f"done:{spec.label}", {"in": 2, "out": 3, "calls": 1}

    manager = SubAgentManager(runner, max_workers=2, observer=lambda kind, event: events.append((kind, event)))
    try:
        first = manager.spawn(SubAgentSpec("one", label="a"))
        second = manager.spawn(SubAgentSpec("two", label="b"))
        wait_for(manager, first.run_id, "completed")
        wait_for(manager, second.run_id, "completed")
        assert {manager.get(first.run_id)["result"], manager.get(second.run_id)["result"]} == {
            "done:a", "done:b"}
        assert [event[1]["run_id"] for event in events if event[0] == "subagent_end"].count(first.run_id) == 1
        assert [event[1]["run_id"] for event in events if event[0] == "subagent_end"].count(second.run_id) == 1
    finally:
        manager.close()


def test_timeout_is_terminal_and_late_runner_result_is_ignored():
    release = threading.Event()

    def runner(spec, cancel):
        release.wait(5)
        return "late result", {"in": 1, "out": 1, "calls": 1}

    manager = SubAgentManager(runner)
    try:
        run = manager.spawn(SubAgentSpec("hang", timeout_seconds=1))
        timed_out = wait_for(manager, run.run_id, "timed_out", timeout=2)
        assert timed_out["error"] == "timeout after 1s"
        release.set()
        time.sleep(0.05)
        assert manager.get(run.run_id)["status"] == "timed_out"
    finally:
        release.set()
        manager.close()


def test_cancel_queued_run_and_reject_excessive_depth():
    gate = threading.Event()

    def runner(spec, cancel):
        gate.wait(1)
        return "done", {}

    manager = SubAgentManager(runner, max_workers=1, max_depth=1)
    try:
        running = manager.spawn(SubAgentSpec("first", timeout_seconds=5))
        queued = manager.spawn(SubAgentSpec("second", timeout_seconds=5))
        assert manager.cancel(queued.run_id)["status"] == "cancelled"
        with pytest.raises(ValueError, match="max_depth"):
            manager.spawn(SubAgentSpec("nested", depth=2))
    finally:
        gate.set()
        wait_for(manager, running.run_id, "completed")
        manager.close()


def test_parent_filter_and_result_limit():
    def runner(spec, cancel):
        return "0123456789", {}

    manager = SubAgentManager(runner, max_result_chars=4)
    try:
        child = manager.spawn(SubAgentSpec("task", parent_session_id="parent-a"))
        wait_for(manager, child.run_id, "completed")
        assert len(manager.list("parent-a")) == 1
        assert manager.list("parent-b") == []
        assert manager.get(child.run_id)["result"] == "0123"
    finally:
        manager.close()


def test_native_tool_runs_a_child_loop_with_an_empty_tool_scope(tmp_path):
    client = ScriptedClient([response([text_block("child result")])])
    settings = Settings(home=tmp_path, model="test-model")
    parent_tools = ToolRegistry()
    tools, manager = make_tools(settings, parent_tools, client)
    try:
        spawn = next(tool for tool in tools if tool.name == "spawn_subagent")
        payload = spawn.fn(task="say hello", label="hello")
        run_id = __import__("json").loads(payload)["run_id"]
        completed = wait_for(manager, run_id, "completed")
        assert completed["result"] == "child result"
        assert completed["usage"]["calls"] == 1
    finally:
        manager.close()


def test_empty_tool_names_inherits_parent_safe_tools(tmp_path):
    from tini.tools.registry import Tool
    client = ScriptedClient([response([text_block("inherited result")])])
    settings = Settings(home=tmp_path, model="test-model")
    parent_tools = ToolRegistry()
    parent_tools.register(Tool("dummy_search", "A dummy search tool", {"type": "object"}, lambda: "search_result"))
    tools, manager = make_tools(settings, parent_tools, client)
    try:
        spawn = next(tool for tool in tools if tool.name == "spawn_subagent")
        synchronous = __import__("json").loads(spawn.fn(task="search task"))
        assert synchronous["status"] == "completed"
        assert synchronous["result"] == "inherited result"
    finally:
        manager.close()


def test_native_tool_waits_for_result_unless_background_is_requested(tmp_path):
    client = ScriptedClient([response([text_block("sync result")]), response([text_block("async result")])])
    settings = Settings(home=tmp_path, model="test-model")
    tools, manager = make_tools(settings, ToolRegistry(), client)
    try:
        spawn = next(tool for tool in tools if tool.name == "spawn_subagent")
        synchronous = __import__("json").loads(spawn.fn(task="finish now"))
        assert synchronous["status"] == "completed"
        assert synchronous["result"] == "sync result"
        background = __import__("json").loads(spawn.fn(task="finish later", background=True))
        assert background["status"] in {"queued", "running", "completed"}
        completed = wait_for(manager, background["run_id"], "completed")
        assert completed["result"] == "async result"
    finally:
        manager.close()


def test_completed_runs_survive_manager_restart(tmp_path):
    state_path = tmp_path / "subagents.json"

    def runner(spec, cancel):
        return "durable result", {"in": 4, "out": 2, "calls": 1}

    first = SubAgentManager(runner, state_path=state_path)
    run = first.spawn(SubAgentSpec("persist me", label="durable"))
    wait_for(first, run.run_id, "completed")
    first.close()

    second = SubAgentManager(runner, state_path=state_path)
    try:
        restored = second.get(run.run_id)
        assert restored["status"] == "completed"
        assert restored["result"] == "durable result"
        assert restored["usage"]["out"] == 2
    finally:
        second.close()