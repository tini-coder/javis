"""Proactive watchers: Tini looks at its own numbers and speaks first.

Background agents (tini/subagents/background.py) run a model on a schedule. Watchers
are the cheap half of being proactive: plain SQL over state.db, no model, no network.
Each watcher reads one kind of data and returns findings; each finding names what
changed AND the next step worth taking, then goes out through the same delivery as a
background agent (chat row + dashboard alert, and a phone push at TINI_PUSH_LEVEL).

    tick every 15 min ──► leads      hot lead still NEW after a day
    (first: 1 min in)     affiliate  a program earned much less last month
                          retention  a paying contact is past their usual renewal
                      ──► not delivered within its reminder window? ──► deliver

Watchers only read and suggest; they never message a lead or change a status.
Turn one off with TINI_WATCHERS (comma list, e.g. "leads,retention"; "off" for none).
`python -m tini.ops.watchers` prints today's findings without delivering anything.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

HOT_LEAD_SCORE = 75          # intent_score at or above this counts as hot, as does intent_level HIGH
LEAD_STALE_HOURS = 24        # a hot lead untouched this long is going cold
LEAD_MAX_AGE_DAYS = 14       # older than this it is history, not an opportunity
AFFILIATE_DROP = 0.30        # last month earned at least 30% less than the month before
AFFILIATE_MIN_EARNINGS = 20  # ...and the month before was worth noticing
TICK_SECONDS = 900
FIRST_CHECK_SECONDS = 60

Finding = dict  # {key, level, title, body, suggest, remind_hours}
Deliver = Callable[[dict, dict], None]   # the background-agent signature: (agent, run)


def _utc(now: datetime) -> str:
    """SQLite's datetime('now') format (UTC), which is what scanned_at holds. A naive
    `now` is local time, as datetime.now() gives it."""
    return now.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def check_leads(conn: sqlite3.Connection, now: datetime) -> list[Finding]:
    """Hot leads nobody has contacted yet, between one day and two weeks old."""
    rows = conn.execute(
        """SELECT id, author_name, content_snippet, intent_score, channel_id, scanned_at
           FROM social_leads
           WHERE status = 'NEW' AND is_demo = 0
             AND (intent_level = 'HIGH' OR intent_score >= ?)
             AND scanned_at <= ? AND scanned_at >= ?
           ORDER BY intent_score DESC, scanned_at""",
        (HOT_LEAD_SCORE, _utc(now - timedelta(hours=LEAD_STALE_HOURS)),
         _utc(now - timedelta(days=LEAD_MAX_AGE_DAYS)))).fetchall()
    if not rows:
        return []
    lines = [f"- {r['author_name']} ({r['channel_id']}, điểm {r['intent_score']}): {r['content_snippet'][:120]}"
             for r in rows[:5]]
    if len(rows) > 5:
        lines.append(f"- ... và {len(rows) - 5} lead khác")
    oldest = min(r["scanned_at"] for r in rows)
    level = "urgent" if oldest <= _utc(now - timedelta(hours=3 * LEAD_STALE_HOURS)) else "warning"
    return [{
        "key": "leads:" + ",".join(str(r["id"]) for r in rows),
        "level": level,
        "title": f"{len(rows)} lead nóng chưa được liên hệ",
        "body": "\n".join(lines),
        "suggest": "Liên hệ những người điểm cao nhất trước, rồi đổi trạng thái sang CONTACTED.",
        "remind_hours": 24,
    }]


def _month_before(month: str) -> str:
    y, m = (int(x) for x in month.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def check_affiliate(conn: sqlite3.Connection, today: date) -> list[Finding]:
    """Programs whose last full month earned AFFILIATE_DROP less than the month before.
    Comparing the running month would flag every month's first weeks, so it is skipped."""
    last = _month_before(today.strftime("%Y-%m"))
    prev = _month_before(last)
    rows = conn.execute(
        """SELECT p.slug, p.name,
                  SUM(CASE WHEN s.month = ? THEN s.earnings ELSE 0 END) AS last_e,
                  SUM(CASE WHEN s.month = ? THEN s.earnings ELSE 0 END) AS prev_e,
                  SUM(CASE WHEN s.month = ? THEN s.clicks ELSE 0 END) AS last_c,
                  SUM(CASE WHEN s.month = ? THEN s.clicks ELSE 0 END) AS prev_c
           FROM affiliate_programs p JOIN affiliate_links l ON l.program_id = p.id
           JOIN affiliate_stats s ON s.link_id = l.id
           WHERE p.status != 'dropped' AND s.month IN (?, ?)
           GROUP BY p.id ORDER BY p.slug""", (last, prev, last, prev, last, prev)).fetchall()
    out = []
    for r in rows:
        if r["prev_e"] < AFFILIATE_MIN_EARNINGS or r["last_e"] > r["prev_e"] * (1 - AFFILIATE_DROP):
            continue
        drop = round((1 - r["last_e"] / r["prev_e"]) * 100)
        clicks = (f"Clicks {r['prev_c']} -> {r['last_c']}." if r["prev_c"] or r["last_c"]
                  else "Chưa có số clicks, nên chưa biết do ít traffic hay do chuyển đổi kém.")
        cause = ("Clicks cũng giảm: nội dung chứa link đang ít người xem."
                 if r["prev_c"] and r["last_c"] < r["prev_c"] * (1 - AFFILIATE_DROP)
                 else "Kiểm tra link còn sống, cookie và mức hoa hồng của chương trình.")
        out.append({
            "key": f"affiliate:{r['slug']}:{last}",
            "level": "warning",
            "title": f"Affiliate {r['name']} giảm {drop}% trong tháng {last}",
            "body": f"Thu nhập {r['prev_e']:g} ({prev}) -> {r['last_e']:g} ({last}). {clicks}",
            "suggest": cause + " Nói \"report affiliate tháng " + last + "\" để xem từng link.",
            "remind_hours": 24 * 31,
        })
    return out


