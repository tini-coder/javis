"""DETERMINISTIC EVAL — proactive watchers: what makes Tini speak first, and when it stays quiet.

Pins each watcher's threshold, the reminder window, the off switch and the phone-push floor.
No model, no network: delivery is a fake inbox.
"""

from datetime import UTC, datetime, timedelta

import pytest

from tini.db import connect
from tini.ops import watchers
from tini.subagents import background

NOW = datetime(2026, 10, 10, 9, 0, tzinfo=UTC)


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    yield c
    c.close()


class Inbox:
    def __init__(self):
        self.sent = []

    def __call__(self, cfg, run):
        self.sent.append((cfg["id"], run["level"], run["title"], run["result"]))


def lead(conn, name, hours_ago, score=90, level="HIGH", status="NEW", demo=0):
    at = (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("INSERT INTO social_leads (channel_id, author_name, content_snippet, intent_score, intent_level,"
                 " status, scanned_at, is_demo) VALUES ('facebook', ?, 'cần mua CRM', ?, ?, ?, ?, ?)",
                 (name, score, level, status, at, demo))
    conn.commit()


def earnings(conn, slug, by_month, clicks=None):
    pid = conn.execute("INSERT INTO affiliate_programs (slug, name, status) VALUES (?, ?, 'joined')",
                       (slug, slug.title())).lastrowid
    lid = conn.execute("INSERT INTO affiliate_links (program_id, label) VALUES (?, 'main')", (pid,)).lastrowid
    for month, amount in by_month.items():
        conn.execute("INSERT INTO affiliate_stats (link_id, month, clicks, earnings) VALUES (?, ?, ?, ?)",
                     (lid, month, (clicks or {}).get(month, 0), amount))
    conn.commit()


# ---- leads

def test_hot_lead_untouched_for_a_day_is_flagged(conn):
    lead(conn, "An", hours_ago=30)
    lead(conn, "Fresh", hours_ago=2)                       # too new to nag about
    lead(conn, "Cold", hours_ago=30, score=40, level="LOW")  # not hot
    lead(conn, "Done", hours_ago=30, status="CONTACTED")
    lead(conn, "Sample", hours_ago=30, demo=1)
    lead(conn, "Ancient", hours_ago=24 * 20)
    [f] = watchers.check_leads(conn, NOW)
    assert f["title"].startswith("1 lead") and "An" in f["body"] and f["level"] == "warning"


def test_a_lead_left_three_days_is_urgent(conn):
    lead(conn, "An", hours_ago=80)
    assert watchers.check_leads(conn, NOW)[0]["level"] == "urgent"


def test_no_hot_leads_means_silence(conn):
    assert watchers.check_leads(conn, NOW) == []


# ---- affiliate

def test_last_full_month_drop_is_flagged_with_a_cause(conn):
    earnings(conn, "heygen", {"2026-08": 200, "2026-09": 100, "2026-10": 1},
             clicks={"2026-08": 1000, "2026-09": 400})
    earnings(conn, "steady", {"2026-08": 200, "2026-09": 190})
    earnings(conn, "tiny", {"2026-08": 5, "2026-09": 0})   # too small to notice
    [f] = watchers.check_affiliate(conn, NOW.date())
    assert f["title"] == "Affiliate Heygen giảm 50% trong tháng 2026-09"
    assert "Clicks cũng giảm" in f["suggest"]
    assert f["key"] == "affiliate:heygen:2026-09"


def test_the_running_month_is_never_compared(conn):
    earnings(conn, "heygen", {"2026-09": 200, "2026-10": 1})
    assert watchers.check_affiliate(conn, NOW.date()) == []


# ---- retention

def test_contact_past_renewal_is_flagged(conn):
    cid = conn.execute("INSERT INTO contacts (name) VALUES ('Lan')").lastrowid
    for days in (100, 70, 40):
        conn.execute("INSERT INTO contact_payments (contact_id, paid_at, amount) VALUES (?, ?, 599000)",
                     (cid, (NOW.date() - timedelta(days=days)).isoformat()))
    conn.commit()
    [f] = watchers.check_retention(conn, NOW.date())
    assert "Lan" in f["body"] and "trôi đi" in f["title"]


# ---- delivery

def test_a_finding_is_delivered_once_then_reminded_after_its_window(conn):
    lead(conn, "An", hours_ago=30)
    inbox = Inbox()
    assert len(watchers.run(conn, inbox, NOW, ["leads"])) == 1
    assert watchers.run(conn, inbox, NOW + timedelta(hours=2), ["leads"]) == []
    assert len(watchers.run(conn, inbox, NOW + timedelta(hours=25), ["leads"])) == 1
    cfg_id, _, _, result = inbox.sent[0]
    assert cfg_id == "watch-leads" and "Gợi ý:" in result


def test_a_new_lead_changes_the_finding_and_is_not_deduped(conn):
    lead(conn, "An", hours_ago=30)
    inbox = Inbox()
    watchers.run(conn, inbox, NOW, ["leads"])
    lead(conn, "Binh", hours_ago=26)
    assert len(watchers.run(conn, inbox, NOW + timedelta(hours=1), ["leads"])) == 1


def test_off_switch_and_selection():
    assert watchers.enabled_watchers("off") == []
    assert watchers.enabled_watchers("") == list(watchers.WATCHERS)
    assert watchers.enabled_watchers("leads, nope") == ["leads"]


def test_push_floor(monkeypatch):
    monkeypatch.delenv("TINI_PUSH_LEVEL", raising=False)
    assert background.should_push("urgent") and not background.should_push("warning")
    monkeypatch.setenv("TINI_PUSH_LEVEL", "warning")
    assert background.should_push("warning") and not background.should_push("info")
    monkeypatch.setenv("TINI_PUSH_LEVEL", "off")
    assert not background.should_push("urgent")
