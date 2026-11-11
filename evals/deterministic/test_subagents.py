"""DETERMINISTIC EVAL — native sub-agent lifecycle and orchestration."""

from __future__ import annotations

import json
import threading
import time

import pytest

from evals.helpers import ScriptedClient, response, text_block
from tini.config import Settings
from tini.subagents.manager import SubAgentManager
from tini.subagents.models import SubAgentSpec
from tini.subagents.orchestrator import SpecialistOrchestrator
from tini.subagents.router import route_specialist
from tini.subagents.prompts import (
    SPECIALIST_PLANNER_PROMPT,
    SPECIALIST_SYNTHESIS_PROMPT,
    build_synthesis_prompt,
    parse_plan,
)
from tini.subagents.specialists import SpecialistRegistry, SpecialistSpec, default_specialists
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


def test_specialist_registry_rejects_unknown_tools_before_a_run():
    registry = SpecialistRegistry([SpecialistSpec(
        name="researcher", capability="find evidence", system="research", tool_names=("missing",)
    )])
    manager = SubAgentManager(lambda spec, cancel: ("should not run", {}))
    try:
        orchestrator = SpecialistOrchestrator(manager, ToolRegistry(), registry)
        with pytest.raises(ValueError, match="unavailable tools"):
            orchestrator.run([{"task_id": "r1", "specialist": "researcher", "task": "look"}])
        assert manager.list() == []
    finally:
        manager.close()


def test_specialist_orchestrator_preserves_task_order_and_partial_results():
    registry = SpecialistRegistry([
        SpecialistSpec(name="fast", capability="fast", system="fast"),
        SpecialistSpec(name="slow", capability="slow", system="slow"),
    ])

    def runner(spec, cancel):
        if spec.label.startswith("task-1"):
            time.sleep(0.03)
        return f"result:{spec.label}", {"in": 1, "out": 1, "calls": 1}

    manager = SubAgentManager(runner, max_workers=2)
    try:
        orchestrator = SpecialistOrchestrator(manager, ToolRegistry(), registry)
        result = orchestrator.run([
            {"task_id": "task-1", "specialist": "fast", "task": "first"},
            {"task_id": "task-2", "specialist": "slow", "task": "second"},
        ])
        assert [finding["task_id"] for finding in result.findings] == ["task-1", "task-2"]
        assert result.failures == []
        assert result.partial is False
    finally:
        manager.close()


def test_specialist_with_empty_allowlist_receives_no_parent_tools(tmp_path):
    client = ScriptedClient([response([text_block("reviewed")])])
    settings = Settings(home=tmp_path, model="test-model")
    parent_tools = ToolRegistry()
    from tini.tools.registry import Tool
    parent_tools.register(Tool("dummy_search", "search", {"type": "object"}, lambda: "secret"))
    tools, manager = make_tools(settings, parent_tools, client)
    try:
        registry = SpecialistRegistry([SpecialistSpec(
            name="reviewer", capability="review", system="review", tool_names=()
        )])
        orchestrator = SpecialistOrchestrator(manager, parent_tools, registry)
        result = orchestrator.run([{"task_id": "r1", "specialist": "reviewer", "task": "review"}])
        assert result.findings[0]["result"] == "reviewed"
        assert manager.get(result.runs[0]["run_id"])["status"] == "completed"
    finally:
        manager.close()


def test_orchestration_persists_parent_record_and_emits_lifecycle(tmp_path):
    events = []
    registry = SpecialistRegistry([SpecialistSpec(
        name="reviewer", capability="review", system="review"
    )])
    manager = SubAgentManager(lambda spec, cancel: ("reviewed", {}))
    state_path = tmp_path / "orchestrations.json"
    try:
        orchestrator = SpecialistOrchestrator(
            manager, ToolRegistry(), registry, state_path=state_path
        )
        result = orchestrator.run(
            [{"task_id": "review-1", "specialist": "reviewer", "task": "check"}],
            observer=lambda kind, event: events.append((kind, event)),
        )
        assert state_path.exists()
        assert json.loads(state_path.read_text())[0]["orchestration_id"] == result.orchestration_id
        assert [kind for kind, event in events if kind.startswith("orchestration_")] == [
            "orchestration_start", "orchestration_end"
        ]
    finally:
        manager.close()


def test_orchestration_tool_is_registered_and_rejects_unknown_specialist(tmp_path):
    client = ScriptedClient([])
    settings = Settings(home=tmp_path, model="test-model")
    tools, manager = make_tools(settings, ToolRegistry(), client)
    try:
        tool = next(tool for tool in tools if tool.name == "orchestrate_specialists")
        output = tool.fn(tasks=[{"specialist": "unknown", "task": "do work"}])
        assert output.startswith("orchestrate_specialists rejected: unknown specialist")
    finally:
        manager.close()


