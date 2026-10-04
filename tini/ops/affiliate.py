"""Affiliate programs, links and per-link results — one place for all three.

Programs come from PartnerStack (PARTNERSTACK_API_KEY: marketplace search, and sync of
the user's own partnerships) or are typed in by hand. A link ties a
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
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from tini.ops import marketing_metrics as mm

STATUSES = ("watching", "joined", "dropped")


class AffiliateError(ValueError):
    """The request cannot be honoured; the message says why."""


PS_BASE = "https://api.partnerstack.com/api/v2"
PS_STATUS = {"active": "joined", "application-pending": "watching", "program-waitlisted": "watching",
             "application-denied": "dropped", "removed": "dropped"}


def _partnerstack_pages(key: str, seen: dict, path: str = "partnerships", max_pages: int = 20):
    """Yield every item of a Partner API list, following the starting_after cursor."""
    after = ""
    for _ in range(max_pages):
        query = {"limit": 250, **({"starting_after": after} if after else {})}
        req = urllib.request.Request(f"{PS_BASE}/{path}?{urllib.parse.urlencode(query)}",
                                     headers={"Authorization": f"Bearer {key}", "User-Agent": "tini-agent"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read())
        data = body.get("data") or {}
        items = data.get("items") or []
        seen.setdefault("documented", isinstance(data.get("items"), list))
        seen.setdefault("shape", f"top-level keys {sorted(body)[:6]}, data keys "
                                 f"{sorted(data)[:6] if isinstance(data, dict) else type(data).__name__}")
        yield from items
        if not data.get("has_more") or not items:
            return
        after = items[-1].get("key", "")


def _ps_error(exc: Exception) -> AffiliateError:
    if isinstance(exc, urllib.error.HTTPError):
        return AffiliateError("PartnerStack rejected the key (check PARTNERSTACK_API_KEY)" if exc.code in (401, 403)
                              else f"PartnerStack returned HTTP {exc.code}")
    return AffiliateError(f"PartnerStack unreachable or sent unreadable data ({exc})")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _offer(offer: dict) -> str:
    rate = offer.get("base_rate")
    return "" if rate is None else f"{rate} {offer.get('currency') or ''}".strip()


def _offer_type(offer: dict) -> str:
    return str(offer.get("type_") or offer.get("type") or "")


# The marketplace has no cookie field and no text filter, so recurrence is read from the
# listing's own wording; callers are told it is a text match, not a verified term.
_RECURRING = ("recurring", "lifetime", "every payment", "every customer transaction", "monthly")


def search_marketplace(query: str, limit: int = 5, recurring: bool = False) -> dict[str, Any]:
    """Search PartnerStack's marketplace listings (name, description, categories) for `query`.

    Every word of the query must appear as a whole word. Returns at most `limit` programs with
    their distinct offers and a slug ready for action=track. Cookie days are NOT available here.
    """
    key = os.getenv("PARTNERSTACK_API_KEY", "")
    if not key:
        raise AffiliateError("PARTNERSTACK_API_KEY is not set; without it use search_web, confirm the terms on "
                             "the program's own page, then save them with action=track")
    words = [re.compile(rf"\b{re.escape(w)}\b") for w in re.findall(r"\w+", query.lower())]
    found: list[dict[str, Any]] = []
    scanned = 0
    try:
        for item in _partnerstack_pages(key, {}, "marketplace/programs", max_pages=8):
            scanned += 1
            offers = item.get("offers") or []
            text = " ".join([item.get("name") or "", item.get("description") or "", *(item.get("category") or []),
                             *(o.get("description") or "" for o in offers)]).lower()
            if not all(w.search(text) for w in words):
                continue
            if recurring and not any(t in text for t in _RECURRING):
                continue
            distinct = list(dict.fromkeys(f"{_offer(o)} ({_offer_type(o)})" for o in offers if _offer(o)))
            found.append({"slug": _slug(item.get("name") or ""), "name": item.get("name"),
                          "website": item.get("website"), "offers": distinct[:4],
                          "about": (item.get("description") or "")[:280]})
            if len(found) >= limit:
                break
    except (OSError, ValueError) as exc:
        raise _ps_error(exc) from None
    return {"programs": found, "scanned": scanned,
            "note": "PartnerStack marketplace only. Cookie days are not published here; recurring is a text match "
                    "on the listing, so confirm terms on the program page before joining."}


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
            slug = _slug(name)
            if not slug:
                continue
            offer = (item.get("offers") or [{}])[0]
            row = track_program(conn, slug, name=name, reward_type=_offer_type(offer),
                                reward_value=_offer(offer), status=PS_STATUS.get(item.get("status", ""), "watching"))
            programs += 1
            url = (item.get("link") or {}).get("url") or ""
            if url:
                conn.execute(
                    "INSERT INTO affiliate_links (program_id, label, url) VALUES (?,?,?) "
                    "ON CONFLICT(program_id, label) DO UPDATE SET url = excluded.url",
                    (row["id"], "partnerstack", url))
                links += 1
    except (OSError, ValueError) as exc:
        raise _ps_error(exc) from None
    conn.commit()
    out = {"programs_synced": programs, "links_synced": links,
           "next": "Clicks and earnings are not imported; add them with action=record."}
    if not programs and seen.get("documented"):
        out["note"] = ("PartnerStack accepted the key and returned an empty partnership list: this account has no "
                       "programs joined or pending yet. Nothing is wrong with the key or the tool. Join a program "
                       "on PartnerStack (action=search finds some), then sync again.")
    elif not programs:
        out["note"] = ("PartnerStack answered in an unexpected shape "
                       f"({seen.get('shape', 'no response')}); nothing was imported.")
    return out


# declined rewards will never be paid; every other status counts as earned (hold/pending included,
# so the figure can still move until PartnerStack approves it).
_COUNTED = ("hold", "pending", "approved", "paid")
EARNINGS_CURRENCY = "USD"


def sync_earnings(conn: sqlite3.Connection) -> dict[str, Any]:
    """Recompute each program's monthly earnings from PartnerStack rewards and store them.

    Re-run safe: every month is rebuilt from the full reward list and SET, so a reward that
    changes status is picked up next time. Only earnings are written; a month's clicks and
    conversions (which PartnerStack's partner API does not report) are kept as entered.
    Months are UTC. Rewards in other currencies are skipped and counted, never converted.
    """
    key = os.getenv("PARTNERSTACK_API_KEY", "")
    if not key:
        raise AffiliateError("PARTNERSTACK_API_KEY is not set (partner API key from your PartnerStack account)")
    totals: dict[tuple[str, str], float] = {}
    names: dict[str, str] = {}
    skipped_currency = skipped_status = 0
    try:
        for r in _partnerstack_pages(key, {}, "rewards"):
            if r.get("reward_status") not in _COUNTED:
                skipped_status += 1
                continue
            if (r.get("currency") or "").upper() != EARNINGS_CURRENCY:
                skipped_currency += 1
                continue
            name = (r.get("company") or {}).get("name") or ""
            slug = _slug(name)
            if not slug or not isinstance(r.get("amount"), int) or not r.get("created_at"):
                continue
            month = datetime.fromtimestamp(r["created_at"] / 1000, timezone.utc).strftime("%Y-%m")
            names[slug] = name
            totals[(slug, month)] = totals.get((slug, month), 0) + r["amount"] / 100
    except (OSError, ValueError) as exc:
        raise _ps_error(exc) from None
    for (slug, month), amount in sorted(totals.items()):
        program = track_program(conn, slug, name=names[slug])  # no-op when already tracked
        conn.execute(
            "INSERT INTO affiliate_links (program_id, label) VALUES (?, 'partnerstack') "
            "ON CONFLICT(program_id, label) DO NOTHING", (program["id"],))
        link_id = conn.execute("SELECT id FROM affiliate_links WHERE program_id = ? AND label = 'partnerstack'",
                               (program["id"],)).fetchone()["id"]
        conn.execute(
            "INSERT INTO affiliate_stats (link_id, month, clicks, conversions, earnings) VALUES (?,?,0,0,?) "
            "ON CONFLICT(link_id, month) DO UPDATE SET earnings = excluded.earnings", (link_id, month, amount))
    conn.commit()
    return {"months_updated": len(totals), "currency": EARNINGS_CURRENCY,
            "skipped_declined_or_unknown_status": skipped_status, "skipped_other_currency": skipped_currency,
            "note": "Earnings only; clicks and conversions are not in PartnerStack's partner API. "
                    "Pending rewards are included and can still change."}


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
        "months": [r[0] for r in conn.execute("SELECT DISTINCT month FROM affiliate_stats ORDER BY month DESC")],
        "links": links,
        "by_program": _group(rows, "program"),
        "by_content": _group([r for r in rows if r["content_ref"]], "content_ref"),
        "from_leads": {"links": sum(1 for r in rows if r["lead_id"]),
                       "earnings": sum(r["earnings"] for r in rows if r["lead_id"])},
        "programs_without_links": [dict(r) for r in conn.execute(
            "SELECT slug, status FROM affiliate_programs p WHERE status = 'joined' AND NOT EXISTS"
            " (SELECT 1 FROM affiliate_links l WHERE l.program_id = p.id)")],
    }
