"""Contact retention: who is due to renew, and what they are worth. Pure arithmetic, no model.

A contact pays monthly. From their payment dates we derive how long they usually take between
payments (the median gap), how long it has been since the last one, and the ratio of the two:
below 1 they are on time, at 1 they are due, past 1.25 they are drifting. Every function takes
`today`, so a date never depends on the clock and every case is testable.
"""

from __future__ import annotations

import random
import sqlite3
import statistics
from datetime import date, timedelta

from tini.services.contacts import list_contacts

DEFAULT_GAP = 30          # days, when there are not two payments to measure from
DUE_AT = 1.0              # ratio at which a renewal is due
DRIFTING_AT = 1.25        # ratio at which a late renewal counts as drifting
THRESHOLDS = {"due": DUE_AT, "drifting": DRIFTING_AT}


def _day(value: str) -> date:
    return date.fromisoformat(value[:10])


def summarize(payments: list[tuple[str, int]], today: date) -> dict | None:
    """Figures for one contact from [(paid_at, amount), ...]; None when they never paid."""
    if not payments:
        return None
    ordered = sorted((_day(p), int(a)) for p, a in payments)
    days = [d for d, _ in ordered]
    gaps = [(b - a).days for a, b in zip(days, days[1:]) if (b - a).days > 0]
    gap = max(1.0, float(statistics.median(gaps))) if gaps else float(DEFAULT_GAP)
    since_last = max(0, (today - days[-1]).days)
    ratio = since_last / gap
    status = "on_time" if ratio < DUE_AT else "due" if ratio < DRIFTING_AT else "drifting"
    return {
        "orders": len(ordered), "lifetime": sum(a for _, a in ordered), "gap": gap,
        "since_last": since_last, "ratio": ratio, "status": status, "past_due": ratio >= DUE_AT,
        "first_paid": days[0].isoformat(), "last_paid": days[-1].isoformat(),
        "next_due": (days[-1] + timedelta(days=round(gap))).isoformat(),
        "days_late": max(0, since_last - round(gap)),
    }


def portfolio(conn: sqlite3.Connection, today: date, include_demo: bool = False) -> list[dict]:
    """Every contact with at least one payment, richest first, each with its summarize() figures."""
    rows = conn.execute(
        f"""SELECT c.id, c.name, c.company_name, c.is_demo, p.paid_at, p.amount
            FROM contacts c JOIN contact_payments p ON p.contact_id = c.id
            {"" if include_demo else "WHERE c.is_demo = 0"} ORDER BY c.id, p.paid_at""").fetchall()
    people: dict[int, dict] = {}
    for r in rows:
        person = people.setdefault(r["id"], {"id": r["id"], "name": r["name"], "company": r["company_name"] or "",
                                              "is_demo": bool(r["is_demo"]), "payments": []})
        person["payments"].append((r["paid_at"], r["amount"]))
    out = []
    for person in people.values():
        figures = summarize(person.pop("payments"), today)
        out.append({**person, **figures, "since": figures["first_paid"][:7]})
    return sorted(out, key=lambda p: (-p["lifetime"], p["id"]))


def format_vnd(amount: int) -> str:
    """299000 -> '299k', 1200000 -> '1,2tr', 2300000000 -> '2,3tỷ', 450 -> '450'."""
    if amount >= 1_000_000_000:
        return f"{amount / 1_000_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "tỷ"
    if amount >= 1_000_000:
        text = f"{amount / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{text}tr"
    if amount >= 1_000:
        return f"{round(amount / 1_000)}k"
    return str(amount)


def headline(people: list[dict]) -> dict | None:
    """The two most valuable contacts past their renewal, in one sentence. None when nobody is late."""
    late = sorted((p for p in people if p["past_due"]), key=lambda p: (-p["lifetime"], p["id"]))[:2]
    if not late:
        return None
    names = [p["name"] for p in late]
    average = sum(p["lifetime"] for p in late) // sum(p["orders"] for p in late)
    who = f"{names[0]} và {names[1]} đang trôi đi" if len(names) == 2 else f"{names[0]} đang trôi đi"
    return {"names": names, "ids": [p["id"] for p in late], "average_payment": average,
            "text": who, "average_text": f"Khoảng {format_vnd(average)} một lần trả"}


# --- sample data ------------------------------------------------------------------------------

