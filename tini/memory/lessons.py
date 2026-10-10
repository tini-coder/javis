"""Lessons — the learning loop: what actually happened, turned into lessons a human approves.

Consolidation distills what was SAID. This reads what HAPPENED since the last run:

    feedbacks          thumbs up/down with a comment on an answer   ─┐
    lead_status_log    a lead moved to CONTACTED/RESPONDED/WON/...  ─┼─► cheap model
                                                                     │   proposes <= 3 lessons
    lesson_proposals (pending) ◄─────────────────────────────────────┘
          │ approve on the dashboard (#tools/graph)
          ▼
    marketing brain: references/history.md, "Lessons" (tini/memory/brain.py)

Two rules keep it honest:
  - a lesson says whether it is a PREFERENCE (what the user likes) or a HYPOTHESIS
    (what the numbers suggest), and cites its evidence; a handful of leads is weak
    evidence and the prompt says so.
  - nothing reaches the brain without approval: the brain is loaded into marketing
    turns, so a wrong lesson would quietly steer every post after it.

Runs right after consolidation (Memory.maybe_consolidate). No new rows means no model
call. A failed call keeps the cursor where it was, so the same data is retried later.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

MIN_EVENTS = 5            # new feedback + lead changes needed before asking the model
MAX_LESSONS = 3
OUTCOMES = ("RESPONDED", "WON", "CANCELLED")

PROMPT = """\
You help a marketing assistant learn from results. Below is what happened since the last
review: feedback the user gave on the assistant's answers, and leads whose status changed.

Propose at most {max_lessons} lessons worth keeping. Each lesson is one of:
- "preference": what the user wants from the assistant (tone, format, what to avoid),
  drawn from their feedback.
- "hypothesis": what the lead outcomes suggest works (a channel, an intent level, a kind of
  post). A few leads are weak evidence: say how many the lesson rests on.
Cite the evidence (counts, ids) and say what the lesson applies to. Skip anything that is a
one-off or that the data does not support. Return {{"lessons": []}} when nothing qualifies.
Write in the language the user's feedback is in; Vietnamese if there is none.

Reply with ONLY this JSON:
{{"lessons": [{{"kind": "preference", "lesson": "<one sentence>", "evidence": "<counts, ids>",
              "applies_to": "<channel, product, kind of reply>"}}]}}

