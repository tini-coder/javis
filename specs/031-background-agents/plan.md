# Implementation Plan: Background Agents

**Spec**: [spec.md](spec.md) · **Branch**: `031-background-agents`

## Architecture

```
dashboard process
 ├─ agents ticker (60s, daemon thread) ──► background.tick(conn, runner, now)
 │                                          ├─ due agents (enabled, next_run_at <= now, not running)
 │                                          └─ run_agent(agent) ─► SubAgentManager-style runner
 │                                                                   (child loop, allowed tools, timeout)
 │                                              │ result text
 │                                              ▼
 │                                     parse LEVEL / TITLE ─► JEV confirm (optional, can only lower)
 │                                              ▼
 │                                     notify? (level >= notify_level, not deduped in 24h)
 │                                       ├─ chat_log: assistant row, source "agent:<id>"
 │                                       └─ alerts: normalized event → SSE /api/alerts/stream
 └─ HTTP API /api/agents* ◄──── #tools/subagents "Background agents" panel (js/agents.js)
```

## Modules

| File | Role |
|---|---|
| `tini/subagents/background.py` (new) | Pure core: schedule math (`next_run`), result parsing (`parse_result`), level combine with JEV, notify decision + dedupe, persistence helpers, `run_agent`, `tick`, `start_ticker`. The model runner is injected so evals run without a model. |
| `tini/db.py` | Tables `background_agents`, `background_agent_runs`. |
| `tini/ops/dashboard.py` | Routes + start the ticker; runner bound to the live agent's client/tools (same child-loop runner the sub-agent tools use). |
| `tini/ops/static/js/agents.js` (new) | Panel on `#tools/subagents`: list, edit form, run now, run history. |
| `evals/deterministic/test_background_agents.py` (new) | FR coverage, offline. |

## Key decisions

- **Reuse, don't fork, the sub-agent runner.** A background run is one child loop with a
  restricted tool set — the same thing `spawn_subagent` does — so it goes through the existing
  runner (`tini/subagents/tools.py`), not a second loop implementation.
- **Level contract in text, verified by JEV.** The agent states `LEVEL:`/`TITLE:` (cheap, works
  without JEV); JEV may only *lower* it, so a confused JEV can't create alarms, only suppress
  false ones.
- **Chat delivery = a chat_log row.** The dock already renders the thread from chat_log and
  live-polls it, so an agent message appears without new UI plumbing; the alert stream adds the
  toast.
- **State in sqlite, ticker in-process.** Same pattern as workflow Delay nodes (spec of
  `tini/services/workflows.py`): survives restarts, no extra daemon.

## Risks

- Free-tier model quota (50/day): interval floor 15 min + seeded agents disabled.
- A run that hangs: timeout + "running" lock released on timeout/failure.
- Message spam: per-agent threshold + 24h dedupe.