_FAMILY = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương"]
_MIDDLE = ["Văn", "Thị", "Minh", "Quốc", "Thanh", "Hồng", "Ngọc", "Đức", "Anh", "Gia", "Bảo", "Khánh", "Tuấn", "Thu"]
_GIVEN = ["An", "Bình", "Châu", "Dũng", "Giang", "Hà", "Hiếu", "Hùng", "Lan", "Linh", "Long", "Mai", "Nam", "Nhi",
          "Phúc", "Quân", "Sơn", "Thảo", "Trang", "Trung", "Vy", "Yến", "Khoa", "Huy", "Tâm"]
_COMPANY = ["Sao Mai", "Hải Đăng", "Xanh Việt", "Minh Long", "An Phát", "Thiên Ân", "Kim Cương", "Đại Dương"]
_TIERS = [("Starter", 299_000, 45), ("Pro", 599_000, 30), ("Team", 1_200_000, 18), ("Enterprise", 2_900_000, 7)]


def _profile(seed: int, index: int, today: date) -> tuple[dict, list[tuple[str, int, str]]]:
    """One sample contact and their payments, a pure function of (seed, index)."""
    rng = random.Random(f"{seed}:{index}")
    name = f"{rng.choice(_FAMILY)} {rng.choice(_MIDDLE)} {rng.choice(_GIVEN)}"
    company = f"Công ty {rng.choice(_COMPANY)}" if rng.random() < 0.3 else ""
    product, price, _ = rng.choices(_TIERS, weights=[t[2] for t in _TIERS])[0]
    roll = rng.random()
    cycle = 30 if rng.random() < 0.88 else rng.choice([45, 60, 75])        # most renew monthly
    if roll < 0.64:
        idle = rng.randint(0, int(cycle * 0.95))                           # paid recently: on time
    elif roll < 0.82:
        idle = rng.randint(int(cycle * 1.0), int(cycle * 1.24))            # due
    elif roll < 0.95:
        idle = rng.randint(int(cycle * 1.25), int(cycle * 2.2))            # drifting
    else:
        idle = rng.randint(int(cycle * 2.4), int(cycle * 4))               # lapsed
    last = today - timedelta(days=idle)
    count = rng.randint(2, 30)
    paid, when = [], last
    for _ in range(count):
        paid.append((when.isoformat(), price * (2 if rng.random() < 0.06 else 1), product))   # an occasional add-on month
        when -= timedelta(days=cycle + rng.randint(-3, 3))
    slug = f"{index:04d}"
    return ({"name": name, "company": company, "email": f"demo{slug}@example.com"}, list(reversed(paid)))


def seed_demo(conn: sqlite3.Connection, today: date, n: int = 300, seed: int = 42) -> int:
    """Add sample contacts (flagged is_demo) up to `n` in total; returns how many were created.
    Additive and repeatable: contact i is a pure function of (seed, i), and nothing real is touched."""
    have = conn.execute("SELECT COUNT(*) FROM contacts WHERE is_demo = 1").fetchone()[0]
    for index in range(have, n):
        person, payments = _profile(seed, index, today)
        cur = conn.execute(
            "INSERT INTO contacts (name, company_name, email, phone, is_demo, created_at) VALUES (?, ?, ?, '', 1, ?)",
            (person["name"], person["company"], person["email"], payments[0][0]))
        conn.executemany(
            "INSERT INTO contact_payments (contact_id, paid_at, amount, product, is_demo) VALUES (?, ?, ?, ?, 1)",
            [(cur.lastrowid, d, a, pr) for d, a, pr in payments])
    conn.commit()
    return max(0, n - have)


def clear_demo(conn: sqlite3.Connection) -> dict:
    """Delete the sample contacts and everything hanging off them. Real contacts are never matched."""
    ids = [r[0] for r in conn.execute("SELECT id FROM contacts WHERE is_demo = 1")]
    marks = ",".join("?" * len(ids))
    drafts = payments = 0
    if ids:
        drafts = conn.execute(f"DELETE FROM crm_contact_drafts WHERE contact_id IN ({marks})", ids).rowcount
        payments = conn.execute(f"DELETE FROM contact_payments WHERE contact_id IN ({marks})", ids).rowcount
        conn.execute(f"DELETE FROM contacts WHERE id IN ({marks})", ids)
    conn.commit()
    return {"contacts": len(ids), "payments": payments, "drafts": drafts}


