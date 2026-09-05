---
author: Antigravity & Nexu
---

# Feedback Loop System

> **Core Insight:** An AI agent that does not learn from its mistakes will repeat them. The **Feedback Loop System** in Tini Agent closes the feedback loop at three distinct levels: **Explicit User Feedback** (UI/API), **Online Reflection & Graph Revision** (In-session quality control), and **Offline Continuous Learning** (Eval dataset curation & memory consolidation).

```
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │                         FEEDBACK LOOP ARCHITECTURE                          │
 └─────────────────────────────────────────────────────────────────────────────┘

 1. EXPLICIT LOOP (User & UI)
    User ──[Thumbs Up/Down + Comment]──► POST /api/feedback ──► state.db (feedbacks)

 2. ONLINE LOOP (In-Session Reflection)
    User Prompt ──► [Generate Node] ──► Draft Reply
                            │
                     [Evaluate Node] ◄── Quality Criteria
                            │
               ┌────────────┴────────────┐
               ▼ (pass)                  ▼ (revise, score < threshold)
            Reply User             [Revise Node] ──► (retry max_visits=3)

 3. OFFLINE LOOP (Continuous Learning & Dataset Curation)
    state.db (feedbacks) ──► process_explicit_feedback() ──► facts table (Memory)
                         └──► export_feedback_to_eval_dataset() ──► evals/dataset.jsonl
```

---

## 1. Explicit User Feedback (Storage & API)

### Database Schema (`state.db`)
Stored in SQLite via `tini/db.py`:

```sql
CREATE TABLE IF NOT EXISTS feedbacks (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL DEFAULT 'default',
    turn_id INTEGER,               -- reference to chat_log.id
    rating INTEGER NOT NULL,       -- +1 (thumbs up) or -1 (thumbs down)
    category TEXT DEFAULT '',      -- 'incorrect_tool', 'hallucination', 'bad_tone', 'formatting', 'wrong_answer'
    comment TEXT DEFAULT '',       -- user correction or notes
    created_at TEXT DEFAULT (datetime('now'))
);
```

### API Endpoints (`tini/ops/dashboard.py`)

- `POST /api/feedback`: Submit user feedback.
  ```json
  {
    "session_id": "session_123",
    "turn_id": 42,
    "rating": -1,
    "category": "wrong_answer",
    "comment": "2+2 equals 4, not 5"
  }
  ```
- `GET /api/feedback`: Fetch list of submitted feedbacks (optional `?session_id=...` query filter).
- `GET /api/feedback/stats`: Returns analytics summary (Total Count, Positive/Negative, Satisfaction Rate %, Category breakdown).

### Dashboard UI Integration
- **Chat Cards**: Every turn card in the chat dock features Thumbs Up 👍 and Thumbs Down 👎 buttons ([tini/ops/static/js/render.js](file:///home/kane/ProJECTS/tini-agent/tini/ops/static/js/render.js)).
- **User feedback tab**: Accessible from Dashboard → **Ops** → **User feedback** (`#ops/feedback`). The legacy `#feedback` link redirects to this tab ([tini/ops/static/js/feedback.js](file:///home/kane/ProJECTS/tini-agent/tini/ops/static/js/feedback.js)).

---

## 2. Online Reflection & Graph Workflow

The Reflection workflow ([tini/graph/workflows/reflect.py](file:///home/kane/ProJECTS/tini-agent/tini/graph/workflows/reflect.py)) provides in-session self-correction before returning answers to users.

### Workflow Topology

```
START ──► generate ──► evaluate ──► router ──(pass)──► END
                             ▲          │
                             └─ revise ◄┘ (revise, max_visits=3)
```

1. **`generate` node**: Produces the initial response draft.
2. **`evaluate` node**: Assesses accuracy, tone, and formatting. Returns `status` (`pass` or `revise`) and `critique`.
3. **`revise` node**: Applies `critique` to generate an improved reply, looping back to `evaluate` (capped by `max_visits=3`).

### Invocation via Slash Command
You can run the reflection graph on any prompt directly from the chat:
```text
/reflect Explain quantum computing simply
```

---

## 3. Offline Continuous Learning & Dataset Curation

Module `tini/ops/feedback_loop.py` processes collected user corrections offline.

### Automatic Memory Consolidation
Negative feedback containing user corrections is parsed by `process_explicit_feedback()` and stored into the `facts` table (semantic memory) with `source = 'feedback_loop'`:
```python
from tini.db import connect
from tini.ops.feedback_loop import consolidate_feedback_to_memory

conn = connect(home)
added = consolidate_feedback_to_memory(conn)
print(f"Consolidated {added} feedback rules into facts table.")
```

### Exporting Regression Test Dataset
Generates an evaluation dataset (`evals/dataset.jsonl`) for regression testing:
```python
from tini.ops.feedback_loop import export_feedback_to_eval_dataset

items = export_feedback_to_eval_dataset(conn, output_path="evals/dataset.jsonl")
```

### CLI Tool Usage
```bash
# Consolidate feedback into facts memory and export dataset
python -m tini.ops.feedback_loop --consolidate --export evals/dataset.jsonl
```

---

## 4. Verification & Testing

The Feedback Loop System is covered by deterministic test suites:

```bash
# Run Feedback deterministic tests
python -m pytest evals/deterministic/test_feedback.py

# Run full deterministic suite
python -m pytest evals/deterministic
```