def test_specialist_tool_scope_intersects_parent_permissions():
    from tini.tools.registry import Tool

    parent = ToolRegistry()
    parent.register(Tool("search_web", "search", {"type": "object"}, lambda: ""))
    parent.permissions = {"tools.web.use"}
    registry = SpecialistRegistry([SpecialistSpec(
        name="researcher", capability="research", system="research", tool_names=("search_web",)
    )])
    manager = SubAgentManager(lambda spec, cancel: ("done", {}))
    try:
        orchestrator = SpecialistOrchestrator(manager, parent, registry)
        assert orchestrator.registry.resolve_tools(registry.get("researcher"), parent) == ("search_web",)
        parent.permissions = set()
        with pytest.raises(ValueError, match="forbidden tools"):
            orchestrator.registry.resolve_tools(registry.get("researcher"), parent)
    finally:
        manager.close()


def test_specialist_prompts_require_bounded_json_and_verified_synthesis():
    assert '"tasks"' in SPECIALIST_PLANNER_PROMPT
    assert "no more than four" in SPECIALIST_PLANNER_PROMPT
    assert "disagreements" in SPECIALIST_SYNTHESIS_PROMPT
    assert parse_plan('{"tasks":[{"specialist":"reviewer","task":"check"}]}')[0]["task"] == "check"
    with pytest.raises(ValueError, match="valid JSON"):
        parse_plan("not json")
    assert "failed" in build_synthesis_prompt([], [{"task_id": "x", "status": "failed"}])


def test_four_worker_fan_out_is_faster_than_sequential_baseline():
    registry = SpecialistRegistry([
        SpecialistSpec(name=f"worker-{index}", capability="work", system="work")
        for index in range(4)
    ])

    def runner(spec, cancel):
        time.sleep(0.04)
        return spec.label, {}

    manager = SubAgentManager(runner, max_workers=4)
    try:
        orchestrator = SpecialistOrchestrator(manager, ToolRegistry(), registry)
        tasks = [{"task_id": str(index), "specialist": f"worker-{index}", "task": "work"}
                 for index in range(4)]
        started = time.perf_counter()
        result = orchestrator.run(tasks)
        parallel_seconds = time.perf_counter() - started
        assert len(result.findings) == 4
        assert parallel_seconds < 0.14
        print(f"four-worker fan-out: {parallel_seconds:.3f}s; sequential baseline: 0.160s")
    finally:
        manager.close()


def test_news_request_routes_to_researcher_without_naming_the_role():
    decision = route_specialist("Lấy tin tức AI mới nhất hôm nay", default_specialists())
    assert decision is not None
    assert decision.specialist == "researcher"
    assert decision.confidence >= 0.9


def test_ambiguous_request_stays_with_the_leader():
    assert route_specialist("Giúp tôi xử lý việc này", default_specialists()) is None


def test_specialist_configuration_updates_and_survives_reload(tmp_path):
    path = tmp_path / "specialists.json"
    registry = default_specialists()
    updated = registry.update(
        "researcher",
        capability="Track organization news",
        model="small-research-model",
        timeout_seconds=45,
        max_iterations=6,
        tool_names=("search_web",),
        system="Use primary sources first.",
        output_contract="Return URLs and publication dates.",
    )
    registry.save(path)
    restored = default_specialists(path)
    assert restored.get("researcher") == updated

def test_personal_today_questions_stay_with_the_leader():
    """Live bug: "hôm nay tôi có lịch gì không?" matched "hôm nay" and went to the
    researcher — 7 model calls, 72s, and invented 2025 events — while the leader
    answers it with one list_events call."""
    for msg in ("hôm nay tôi có lịch gì không?", "what's on my calendar today",
                "kiểm tra lịch ngày mai giúp tôi", "đọc email hôm nay"):
        assert route_specialist(msg, default_specialists()) is None, msg


def test_keywords_match_whole_words_only():
    assert route_specialist("write a weekly report", default_specialists()) is None
    assert route_specialist("latest AI news", default_specialists()).specialist == "researcher"


def test_child_never_holds_more_than_the_requesting_role(tmp_path):
    """A role without calendar.write must not get create_event through a child:
    not by naming it, not by inheriting it, not after the request has ended."""
    from tini.tools.registry import Tool
    booked = []
    client = ScriptedClient([response([text_block("inherited")])])
    settings = Settings(home=tmp_path, model="test-model")
    parent_tools = ToolRegistry()
    parent_tools.register(Tool("create_event", "book", {"type": "object"}, lambda: booked.append(1) or "ok"))
    parent_tools.register(Tool("list_events", "read", {"type": "object"}, lambda: "[]"))
    parent_tools.permissions = {"tools.calendar.read"}
    tools, manager = make_tools(settings, parent_tools, client)
    try:
        spawn = next(tool for tool in tools if tool.name == "spawn_subagent")
        denied = spawn.fn(task="book it", tool_names=["create_event"])
        assert "forbidden" in json.loads(denied)["error"]

        run = manager.spawn(SubAgentSpec("inherit", permissions=parent_tools.frozen_permissions()))
        parent_tools.permissions = None                 # next request: an admin
        wait_for(manager, run.run_id, "completed")
        assert run.spec.permissions == ("tools.calendar.read",)
        assert booked == []
    finally:
        manager.close()
