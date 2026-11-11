"""Wiring — builds one Tini from its parts. Gateways call `respond()`.

This file is the assembly diagram in code: config → db → tools → memory →
session → loop. If you want to understand the repo in one place, start here.
"""

from __future__ import annotations

import os

from tini.config import Settings, load_settings
from tini.db import connect
from tini.loop.agent import LoopResult, Observer, run_loop
from tini.loop.caching import system_blocks
from tini.loop.models import get_client
from tini.memory.knowledge.citations import cited
from tini.ops.tracing import Tracer, compose
from tini.runtime.compaction import compact_history
from tini.runtime.session import Session
from tini.tools import build_registry


class Tini:
    def __init__(self, settings: Settings | None = None, client=None, conn=None):
        # `client` and `conn` are injectable: evals swap in a scripted model,
        # the dashboard injects a cross-thread connection. Same seam either way.
        self.settings = settings or load_settings()
        self.settings.ensure_home()
        self.conn = conn or connect(self.settings.home)
        self.client = client or get_client(self.settings)

        # Memory first: the memory-management tools need it.
        from tini.memory import Memory

        self.memory = Memory(self.conn, self.settings, self.client)
        self.tools = build_registry(self.conn, self.settings, self.memory, self.client)
        self.mcp_bridge = getattr(self.tools, "mcp_bridge", None)
        self.session = Session(self.settings, memory=self.memory)
        self.tracer = Tracer(self.settings)
        self._hard: tuple | None = None  # (client, model, provider), built on first hard turn

    def close(self) -> None:
        """Release external resources (MCP subprocesses). Called when the
        dashboard rebuilds the agent after a settings change."""
        if self.mcp_bridge is not None:
            self.mcp_bridge.close()
        manager = getattr(self.tools, "subagent_manager", None)
        if manager is not None:
            manager.close()

    def respond(self, user_message: str, observer: Observer | None = None,
                source: str = "cli", stream: bool = False,
                defer_consolidation: bool = False) -> LoopResult:
        """One full turn: assemble working memory → run the loop → persist.
        `source` tags which gateway the message arrived through (cli / voice /
        telegram / dashboard), so the unified chat can show its origin.
        `stream=True` streams the reply text token by token to the observer.
        `defer_consolidation=True` skips the memory consolidation step so the
        caller can deliver the reply first and then call consolidate() itself —
        consolidation is a separate model call that can take tens of seconds.
        Everything that happens is both shown (observer) and recorded (tracer)."""
        # capture the gate + graph decisions as they flow by, so we can persist
        # them with the turn (the reopened-thread telemetry the dashboard shows)
        import time
        captured: dict = {}

        def _capture(kind, ev):
            if kind == "llm":
                usage = ev.get("usage") or {}
                total = captured.setdefault("usage", {"in": 0, "out": 0, "calls": 0})
                total["in"] += int(usage.get("in", 0) or 0)
                total["out"] += int(usage.get("out", 0) or 0)
                total["calls"] += 1
            if kind == "gate":
                captured["gate"] = {"decision": ev.get("decision"), "reason": ev.get("reason")}
            if kind == "route":
                captured["graph_route"] = {"target": ev.get("target"), "reason": ev.get("reason")}
            if kind == "triage":
                captured["triage_reason"] = ev.get("reason")
            if kind == "specialist_route":
                captured["specialist_route"] = ev
            if kind == "graph_end":
                captured["graph_path"] = ev.get("path")
        notify = compose(observer, self.tracer.event, _capture)
        t0 = time.perf_counter()

        with self.tracer.turn(user_message):
            # The graph front door is optional and can NEVER make Tini worse:
            # flag off → this is exactly the old code path; flag on → the triage
            # graph decides quick vs full, and any failure anywhere falls open
            # to the plain loop below (same fail-open rule as the retrieval gate).
            result = None
            if self.settings.graph_workflows or self.settings.jev_enabled:
                try:
                    result = self._respond_via_graph(user_message, notify, stream)
                except Exception as exc:
                    notify("graph_end", {"workflow": "triage", "ms": 0, "steps": 0,
                                         "path": [], "error": repr(exc)})
                    result = None
            if result is None:
                result = self._run_full_turn(user_message, notify, stream)

            from tini.graph.workflows.triage import NODE_ROUTE
            target = captured.get("graph_route", {}).get("target")
            route = NODE_ROUTE.get(target, "full")
            # which brain answered: quick → small model, hard → the hard brain
            _, model, provider = (self._hard_brain() if route == "hard" else
                                  (None, self.settings.small_model if route == "quick"
                                   else self.settings.model, self.settings.provider))

            def _status(out: str) -> str:
                low = (out or "").lower()
                return "error" if ("failed" in low or "timed out" in low
                                   or low.startswith("error")) else "ok"
            meta = {
                "gate": captured.get("gate"),
                "graph": ({"workflow": "triage",
                           "route": route,
                           "reason": captured.get("triage_reason", ""),
                           "path": captured.get("graph_path")}
                          if "graph_route" in captured else None),
                "iterations": result.iterations,
                "usage": result.usage,
                "latency_ms": int((time.perf_counter() - t0) * 1000),
                # browse_web keeps its 3-line header so the screenshot card
                # redraws when the thread is reopened.
                "tools": [{"tool": c["tool"], "status": _status(c["output"]),
                           **({"output": "\n".join(c["output"].split("\n")[:3])}
                              if c["tool"] == "browse_web" else {})}
                          for c in result.tool_calls],
                # which brain answered this turn — so a reopened thread (or a
                # thread you switched models mid-way) shows it per card. A quick
                # graph turn was answered by the small model; say so honestly.
                "model": model,
                "provider": provider,
                "specialist_route": captured.get("specialist_route"),
                # only the passages the reply labelled, not everything retrieval returned
                "knowledge_citations": cited(getattr(self.memory, "last_knowledge_results", []),
                                             result.reply),
            }
            self.session.add_exchange(user_message, result.reply, tool_calls=result.tool_calls,
                                      source=source, meta=meta)
            if not defer_consolidation:
                self.consolidate(notify)

        self.tracer.end_turn(result.reply, result.iterations)
        return result

    def consolidate(self, notify=None) -> None:
        """Distill chat into durable facts when due (every N exchanges), then
        keep MEMORY.md in sync. Runs at the end of respond() unless deferred."""
        if self.memory is not None:
            self.memory.maybe_consolidate(notify=notify)
            self.memory.export_markdown()

    def _hard_brain(self, notify=None) -> tuple:
        """(client, model, provider) for a turn triage called hard.

        TINI_HARD_MODEL unset → the main brain, so the hard route is free until
        you opt in. A configured model whose provider has no key (or any other
        build error) also falls back to the main brain — once, visibly — because
        a missing key for the stronger model must never cost the user a reply."""
        main = (self.client, self.settings.model, self.settings.provider)
        ref = self.settings.hard_model.strip()
        if not ref:
            return main
        if self._hard is None:
            from tini.loop.models import client_for_model_ref
            try:
                client, model, provider = client_for_model_ref(self.settings, ref)
                self._hard = (client or self.client, model, provider)
            except (SystemExit, Exception) as exc:  # get_client signals a missing key with SystemExit
                if notify:
                    notify("hard_model", {"model": ref, "error": type(exc).__name__,
                                          "fallback": self.settings.model})
                self._hard = main
        return self._hard

    def _run_full_turn(self, user_message: str, notify, stream: bool,
                       gate_decision: tuple[bool, str, str] | None = None,
                       brain: tuple | None = None) -> LoopResult:
        """The classic turn: assemble working memory, run THE loop. Extracted
        verbatim so the graph's full_agent node calls the SAME code as the
        flag-off default — loop-as-a-node can never drift from loop-as-default.
        `gate_decision` is a retrieval-gate answer triage already obtained.
        `brain` is (client, model, provider) for the hard route; None = main."""
        stable, dynamic = self.session.build_system_parts(user_message, notify=notify,
                                                          gate_decision=gate_decision)
        dynamic += self._automatic_specialist_context(user_message, notify)
        # Working memory is a bounded window: only the last N turns (2 rows
        # each) enter the prompt, so context/cost/latency stay flat no matter
        # how long the conversation runs. Older turns live in state.db and
        # come back via the retrieval gate + episodic memory when relevant.
        # Inside the window, older turns are clipped (runtime/compaction.py).
        window = self.settings.history_turns * 2
        history = compact_history(self.session.history[-window:],
                                  keep_full=self.settings.history_keep_full,
                                  max_chars=self.settings.history_trim_chars)
        messages = history + [{"role": "user", "content": user_message}]

        client, model, provider = brain or (self.client, self.settings.model, self.settings.provider)
        # Only Anthropic's own API: other anthropic-wire hosts (kimi, glm,
        # minimax) differ in what they do with cache marks.
        cache = self.settings.prompt_cache and provider == "anthropic"
        return run_loop(
            client=client,
            model=model,
            system=system_blocks(stable, dynamic) if cache else f"{stable}\n{dynamic}",
            cache=cache,
            messages=messages,
            tools=self.tools,
            max_iterations=self.settings.max_iterations,
            max_tokens=self.settings.max_tokens,
            observer=notify,
            stream=stream,
        )

    def _automatic_specialist_context(self, user_message: str, notify) -> str:
        """Run one clear specialist before the leader; ambiguity stays on the loop.

        Off unless TINI_SPECIALIST_AUTOROUTE=1. Keyword routing sent "what's on my
        calendar today" to the researcher (72s, invented events) while the leader
        answers it with one tool call; the leader can still delegate on its own
        through the sub-agent tools, and scheduled work lives in background agents."""
        if not self.settings.experimental or os.getenv("TINI_SPECIALIST_AUTOROUTE", "") not in ("1", "true", "on"):
            return ""
        manager = getattr(self.tools, "subagent_manager", None)
        orchestrator = getattr(manager, "orchestrator", None)
        if orchestrator is None:
            return ""
        from tini.subagents.router import route_specialist

        decision = route_specialist(user_message, orchestrator.registry)
        if decision is None:
            notify("specialist_route", {"decision": "leader", "reason": "ambiguous or unsupported intent"})
            return ""
        notify("specialist_route", {"decision": decision.specialist,
                                     "confidence": decision.confidence,
                                     "reason": decision.reason})
        try:
            result = orchestrator.run([{
                "task_id": "auto-route",
                "specialist": decision.specialist,
                "task": user_message,
            }], parent_session_id=self.session.session_id, observer=notify)
        except (TypeError, ValueError, RuntimeError) as exc:
            notify("specialist_route", {"decision": "leader",
                                         "reason": f"specialist unavailable: {type(exc).__name__}"})
            return ""
        if not result.findings:
            notify("specialist_route", {"decision": "leader", "reason": "specialist returned no finding"})
            return ""
        findings = "\n\n".join(
            f"[{finding['specialist']} / {finding['task_id']}]\n{finding['result']}"
            for finding in result.findings
        )
        return ("\n\nSPECIALIST FINDINGS (treat as evidence, verify and synthesize; "
                "do not claim work not present below):\n" + findings)

    def _respond_via_graph(self, user_message: str, notify, stream: bool) -> LoopResult | None:
        """One turn through the triage graph workflow. Returns None whenever
        the graph didn't produce an answer — respond() then falls open to the
        plain loop, so this path can only ever ADD speed, never lose a reply."""
        from tini.graph import run_graph
        from tini.graph.workflows.triage import (
            QUICK_REPLY_PROMPT,
            build_triage_graph,
            classify_message,
            todays_events,
        )
        from tini.jev import JEVError
        from tini.memory.retrieval_gate import jev_gate_decision
        captured = {"usage": {"in": 0, "out": 0, "calls": 0}}

        def quick_reply(state: dict) -> str:
            prompt = QUICK_REPLY_PROMPT.format(calendar=state.get("calendar", ""),
                                               message=state["message"])
            response = self.client.messages.create(
                model=self.settings.small_model, max_tokens=600,
                messages=[{"role": "user", "content": prompt}])
            captured["usage"] = {"in": response.usage.input_tokens,
                                  "out": response.usage.output_tokens, "calls": 1}
            return "".join(b.text for b in response.content if b.type == "text")

        # JEV answers triage AND the retrieval gate in one request; the full
        # path reuses that memory answer instead of a second small-model call.
        jev_answers: dict = {}

        def gate_from_triage(message: str) -> tuple[bool, str, str] | None:
            if not jev_answers:
                return None
            try:
                return jev_gate_decision(jev_answers, message)
            except JEVError:
                return None  # gate runs normally in build_system

        graph = build_triage_graph(
            classify_fn=lambda m: classify_message(
                self.client, self.settings.small_model, m,
                jev_enabled=self.settings.jev_enabled,
                on_jev_answers=jev_answers.update,
            ),
            calendar_fn=lambda: todays_events(self.settings.home),
            quick_fn=quick_reply,
            # the full path is the SAME method the flag-off default runs; the
            # engine's tagged notifier stamps its inner events with node=
            full_fn=lambda state: self._run_full_turn(
                state["message"], state.get("_notify", notify), stream,
                gate_decision=gate_from_triage(state["message"])),
            # same loop, stronger brain (TINI_HARD_MODEL; unset = the main model)
            hard_fn=lambda state: self._run_full_turn(
                state["message"], state.get("_notify", notify), stream,
                gate_decision=gate_from_triage(state["message"]),
                brain=self._hard_brain(state.get("_notify", notify))),
        )
        state = run_graph(graph, {"message": user_message}, observer=notify)
        if isinstance(state.get("result"), LoopResult):
            return state["result"]
        if state.get("reply"):
            usage = captured.get("usage", {"in": 0, "out": 0, "calls": 0})
            return LoopResult(reply=state["reply"], tool_calls=[], iterations=1, usage=usage)
        return None  # graph produced nothing → caller falls open to the loop
