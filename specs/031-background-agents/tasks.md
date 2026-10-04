# Tasks: Background Agents

- [x] T1 Schema: `background_agents`, `background_agent_runs` in `tini/db.py`
- [x] T2 `tini/subagents/background.py`: schedule math, result parsing, JEV level confirm,
      notify decision + 24h dedupe, persistence, `run_agent`, `tick`, `start_ticker`
- [x] T3 Seed three disabled agents (Lead watcher, Inbox watcher, Niche news)
- [x] T4 Dashboard: API routes (`/api/agents`, save, delete, run, runs) + ticker + runner binding
- [x] T5 Delivery: chat_log assistant row (`source = agent:<id>`) + alert event
- [x] T6 UI: `js/agents.js` panel on `#tools/subagents`
- [x] T7 Evals: `evals/deterministic/test_background_agents.py`
- [x] T8 Live check on the running dashboard
- [x] T9 Urgent findings also pushed to Telegram (allowed users only)
