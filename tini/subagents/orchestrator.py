"""Capability-based orchestration over the native sub-agent manager."""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tini.subagents.manager import SubAgentManager
from tini.subagents.models import SubAgentSpec
from tini.subagents.specialists import SpecialistRegistry
from tini.tools.registry import ToolRegistry


@dataclass(frozen=True)
class SpecialistTask:
    task_id: str
    specialist: str
    task: str


@dataclass
class OrchestrationResult:
    orchestration_id: str
    tasks: list[dict[str, Any]]
    runs: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    failures: list[dict[str, Any]]

    @property
    def partial(self) -> bool:
        return bool(self.failures)

    def as_dict(self) -> dict[str, Any]:
        return {
            "orchestration_id": self.orchestration_id,
            "tasks": self.tasks,
            "runs": self.runs,
            "findings": self.findings,
            "failures": self.failures,
            "partial": self.partial,
        }


class SpecialistOrchestrator:
    def __init__(self, manager: SubAgentManager, parent_tools: ToolRegistry,
                 registry: SpecialistRegistry, *, max_tasks: int = 4,
                 state_path: Path | None = None):
        self.manager = manager
        self.parent_tools = parent_tools
        self.registry = registry
        self.max_tasks = max_tasks
        self.state_path = state_path
        self._records: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._load()

    def run(self, tasks: list[dict[str, Any]], *, parent_session_id: str = "default",
            observer=None) -> OrchestrationResult:
        normalized = self._normalize(tasks)
        orchestration_id = f"orch-{uuid.uuid4().hex[:12]}"
        if observer:
            observer("orchestration_start", {
                "orchestration_id": orchestration_id,
                "tasks": [item.__dict__ for item in normalized],
            })
        specs = []
        for item in normalized:
            specialist = self.registry.get(item.specialist)
            tools = self.registry.resolve_tools(specialist, self.parent_tools)
            prompt = f"{item.task}\n\nOutput contract: {specialist.output_contract}"
            specs.append(SubAgentSpec(
                task=prompt,
                label=f"{item.task_id}:{specialist.name}",
                parent_session_id=parent_session_id,
                model=specialist.model,
                system=specialist.system,
                tool_names=tools,
                timeout_seconds=specialist.timeout_seconds,
                max_iterations=specialist.max_iterations,
                depth=0,
                inherit_tools=False,
                permissions=self.parent_tools.frozen_permissions(),
            ))

        runs = self.manager.spawn_many(specs, observer=observer)
        completed = [self.manager.wait(run.run_id) for run in runs]
        findings, failures = [], []
        public_runs = []
        for item, run in zip(normalized, completed):
            record = run or {"status": "failed", "error": "run disappeared"}
            public_runs.append(record)
            if record.get("status") == "completed":
                findings.append({
                    "task_id": item.task_id,
                    "specialist": item.specialist,
                    "run_id": record.get("run_id", ""),
                    "result": record.get("result", ""),
                })
            else:
                failures.append({
                    "task_id": item.task_id,
                    "specialist": item.specialist,
                    "run_id": record.get("run_id", ""),
                    "status": record.get("status", "failed"),
                    "error": record.get("error", ""),
                })
        result = OrchestrationResult(
            orchestration_id=orchestration_id,
            tasks=[item.__dict__ for item in normalized],
            runs=public_runs,
            findings=findings,
            failures=failures,
        )
        record = result.as_dict()
        with self._lock:
            self._records[orchestration_id] = record
            self._save_locked()
        if observer:
            observer("orchestration_end", {
                "orchestration_id": orchestration_id,
                "partial": result.partial,
                "findings": len(result.findings),
                "failures": len(result.failures),
            })
        return result

    def run_json(self, tasks: list[dict[str, Any]], *, parent_session_id: str = "default",
                 observer=None) -> str:
        return json.dumps(self.run(tasks, parent_session_id=parent_session_id,
                                   observer=observer).as_dict(), ensure_ascii=True)

    def _normalize(self, tasks: list[dict[str, Any]]) -> list[SpecialistTask]:
        if not isinstance(tasks, list) or not tasks:
            raise ValueError("orchestration requires at least one task")
        if len(tasks) > self.max_tasks:
            raise ValueError(f"orchestration supports at most {self.max_tasks} tasks")
        normalized = []
        seen: set[str] = set()
        for index, raw in enumerate(tasks, 1):
            if not isinstance(raw, dict):
                raise ValueError("each orchestration task must be an object")
            task_id = str(raw.get("task_id") or f"task-{index}").strip()
            specialist = str(raw.get("specialist") or "").strip()
            task = str(raw.get("task") or "").strip()
            if not task_id or not specialist or not task:
                raise ValueError("each task requires task_id, specialist, and task")
            if task_id in seen:
                raise ValueError(f"duplicate task_id '{task_id}'")
            seen.add(task_id)
            normalized.append(SpecialistTask(task_id, specialist, task))
        return normalized

    def records(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._records.values())

    def _save_locked(self) -> None:
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(list(self._records.values()), ensure_ascii=True), encoding="utf-8")
        temporary.replace(self.state_path)

    def _load(self) -> None:
        if self.state_path is None or not self.state_path.exists():
            return
        try:
            records = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(records, list):
            for record in records:
                if isinstance(record, dict) and record.get("orchestration_id"):
                    self._records[record["orchestration_id"]] = record