{data}"""


@dataclass(frozen=True)
class LessonOutcome:
    status: str          # not_due | completed | failed
    proposed: int = 0
    error: str = ""


def _cursor(conn: sqlite3.Connection) -> tuple[int, int]:
    row = conn.execute("SELECT feedback_upto, lead_event_upto FROM lesson_runs ORDER BY id DESC LIMIT 1").fetchone()
    return (row[0], row[1]) if row else (0, 0)


def collect(conn: sqlite3.Connection) -> dict:
    """Everything new since the last run, plus the cursor that marks it read."""
    fb_from, ev_from = _cursor(conn)
    feedback = [dict(r) for r in conn.execute(
        "SELECT f.id, f.rating, f.category, f.comment, c.content AS answer FROM feedbacks f "
        "LEFT JOIN chat_log c ON c.id = f.turn_id WHERE f.id > ? ORDER BY f.id", (fb_from,))]
    events = [dict(r) for r in conn.execute(
        "SELECT e.id, e.lead_id, e.status, l.channel_id, l.intent_level, l.intent_score, l.content_snippet "
        "FROM lead_status_log e JOIN social_leads l ON l.id = e.lead_id "
        "WHERE e.id > ? AND l.is_demo = 0 ORDER BY e.id", (ev_from,))]
    upto = (max([f["id"] for f in feedback], default=fb_from),
            conn.execute("SELECT COALESCE(MAX(id), ?) FROM lead_status_log", (ev_from,)).fetchone()[0])
    return {"feedback": feedback, "events": events, "upto": upto}


def render(data: dict) -> str:
    """The model's input: feedback verbatim (trimmed), lead outcomes counted per channel and
    intent level, then a few examples. Counts first, so the model reasons from totals."""
    lines = [f"(today is {date.today().isoformat()})", "", f"Feedback ({len(data['feedback'])}):"]
    for f in data["feedback"]:
        answer = (f["answer"] or "").replace("\n", " ")[:160]
        lines.append(f"- #{f['id']} {'up' if f['rating'] > 0 else 'down'}"
                     + (f" [{f['category']}]" if f["category"] else "")
                     + (f" comment: {f['comment']}" if f["comment"] else "")
                     + (f" | on answer: {answer}" if answer else ""))
    counts: dict[tuple, int] = {}
    for e in data["events"]:
        key = (e["channel_id"], e["intent_level"], e["status"])
        counts[key] = counts.get(key, 0) + 1
    lines += ["", f"Lead status changes ({len(data['events'])}), counted by channel, intent level, new status:"]
    lines += [f"- {ch} / {lvl} -> {st}: {n}" for (ch, lvl, st), n in sorted(counts.items())]
    examples = [e for e in data["events"] if e["status"] in OUTCOMES][:10]
    if examples:
        lines += ["", "Examples:"]
        lines += [f"- lead #{e['lead_id']} {e['channel_id']} score {e['intent_score']} -> {e['status']}: "
                  + (e["content_snippet"] or "").replace("\n", " ")[:140] for e in examples]
    return "\n".join(lines)


def _save_run(conn: sqlite3.Connection, upto: tuple[int, int], proposed: int) -> None:
    conn.execute("INSERT INTO lesson_runs (feedback_upto, lead_event_upto, proposed) VALUES (?, ?, ?)",
                 (upto[0], upto[1], proposed))
    conn.commit()


def propose_if_due(conn: sqlite3.Connection, client, small_model: str,
                   min_events: int = MIN_EVENTS) -> LessonOutcome:
    data = collect(conn)
    useful = [f for f in data["feedback"] if f["rating"] < 0 or f["comment"]]
    if len(useful) + len(data["events"]) < min_events:
        return LessonOutcome("not_due")
    try:
        response = client.messages.create(
            model=small_model, max_tokens=4096,   # room for a reasoning model's thinking block
            messages=[{"role": "user", "content": PROMPT.format(max_lessons=MAX_LESSONS, data=render(data))}])
        text = "".join(b.text for b in response.content if b.type == "text")
        lessons = json.loads(text[text.index("{"): text.rindex("}") + 1]).get("lessons", [])
        if not isinstance(lessons, list):
            raise TypeError("lessons must be a list")
    except Exception:  # noqa: BLE001 — the cursor stays put, the same data is retried next time
        return LessonOutcome("failed", error="The lesson model request failed or returned invalid JSON.")
    proposed = 0
    for item in lessons[:MAX_LESSONS]:
        if not isinstance(item, dict) or not str(item.get("lesson", "")).strip():
            continue
        kind = "preference" if item.get("kind") == "preference" else "hypothesis"
        conn.execute("INSERT INTO lesson_proposals (kind, lesson, evidence, applies_to) VALUES (?, ?, ?, ?)",
                     (kind, str(item["lesson"]).strip(), str(item.get("evidence", "")).strip(),
                      str(item.get("applies_to", "")).strip()))
        proposed += 1
    _save_run(conn, data["upto"], proposed)
    return LessonOutcome("completed", proposed)


# ---- the human half

def list_proposals(conn: sqlite3.Connection, status: str = "pending") -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM lesson_proposals WHERE status = ? ORDER BY id DESC", (status,))]


def history_line(p: dict, today: str | None = None) -> str:
    """The line an approved lesson becomes in history.md (the template's Lessons format)."""
    parts = [f"- ({today or date.today().isoformat()}) {p['kind'].capitalize()}: {p['lesson'].rstrip('.')}."]
    if p["evidence"]:
        parts.append(f"Evidence: {p['evidence'].rstrip('.')}.")
    if p["applies_to"]:
        parts.append(f"Applies to: {p['applies_to'].rstrip('.')}.")
    return " ".join(parts)


def _pending(conn: sqlite3.Connection, proposal_id: int) -> dict:
    row = conn.execute("SELECT * FROM lesson_proposals WHERE id = ? AND status = 'pending'",
                       (proposal_id,)).fetchone()
    if row is None:
        raise ValueError(f"no pending lesson {proposal_id}")
    return dict(row)


def approve(conn: sqlite3.Connection, home: Path, proposal_id: int) -> Path:
    """Append the lesson to the brain's history.md (creating the brain if needed)."""
    from tini.memory.brain import brain_dir, init_brain

    p = _pending(conn, proposal_id)
    init_brain(home)   # creates only what is missing
    history = brain_dir(home) / "references" / "history.md"
    text = history.read_text(encoding="utf-8").rstrip("\n")
    history.write_text(text + "\n" + history_line(p) + "\n", encoding="utf-8")
    conn.execute("UPDATE lesson_proposals SET status = 'approved' WHERE id = ?", (proposal_id,))
    conn.commit()
    return history


def reject(conn: sqlite3.Connection, proposal_id: int) -> None:
    _pending(conn, proposal_id)
    conn.execute("UPDATE lesson_proposals SET status = 'rejected' WHERE id = ?", (proposal_id,))
    conn.commit()