def check_retention(conn: sqlite3.Connection, today: date) -> list[Finding]:
    """Paying contacts past their usual renewal, the most valuable first."""
    from tini.services import retention

    late = [p for p in retention.portfolio(conn, today) if p["past_due"]]
    if not late:
        return []
    lines = [f"- {p['name']}: trễ {p['days_late']} ngày, đã trả {retention.format_vnd(p['lifetime'])}"
             for p in late[:5]]
    drifting = any(p["status"] == "drifting" for p in late)
    return [{
        "key": "retention:" + ",".join(str(p["id"]) for p in late),
        "level": "warning",
        "title": f"{len(late)} khách quá hạn gia hạn" + (", có người đang trôi đi" if drifting else ""),
        "body": "\n".join(lines),
        "suggest": "Nhắn hỏi thăm người có giá trị cao nhất trước khi họ quên hẳn; "
                   "một ưu đãi gia hạn nhỏ thường rẻ hơn tìm khách mới.",
        "remind_hours": 24 * 3,
    }]


WATCHERS: dict[str, tuple[str, Callable[[sqlite3.Connection, datetime], list[Finding]]]] = {
    "leads": ("Lead nóng", check_leads),
    "affiliate": ("Affiliate", lambda conn, now: check_affiliate(conn, now.date())),
    "retention": ("Giữ chân khách", lambda conn, now: check_retention(conn, now.date())),
}


def enabled_watchers(env: str | None = None) -> list[str]:
    raw = (os.getenv("TINI_WATCHERS", "") if env is None else env).strip().lower()
    if raw in ("off", "0", "none", "false"):
        return []
    if not raw:
        return list(WATCHERS)
    return [w.strip() for w in raw.split(",") if w.strip() in WATCHERS]


def findings(conn: sqlite3.Connection, now: datetime, names: list[str] | None = None) -> list[tuple[str, Finding]]:
    """Every current finding as (watcher, finding). A watcher that fails is skipped:
    one broken table must not silence the others."""
    out = []
    for name in enabled_watchers() if names is None else names:
        try:
            out += [(name, f) for f in WATCHERS[name][1](conn, now)]
        except (sqlite3.Error, ValueError, KeyError) as exc:
            print(f"watcher {name} failed: {exc}")
    return out


def run(conn: sqlite3.Connection, deliver: Deliver, now: datetime | None = None,
        names: list[str] | None = None) -> list[Finding]:
    """Deliver each finding not already delivered within its reminder window. Returns those delivered."""
    now = now or datetime.now()
    sent = []
    for name, f in findings(conn, now, names):
        seen = conn.execute("SELECT notified_at FROM proactive_findings WHERE key = ?", (f["key"],)).fetchone()
        if seen and datetime.fromisoformat(seen["notified_at"]) > now - timedelta(hours=f["remind_hours"]):
            continue
        deliver({"id": f"watch-{name}", "name": WATCHERS[name][0]},
                {"level": f["level"], "title": f["title"], "result": f"{f['body']}\n\nGợi ý: {f['suggest']}"})
        conn.execute(
            "INSERT INTO proactive_findings (key, watcher, level, title, notified_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET level = excluded.level, title = excluded.title, "
            "notified_at = excluded.notified_at",
            (f["key"], name, f["level"], f["title"], now.isoformat(timespec="seconds")))
        conn.commit()
        sent.append(f)
    return sent


def start_ticker(home, deliver: Deliver, interval_s: float = TICK_SECONDS) -> None:
    """Run the watchers every `interval_s` on a daemon thread with its own connection."""
    import time

    from tini.db import connect

    if not enabled_watchers():
        return

    def loop() -> None:
        time.sleep(FIRST_CHECK_SECONDS)   # first check soon after start, not a full interval later
        while True:
            try:
                c = connect(home)
                try:
                    run(c, deliver)
                finally:
                    c.close()
            except Exception as exc:  # noqa: BLE001 — the timer must keep ticking
                print(f"watcher tick failed: {exc}")
            time.sleep(interval_s)

    threading.Thread(target=loop, daemon=True, name="proactive-watchers").start()


def main() -> None:
    """Dry run: print what the watchers would say right now. Delivers nothing."""
    from tini.config import load_settings
    from tini.db import connect

    conn = connect(load_settings().home)
    found = findings(conn, datetime.now())
    if not found:
        print("Nothing needs you right now.")
    for name, f in found:
        print(f"[{f['level'].upper()}] {WATCHERS[name][0]}: {f['title']}\n{f['body']}\nGợi ý: {f['suggest']}\n")


if __name__ == "__main__":
    main()
