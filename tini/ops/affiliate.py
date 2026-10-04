"""Affiliate programs, links and per-link results — one place for all three.

Programs come from the user's PartnerStack account (PARTNERSTACK_API_KEY), the
list.affitor.com directory (retired, kept behind a clear error), or are typed in by hand. A link ties a
program to the content it lives in (`content_ref`, e.g. a video or post title)
and optionally the lead it was sent to (`lead_id`), so one report answers
"which program, which piece of content, which lead paid". Maths comes from
tini/ops/marketing_metrics.py. Stats are set per (link, month), never summed
behind the user's back.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from tini.ops import marketing_metrics as mm

# The directory's public JSON API (list.affitor.com/api/v1) was retired in favour of a
# web marketplace; AFFITOR_API_URL points search at a replacement if one exists.
API = "https://list.affitor.com/api/v1/programs"
STATUSES = ("watching", "joined", "dropped")


class AffiliateError(ValueError):
    """The request cannot be honoured; the message says why."""


def search_directory(query: str, limit: int = 5, recurring: bool = False,
                     min_cookie: int | None = None, tags: str = "") -> dict[str, Any]:
    """Live lookup in the Affitor directory. Network errors become {'error': ...}."""
    params: dict[str, Any] = {"q": query, "limit": max(1, min(limit, 100)), "sort": "top"}
    if recurring:
        params["reward_type"] = "cps_recurring"
    if min_cookie:
        params["min_cookie_days"] = min_cookie
    if tags:
        params["tags"] = tags
    headers = {"User-Agent": "tini-agent"}
    if os.getenv("AFFITOR_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['AFFITOR_API_KEY']}"
    req = urllib.request.Request(f"{os.getenv('AFFITOR_API_URL') or API}?{urllib.parse.urlencode(params)}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
    except ValueError:  # 200 but HTML: the endpoint moved, there is no JSON to read
        return {"error": "Affitor directory no longer serves a JSON API (list.affitor.com now redirects to the "
                "affitor.com/marketplace web page). Look the program up with search_web, confirm the terms on its "
                "own affiliate page, then save them with action=track."}
    except Exception as exc:  # offline, rate-limited, bad key: say so, don't guess
        return {"error": f"Affitor directory unreachable ({exc}). Enter terms by hand with action=track."}
    keep = ("slug", "name", "url", "reward_type", "reward_value", "reward_duration", "cookie_days", "tags")
    out = {"programs": [{k: p.get(k) for k in keep} for p in data.get("data", [])]}
    if data.get("tier") == "free":
        out["note"] = "free tier: max 5 results; set AFFITOR_API_KEY for more"
    return out


PS_API = "https://api.partnerstack.com/api/v2/partnerships"
PS_STATUS = {"active": "joined", "application-pending": "watching", "program-waitlisted": "watching",
             "application-denied": "dropped", "removed": "dropped"}


def _partnerstack_pages(key: str, seen: dict, max_pages: int = 20):
    """Yield every partnership the key can see, following the starting_after cursor."""
    after = ""
    for _ in range(max_pages):
        query = {"limit": 250, **({"starting_after": after} if after else {})}
        req = urllib.request.Request(f"{PS_API}?{urllib.parse.urlencode(query)}",
                                     headers={"Authorization": f"Bearer {key}", "User-Agent": "tini-agent"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read())
        data = body.get("data") or {}
        items = data.get("items") or []
        seen.setdefault("shape", f"top-level keys {sorted(body)[:6]}, data keys "
                                 f"{sorted(data)[:6] if isinstance(data, dict) else type(data).__name__}")
        yield from items
        if not data.get("has_more") or not items:
            return
        after = items[-1].get("key", "")


def sync_partnerstack(conn: sqlite3.Connection) -> dict[str, Any]:
    """Mirror the user's PartnerStack partnerships into programs and links.

    Status follows PartnerStack (active -> joined, pending/waitlisted -> watching,
    denied/removed -> dropped). Terms and the partner link are refreshed; cookie days,
    notes, a link's content_ref and lead_id are never touched, because PartnerStack
    does not know them. Clicks and earnings are not imported: use action=record.
    """
    key = os.getenv("PARTNERSTACK_API_KEY", "")
    if not key:
        raise AffiliateError("PARTNERSTACK_API_KEY is not set (partner API key from your PartnerStack account)")
    programs = links = 0
    seen: dict = {}
    try:
        for item in _partnerstack_pages(key, seen):
            company = item.get("company") or {}
            name = company.get("name") or ""
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            if not slug:
                continue
            offer = (item.get("offers") or [{}])[0]
            rate = offer.get("base_rate")
            value = "" if rate is None else f"{rate} {offer.get('currency') or ''}".strip()
            row = track_program(conn, slug, name=name, reward_type=str(offer.get("type") or ""),
                                reward_value=value, status=PS_STATUS.get(item.get("status", ""), "watching"))
            programs += 1
            url = (item.get("link") or {}).get("url") or ""
            if url:
                conn.execute(
                    "INSERT INTO affiliate_links (program_id, label, url) VALUES (?,?,?) "
                    "ON CONFLICT(program_id, label) DO UPDATE SET url = excluded.url",
                    (row["id"], "partnerstack", url))
                links += 1
    except urllib.error.HTTPError as exc:
        raise AffiliateError("PartnerStack rejected the key (check PARTNERSTACK_API_KEY)" if exc.code in (401, 403)
                             else f"PartnerStack returned HTTP {exc.code}") from None
    except (OSError, ValueError) as exc:
        raise AffiliateError(f"PartnerStack unreachable or sent unreadable data ({exc})") from None
    conn.commit()
    out = {"programs_synced": programs, "links_synced": links,
           "next": "Clicks and earnings are not imported; add them with action=record."}
    if not programs:
        out["note"] = ("PartnerStack answered but returned no partnerships the tool could read "
                       f"({seen.get('shape', 'no response')}). Either the account has none yet, or the "
                       "response is shaped differently than documented; do not assume which.")
    return out


def track_program(conn: sqlite3.Connection, slug: str, name: str = "", url: str = "",
                  reward_type: str = "", reward_value: str = "", reward_duration: str = "",
                  cookie_days: int | None = None, tags: list[str] | None = None,
                  status: str = "", notes: str = "") -> dict[str, Any]:
    """Insert or update a program; blank arguments leave stored values alone."""
    slug = (slug or "").strip().lower()
    if not slug:
        raise AffiliateError("slug is required (e.g. 'heygen')")
    if status and status not in STATUSES:
        raise AffiliateError(f"status must be one of {', '.join(STATUSES)}")
    row = conn.execute("SELECT * FROM affiliate_programs WHERE slug = ?", (slug,)).fetchone()
    new = {"name": name, "url": url, "reward_type": reward_type, "reward_value": reward_value,
           "reward_duration": reward_duration, "status": status, "notes": notes}
    if row is None:
        conn.execute(
            "INSERT INTO affiliate_programs (slug, name, url, reward_type, reward_value, reward_duration,"
            " cookie_days, tags, status, notes) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (slug, name or slug, url, reward_type, reward_value, reward_duration, cookie_days,
             json.dumps(tags or []), status or "watching", notes))
    else:
        sets = {k: v for k, v in new.items() if v}
        if cookie_days is not None:
            sets["cookie_days"] = cookie_days
        if tags is not None:
            sets["tags"] = json.dumps(tags)
        if sets:
            conn.execute(f"UPDATE affiliate_programs SET {', '.join(k + ' = ?' for k in sets)},"
                         " synced_at = datetime('now') WHERE slug = ?", (*sets.values(), slug))
    conn.commit()
    return dict(conn.execute("SELECT * FROM affiliate_programs WHERE slug = ?", (slug,)).fetchone())


def _program_id(conn: sqlite3.Connection, slug: str) -> int:
    row = conn.execute("SELECT id FROM affiliate_programs WHERE slug = ?", ((slug or "").strip().lower(),)).fetchone()
    if row is None:
        raise AffiliateError(f"program '{slug}' is not tracked yet; call action=track first")
    return row["id"]


def add_link(conn: sqlite3.Connection, program: str, label: str, url: str = "",
             content_ref: str = "", lead_id: int | None = None) -> dict[str, Any]:
    """One link per (program, label). Re-adding the same label updates its url/content/lead."""
    label = (label or "").strip()
    if not label:
        raise AffiliateError("label is required (e.g. 'video-review-heygen')")
    pid = _program_id(conn, program)
    if lead_id is not None and conn.execute("SELECT 1 FROM social_leads WHERE id = ?", (lead_id,)).fetchone() is None:
        raise AffiliateError(f"lead #{lead_id} does not exist")
    conn.execute(
        "INSERT INTO affiliate_links (program_id, label, url, content_ref, lead_id) VALUES (?,?,?,?,?) "
        "ON CONFLICT(program_id, label) DO UPDATE SET url = excluded.url, content_ref = excluded.content_ref,"
        " lead_id = excluded.lead_id", (pid, label, url, content_ref, lead_id))
    conn.commit()
    return dict(conn.execute("SELECT * FROM affiliate_links WHERE program_id = ? AND label = ?", (pid, label)).fetchone())


def record_stats(conn: sqlite3.Connection, program: str, label: str, month: str,
                 clicks: int, conversions: int, earnings: float) -> dict[str, Any]:
    """Set the month's numbers for a link (replaces that month's row)."""
    if len(month) != 7 or month[4] != "-" or not (month[:4] + month[5:]).isdigit() or not 1 <= int(month[5:]) <= 12:
        raise AffiliateError(f"month must look like 2026-09, got {month!r}")
    if min(clicks, conversions, earnings) < 0:
        raise AffiliateError("clicks, conversions and earnings must be >= 0")
    if conversions > clicks:
        raise AffiliateError("conversions cannot exceed clicks")
    link = conn.execute("SELECT id FROM affiliate_links WHERE program_id = ? AND label = ?",
                        (_program_id(conn, program), label)).fetchone()
    if link is None:
        raise AffiliateError(f"link '{label}' not found under '{program}'; call action=link first")
    conn.execute(
        "INSERT INTO affiliate_stats (link_id, month, clicks, conversions, earnings) VALUES (?,?,?,?,?) "
        "ON CONFLICT(link_id, month) DO UPDATE SET clicks = excluded.clicks,"
        " conversions = excluded.conversions, earnings = excluded.earnings",
        (link["id"], month, clicks, conversions, earnings))
    conn.commit()
    return {"link": label, "program": program, "month": month, "clicks": clicks,
            "conversions": conversions, "earnings": earnings, **_ratios(clicks, conversions, earnings)}


def _ratios(clicks: float, conversions: float, earnings: float) -> dict[str, float | None]:
    cvr = mm.compute("cvr", {"conversions": conversions, "visitors": clicks})
    epc = mm.compute("epc", {"earnings": earnings, "clicks": clicks})
    return {"cvr": cvr.get("value"), "epc": epc.get("value")}


def _group(rows: list[sqlite3.Row], key: str) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = groups.setdefault(r[key], {key: r[key], "links": 0, "clicks": 0, "conversions": 0, "earnings": 0.0})
        g["links"] += 1
        g["clicks"] += r["clicks"]
        g["conversions"] += r["conversions"]
        g["earnings"] += r["earnings"]
    out = [{**g, **_ratios(g["clicks"], g["conversions"], g["earnings"])} for g in groups.values()]
    return sorted(out, key=lambda g: g["earnings"], reverse=True)


def report(conn: sqlite3.Connection, month: str = "") -> dict[str, Any]:
    """Per-link results (all time, or one month) plus roll-ups by program and by content.

    Links with no numbers yet still appear, with zeros, so a dead link is visible.
    A link tied to a lead is flagged so lead-sourced earnings can be told apart.
    """
    rows = conn.execute(
        "SELECT l.id, l.label, l.url, l.content_ref, l.lead_id, p.slug AS program, p.status,"
        " p.reward_value, p.reward_type, p.cookie_days,"
        " COALESCE(SUM(s.clicks),0) AS clicks, COALESCE(SUM(s.conversions),0) AS conversions,"
        " COALESCE(SUM(s.earnings),0) AS earnings"
        " FROM affiliate_links l JOIN affiliate_programs p ON p.id = l.program_id"
        " LEFT JOIN affiliate_stats s ON s.link_id = l.id AND (? = '' OR s.month = ?)"
        " GROUP BY l.id ORDER BY earnings DESC", (month, month)).fetchall()
    links = [{**dict(r), **_ratios(r["clicks"], r["conversions"], r["earnings"])} for r in rows]
    return {
        "month": month or "all",
        "links": links,
        "by_program": _group(rows, "program"),
        "by_content": _group([r for r in rows if r["content_ref"]], "content_ref"),
        "from_leads": {"links": sum(1 for r in rows if r["lead_id"]),
                       "earnings": sum(r["earnings"] for r in rows if r["lead_id"])},
        "programs_without_links": [dict(r) for r in conn.execute(
            "SELECT slug, status FROM affiliate_programs p WHERE status = 'joined' AND NOT EXISTS"
            " (SELECT 1 FROM affiliate_links l WHERE l.program_id = p.id)")],
    }
