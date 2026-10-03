"""Overdue actions for the CRM overview: late Linear tasks and emails waiting on you.

  linear  open issues (not completed / canceled) whose dueDate is before today,
          read through the Linear MCP tool the agent already has registered
  email   Primary-inbox threads from a person (not a no-reply sender), 2-30 days
          old, whose LAST message is theirs — you have not answered yet

Each source reports {ok, error} separately: a missing Gmail connection must not
hide late Linear tasks. Results are cached for a few minutes because both are
network calls and the overview re-renders often.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

CACHE_SECONDS = 300
_cache: dict = {"at": 0.0, "value": None}
_NO_REPLY = re.compile(r"no-?reply|notifications?@|mailer-daemon|newsletter|updates@", re.IGNORECASE)


def overdue_linear(issues: list[dict], today: date | None = None) -> list[dict]:
    """Pure: Linear issue dicts -> overdue items, most overdue first."""
    today = today or date.today()
    out = []
    for issue in issues:
        due = issue.get("dueDate")
        if not due or issue.get("statusType") in ("completed", "canceled"):
            continue
        days = (today - date.fromisoformat(due[:10])).days
        if days > 0:
            out.append({"kind": "linear", "title": issue.get("title", ""), "who": issue.get("id", ""),
                        "detail": f"{issue.get('status', '')} · hạn {due[:10]}", "days": days,
                        "url": issue.get("url", "")})
    return sorted(out, key=lambda i: -i["days"])


def unanswered_threads(threads: list[dict], me: str, now: datetime | None = None) -> list[dict]:
    """Pure: [{id, messages:[{from, subject, date}]}] -> threads whose last message
    is from someone else (a person) and is 2+ days old."""
    now = now or datetime.now(UTC)
    out = []
    for thread in threads:
        msgs = thread.get("messages") or []
        if not msgs:
            continue
        last = msgs[-1]
        sender = parseaddr(last.get("from", ""))[1].lower()
        if not sender or sender == me.lower() or _NO_REPLY.search(sender):
            continue
        try:
            sent = parsedate_to_datetime(last.get("date", ""))
        except (TypeError, ValueError):
            continue
        days = (now - sent).days
        if days >= 2:
            name = parseaddr(last.get("from", ""))[0] or sender
            out.append({"kind": "email", "title": msgs[0].get("subject") or "(no subject)", "who": name,
                        "detail": f"chưa trả lời · {sender}", "days": days,
                        "url": f"https://mail.google.com/mail/u/0/#inbox/{thread['id']}"})
    return sorted(out, key=lambda i: -i["days"])


def _linear(call_tool: Callable[[str, dict], str] | None) -> tuple[list[dict], dict]:
    if call_tool is None:
        return [], {"ok": False, "error": "Linear chưa kết nối (MCP)"}
    try:
        raw = call_tool("linear_list_issues", {"limit": 100, "includeArchived": False})
        return overdue_linear(json.loads(raw).get("issues", [])), {"ok": True, "error": ""}
    except Exception as exc:  # noqa: BLE001 — report per source, never fail the page
        return [], {"ok": False, "error": f"Linear: {str(exc)[:160]}"}


def _gmail(home: Path) -> tuple[list[dict], dict]:
    from tini.ops import gmail

    if not gmail.get_status(home).get("connected"):
        return [], {"ok": False, "error": "Gmail chưa kết nối"}
    try:
        svc = gmail._service(home)
        me = svc.users().getProfile(userId="me").execute().get("emailAddress", "")
        listed = svc.users().threads().list(
            userId="me", maxResults=20,
            q="in:inbox category:primary older_than:2d newer_than:30d").execute()
        threads = []
        for t in listed.get("threads", []):
            full = svc.users().threads().get(userId="me", id=t["id"], format="metadata",
                                             metadataHeaders=["From", "Subject", "Date"]).execute()
            msgs = []
            for m in full.get("messages", []):
                h = {x["name"].lower(): x["value"] for x in (m.get("payload") or {}).get("headers", [])}
                msgs.append({"from": h.get("from", ""), "subject": h.get("subject", ""), "date": h.get("date", "")})
            threads.append({"id": t["id"], "messages": msgs})
        return unanswered_threads(threads, me)[:10], {"ok": True, "error": ""}
    except Exception as exc:  # noqa: BLE001
        return [], {"ok": False, "error": f"Gmail: {str(exc)[:160]}"}


def overdue(home: Path, call_tool: Callable[[str, dict], str] | None, refresh: bool = False) -> dict:
    if not refresh and _cache["value"] and time.time() - _cache["at"] < CACHE_SECONDS:
        return _cache["value"]
    linear_items, linear_status = _linear(call_tool)
    email_items, email_status = _gmail(home)
    value = {"items": sorted(linear_items + email_items, key=lambda i: -i["days"]),
             "sources": {"linear": linear_status, "email": email_status},
             "checked_at": datetime.now().strftime("%H:%M")}
    _cache.update(at=time.time(), value=value)
    return value
