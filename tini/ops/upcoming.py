"""What's coming up in the next N days — the CRM overview's "Next 14 days" list.

Gathered from what Tini actually holds, nothing invented:
  calendar   events in tini's local calendar (calendar_events)
  google     Google Calendar events, when it is connected
  workflow   CRM workflow runs whose Delay ends in the window (they will act then)
  draft      messages a workflow drafted that are waiting for you to send (due now)
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path


def upcoming(conn: sqlite3.Connection, home: Path | None, days: int = 14,
             now: datetime | None = None) -> list[dict]:
    """Items sorted by when they happen: {when (ISO, local), title, kind, detail}."""
    now = (now or datetime.now().astimezone()).astimezone()
    end = now + timedelta(days=days)
    items: list[dict] = []

    for r in conn.execute("SELECT title, start, attendees FROM calendar_events "
                          "WHERE start >= ? AND start < ? ORDER BY start",
                          (now.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%dT%H:%M"))):
        items.append({"when": r["start"], "title": r["title"], "kind": "calendar",
                      "detail": r["attendees"] or ""})

    items += _google(home, now, end)

    for r in conn.execute(
            """SELECT r.wake_at, w.name AS workflow, l.author_name AS lead
               FROM crm_workflow_runs r JOIN social_leads l ON l.id = r.lead_id
               LEFT JOIN crm_workflows w ON w.id = r.workflow_id
               WHERE r.status = 'waiting' AND r.wake_at < ?""",
            (end.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S"),)):
        wake = datetime.strptime(r["wake_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        items.append({"when": wake.astimezone().isoformat(timespec="minutes"),
                      "title": f"{r['workflow'] or 'Workflow'} continues for {r['lead']}",
                      "kind": "workflow", "detail": "next step after the delay"})

    for r in conn.execute(
            """SELECT d.channel, l.author_name AS lead FROM crm_message_drafts d
               JOIN social_leads l ON l.id = d.lead_id WHERE d.status = 'pending'
               ORDER BY d.id"""):
        items.append({"when": now.isoformat(timespec="minutes"),
                      "title": f"Send {r['channel']} message to {r['lead']}",
                      "kind": "draft", "detail": "drafted by a workflow, waiting for you"})

    return sorted(items, key=lambda i: i["when"])


def _google(home: Path | None, now: datetime, end: datetime) -> list[dict]:
    """Google Calendar rows ("title | start | attendees"), if it is connected."""
    if home is None:
        return []
    from tini.tools.google_calendar import is_connected, list_google_events

    if not is_connected(home):
        return []
    text = list_google_events(home, now.date().isoformat(), end.date().isoformat(), 50)
    if text.startswith(("No Google", "Google Calendar unavailable")) or "|" not in text:
        return []
    out = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 2:
            out.append({"when": parts[1], "title": parts[0], "kind": "google",
                        "detail": parts[2] if len(parts) > 2 else ""})
    return out
