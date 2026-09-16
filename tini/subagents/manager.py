"""Bounded, observable native sub-agent lifecycle management."""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from tini.subagents.models import SubAgentRun, SubAgentSpec, now_iso

Runner = Callable[[SubAgentSpec, threading.Event], tuple[str, dict[str, int]]]
Observer = Callable[[str, dict[str, Any]], None]


class SubAgentManager:
    """Run isolated child tasks without sharing parent conversation state.

    A timed-out thread cannot be force-killed safely in Python. The manager marks
    it timed out immediately and ignores any late completion from that backend.
    Backends that support cooperative cancellation can inspect the event.
    """

    def __init__(self, runner: Runner, *, max_workers: int = 4,
                 max_depth: int = 1, max_result_chars: int = 8000,
                 observer: Observer | None = None, state_path: Path | None = None):
        self.runner = runner
        self.max_workers = max_workers
        self.max_depth = max_depth
        self.max_result_chars = max_result_chars
        self.observer = observer or (lambda kind, event: None)
        self.state_path = state_path
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="tini-subagent")
        self._runs: dict[str, SubAgentRun] = {}
        self._cancel: dict[str, threading.Event] = {}
        self._observers: dict[str, Observer] = {}
        self._lock = threading.RLock()
        self._load()

    def spawn(self, spec: SubAgentSpec, observer: Observer | None = None) -> SubAgentRun:
        if not spec.task.strip():
            raise ValueError("sub-agent task must not be empty")
        if spec.depth > self.max_depth:
            raise ValueError(f"sub-agent depth {spec.depth} exceeds max_depth={self.max_depth}")
        if spec.timeout_seconds <= 0:
            raise ValueError("sub-agent timeout_seconds must be positive")
        run = SubAgentRun(run_id=f"sa-{uuid.uuid4().hex[:12]}", spec=spec)
        cancel = threading.Event()
        with self._lock:
            self._runs[run.run_id] = run
            self._cancel[run.run_id] = cancel
            self._observers[run.run_id] = observer or self.observer
            run.future = self._pool.submit(self._execute, run, cancel)
            run.future.add_done_callback(lambda future, rid=run.run_id: self._finished(rid, future))
            self._save_locked()
        self._emit("subagent_start", run)
        timer = threading.Timer(spec.timeout_seconds, self._timeout, args=(run.run_id,))
        timer.daemon = True
        timer.start()
        return run

    def spawn_many(self, specs: list[SubAgentSpec], observer: Observer | None = None) -> list[SubAgentRun]:
        """Submit an independent batch; the bounded pool provides fan-out."""
        return [self.spawn(spec, observer=observer) for spec in specs]

    def list(self, parent_session_id: str = "") -> list[dict[str, Any]]:
        with self._lock:
            runs = [r for r in self._runs.values()
                    if not parent_session_id or r.spec.parent_session_id == parent_session_id]
            return [r.public() for r in sorted(runs, key=lambda item: item.created_at)]

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            run = self._runs.get(run_id)
            return run.public() if run else None

    def wait(self, run_id: str) -> dict[str, Any] | None:
        """Wait for a run's normal completion, or return its terminal status."""
        with self._lock:
            run = self._runs.get(run_id)
            future = run.future if run else None
        if run is None:
            return None
        try:
            future.result(timeout=run.spec.timeout_seconds + 1)
        except Exception:
            pass
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            current = self.get(run_id)
            if current and current["status"] not in {"queued", "running"}:
                return current
            time.sleep(0.001)
        return self.get(run_id)

    def cancel(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return None
            if run.status in {"queued", "running"}:
                self._cancel[run_id].set()
                if run.future and run.future.cancel():
                    self._finish_locked(run, "cancelled", "cancelled before execution")
                elif run.status == "queued":
                    self._finish_locked(run, "cancelled", "cancellation requested")
            return run.public()

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _execute(self, run: SubAgentRun, cancel: threading.Event):
        with self._lock:
            if run.status != "queued":
                return
            run.status = "running"
            run.started_at = now_iso()
            self._save_locked()
        self._emit("subagent_running", run)
        if cancel.is_set():
            return
        return self.runner(run.spec, cancel)

    def _finished(self, run_id: str, future: Future) -> None:
        with self._lock:
            run = self._runs[run_id]
            if run.status not in {"queued", "running"}:
                return
            try:
                result, usage = future.result()
                run.result = (result or "")[:self.max_result_chars]
                run.usage = usage or run.usage
                self._finish_locked(run, "completed", "")
            except Exception as exc:
                self._finish_locked(run, "failed", f"{type(exc).__name__}: {exc}")

    def _timeout(self, run_id: str) -> None:
        with self._lock:
            run = self._runs.get(run_id)
            if run and run.status in {"queued", "running"}:
                self._cancel[run_id].set()
                if run.future:
                    run.future.cancel()
                self._finish_locked(run, "timed_out", f"timeout after {run.spec.timeout_seconds}s")

    def _finish_locked(self, run: SubAgentRun, status: str, error: str) -> None:
        run.status = status
        run.error = error
        run.finished_at = now_iso()
        self._save_locked()
        self._emit("subagent_end", run)

    def _emit(self, kind: str, run: SubAgentRun) -> None:
        self._observers.get(run.run_id, self.observer)(kind, run.public())

    def _save_locked(self) -> None:
        if self.state_path is None:
            return
        records = []
        for run in self._runs.values():
            records.append({"run": run.public(), "spec": {
                "task": run.spec.task, "label": run.spec.label,
                "parent_session_id": run.spec.parent_session_id, "model": run.spec.model,
                "system": run.spec.system, "tool_names": list(run.spec.tool_names),
                "cwd": run.spec.cwd, "timeout_seconds": run.spec.timeout_seconds,
                "max_iterations": run.spec.max_iterations, "depth": run.spec.depth,
                "inherit_tools": run.spec.inherit_tools,
            }})
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(records, ensure_ascii=True), encoding="utf-8")
        temporary.replace(self.state_path)

    def _load(self) -> None:
        if self.state_path is None or not self.state_path.exists():
            return
        try:
            records = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for record in records:
            try:
                data, spec_data = record["run"], record["spec"]
                spec = SubAgentSpec(**spec_data)
                run = SubAgentRun(run_id=data["run_id"], spec=spec,
                                  status=data.get("status", "failed"),
                                  created_at=data.get("created_at", now_iso()),
                                  started_at=data.get("started_at", ""),
                                  finished_at=data.get("finished_at", ""),
                                  result=data.get("result", ""), error=data.get("error", ""),
                                  usage=data.get("usage") or {"in": 0, "out": 0, "calls": 0})
                if run.status in {"queued", "running"}:
                    run.status = "failed"
                    run.error = "dashboard restarted before this run completed"
                    run.finished_at = now_iso()
                self._runs[run.run_id] = run
            except (KeyError, TypeError, ValueError):
                continue
        with self._lock:
            self._save_locked()