# --- what the Contact page asks for -----------------------------------------------------------

PAGE_ROWS = 25          # contact table rows per page
AVATAR_POOL = 40          # richest contacts whose names the chart may need as avatars
SELECTION_ROWS = 10       # rows the table shows for a chart selection
_FIGURES = ("orders", "lifetime", "gap", "since_last", "ratio", "status", "past_due", "first_paid", "last_paid",
            "next_due", "days_late")


def _matches(contact: dict, q: str) -> bool:
    haystack = " ".join(str(contact.get(k) or "") for k in
                        ("name", "company_name", "email", "phone", "ai_reason", "content_snippet")).lower()
    return q.lower() in haystack


def contacts_page(conn: sqlite3.Connection, today: date, include_demo: bool = False, q: str = "",
                  limit: int = PAGE_ROWS, offset: int = 0, rows_only: bool = False) -> dict:
    """Everything the Contact page needs in one go: one page of table rows (richest first, then
    newest) and, unless a search or `rows_only` (turning a page) asks for rows alone, the retention
    block's headline, totals and chart points.

    `real_total` counts real contacts only: it is what the sidebar badge shows."""
    people = {p["id"]: p for p in portfolio(conn, today, include_demo)}
    everyone = list_contacts(conn, include_demo)
    real_total = sum(1 for c in everyone if not c["is_demo"]) if include_demo else len(everyone)
    rows = [c for c in everyone if not q.strip() or _matches(c, q.strip())]
    for c in rows:
        figures = people.get(c["id"])
        c.update({k: figures[k] for k in _FIGURES} if figures else {"status": ""})
    rows.sort(key=lambda c: (c["id"] not in people, -(c.get("lifetime") or 0)))   # stable: newest first among equals
    out = {"contacts": rows[offset:offset + limit], "total": len(rows), "offset": offset, "limit": limit,
           "real_total": real_total}
    if q.strip() or rows_only:
        return out
    ranked = list(people.values())
    late = [p for p in ranked if p["past_due"]]
    out["retention"] = {
        "thresholds": THRESHOLDS,
        "headline": headline(ranked),
        "totals": {"contacts": len(ranked), "on_time": len(ranked) - len(late), "past_due": len(late),
                   "without_history": len(everyone) - len(ranked)},
        "points": [{"id": p["id"], "ratio": round(p["ratio"], 3), "lifetime": p["lifetime"], "status": p["status"]}
                   for p in ranked],
        "avatars": [{"id": p["id"], "name": p["name"], "status": p["status"]} for p in ranked[:AVATAR_POOL]],   # the page shows the top few of whatever is in view
        "has_demo": bool(conn.execute("SELECT 1 FROM contacts WHERE is_demo = 1 LIMIT 1").fetchone()),
        "has_payments": bool(ranked),
    }
    return out


def contact_detail(conn: sqlite3.Connection, contact_id: int, today: date) -> dict | None:
    """One contact in full (email and phone live here and nowhere in the chart data)."""
    found = [c for c in list_contacts(conn) if c["id"] == contact_id]
    if not found:
        return None
    pays = [dict(r) for r in conn.execute(
        "SELECT paid_at, amount, product FROM contact_payments WHERE contact_id = ? ORDER BY paid_at DESC", (contact_id,))]
    figures = summarize([(p["paid_at"], p["amount"]) for p in pays], today)
    return {"contact": found[0], "figures": figures, "payments": pays}


def rows_for(conn: sqlite3.Connection, ids: list[int], today: date, limit: int = SELECTION_ROWS,
             offset: int = 0) -> dict:
    """The table rows for a chart selection: one page of `ids`, richest first, with their figures, plus
    how many were asked for. Sample contacts are allowed here because the chart already decided what to show."""
    wanted = {int(i) for i in ids}
    people = {p["id"]: p for p in portfolio(conn, today, include_demo=True) if p["id"] in wanted}
    rows = [c for c in list_contacts(conn, include_demo=True) if c["id"] in people]
    for c in rows:
        c.update({k: people[c["id"]][k] for k in _FIGURES})
    rows.sort(key=lambda c: (-c["lifetime"], c["id"]))
    return {"contacts": rows[offset:offset + limit], "total": len(rows), "offset": offset, "limit": limit}
