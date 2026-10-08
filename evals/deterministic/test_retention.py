"""DETERMINISTIC EVAL — who is due to renew, and what they are worth.

Pins the arithmetic (median gap, ratio, the 1.0 and 1.25 thresholds), the headline, and the sample
data: deterministic, additive, and removable without touching a real contact.
"""

from datetime import date, timedelta

import pytest

from tini.db import connect
from tini.ops.social_leads import get_sidebar_counts
from tini.services import retention

TODAY = date(2026, 10, 8)


def pays(*days_ago, amount=599_000):
    return [((TODAY - timedelta(days=d)).isoformat(), amount) for d in days_ago]


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    yield c
    c.close()


def _contact(conn, name, payments, demo=0):
    cur = conn.execute("INSERT INTO contacts (name, is_demo) VALUES (?, ?)", (name, demo))
    conn.executemany("INSERT INTO contact_payments (contact_id, paid_at, amount, is_demo) VALUES (?, ?, ?, ?)",
                     [(cur.lastrowid, d, a, demo) for d, a in payments])
    conn.commit()
    return cur.lastrowid


# ---- the arithmetic

def test_a_steady_monthly_payer_is_on_time_until_the_gap_is_up():
    s = retention.summarize(pays(90, 60, 30, 10), TODAY)
    assert (s["orders"], s["lifetime"], s["gap"], s["since_last"]) == (4, 4 * 599_000, 30.0, 10)
    assert s["status"] == "on_time" and not s["past_due"]
    assert s["next_due"] == (TODAY - timedelta(days=10) + timedelta(days=30)).isoformat()


def test_the_gap_is_the_median_so_one_long_pause_does_not_move_it():
    assert retention.summarize(pays(200, 170, 140, 110, 20), TODAY)["gap"] == 30.0   # gaps 30,30,30,90


@pytest.mark.parametrize("since,status,past_due", [
    (29, "on_time", False), (30, "due", True), (37, "due", True), (38, "drifting", True), (75, "drifting", True)])
def test_the_thresholds_sit_exactly_at_1_and_1_25_of_the_gap(since, status, past_due):
    s = retention.summarize(pays(since + 60, since + 30, since), TODAY)             # a 30-day gap
    assert (s["status"], s["past_due"]) == (status, past_due)


def test_a_single_payment_assumes_a_thirty_day_gap_and_nobody_who_never_paid_is_summarised():
    assert retention.summarize(pays(40), TODAY)["gap"] == 30.0 and retention.summarize(pays(40), TODAY)["status"] == "drifting"
    assert retention.summarize([], TODAY) is None


def test_same_day_duplicates_and_future_dates_do_not_break_it():
    s = retention.summarize(pays(10, 10, 40), TODAY)
    assert s["gap"] == 30.0
    assert retention.summarize([((TODAY + timedelta(days=5)).isoformat(), 1)], TODAY)["since_last"] == 0


def test_days_late_counts_past_the_usual_gap():
    s = retention.summarize(pays(74, 44, 14 + 30), TODAY)       # gap 30, last paid 44 days ago
    assert (s["since_last"], s["days_late"]) == (44, 14)


# ---- the portfolio and the headline

def test_portfolio_covers_only_contacts_with_payments_richest_first_and_hides_demo_by_default(conn):
    rich = _contact(conn, "Rich", pays(90, 60, 30, 40, 5), 0)
    small = _contact(conn, "Small", pays(10), 0)
    _contact(conn, "Sample", pays(10, 40), 1)
    conn.execute("INSERT INTO contacts (name) VALUES ('No payments')")
    conn.commit()
    assert [p["id"] for p in retention.portfolio(conn, TODAY)] == [rich, small]
    assert len(retention.portfolio(conn, TODAY, include_demo=True)) == 3
    assert retention.portfolio(conn, TODAY)[0]["since"] == (TODAY - timedelta(days=90)).isoformat()[:7]


def test_the_headline_names_the_two_most_valuable_late_contacts_and_their_average_payment(conn):
    _contact(conn, "Late big", pays(130, 100, 70, 40), 0)                      # drifting, 4 x 599k
    big = _contact(conn, "Late bigger", [(d, 2_900_000) for d, _ in pays(150, 120, 90, 60)], 0)
    _contact(conn, "On time", pays(60, 30, 5), 0)
    h = retention.headline(retention.portfolio(conn, TODAY))
    assert h["text"] == "Late bigger và Late big đang trôi đi" and h["ids"][0] == big
    assert h["average_payment"] == (4 * 2_900_000 + 4 * 599_000) // 8
    assert retention.headline([p for p in retention.portfolio(conn, TODAY) if not p["past_due"]]) is None


def test_money_is_written_the_vietnamese_short_way():
    assert [retention.format_vnd(n) for n in (450, 299_000, 1_200_000, 2_000_000, 43_668_000)] == ["450", "299k", "1,2tr", "2tr", "43,7tr"]


# ---- the sample data

def test_the_sample_data_is_flagged_deterministic_and_has_a_real_spread(conn):
    assert retention.seed_demo(conn, TODAY, n=200) == 200
    assert conn.execute("SELECT COUNT(*) FROM contacts WHERE is_demo = 1").fetchone()[0] == 200
    assert conn.execute("SELECT COUNT(*) FROM contact_payments WHERE is_demo = 0").fetchone()[0] == 0
    people = retention.portfolio(conn, TODAY, include_demo=True)
    statuses = {s: sum(p["status"] == s for p in people) for s in ("on_time", "due", "drifting")}
    assert all(count >= 8 for count in statuses.values()), statuses
    assert people[0]["lifetime"] > 20 * people[-1]["lifetime"], "spend spreads over orders of magnitude"


def test_seeding_twice_adds_nothing_and_a_bigger_n_only_adds_the_difference(conn, tmp_path):
    def samples(c):
        return [tuple(r) for r in c.execute("SELECT name, email FROM contacts WHERE is_demo = 1 ORDER BY id")]

    retention.seed_demo(conn, TODAY, n=50)
    first_fifty = samples(conn)
    assert retention.seed_demo(conn, TODAY, n=50) == 0
    assert retention.seed_demo(conn, TODAY, n=80) == 30
    assert samples(conn)[:50] == first_fifty, "the first contacts do not change when more are added"
    (tmp_path / "second").mkdir()
    other = connect(tmp_path / "second")
    retention.seed_demo(other, TODAY, n=80)
    assert samples(other) == samples(conn), "same seed, same data"
    other.close()


def test_clearing_the_sample_data_leaves_real_contacts_and_their_payments_alone(conn):
    real = _contact(conn, "Real person", pays(60, 30, 5), 0)
    retention.seed_demo(conn, TODAY, n=40)
    conn.execute("INSERT INTO crm_contact_drafts (contact_id, batch_id, body) "
                 "VALUES ((SELECT id FROM contacts WHERE is_demo = 1 LIMIT 1), 'b1', 'hi')")
    conn.execute("INSERT INTO crm_contact_drafts (contact_id, batch_id, body) VALUES (?, 'b2', 'hello')", (real,))
    conn.commit()
    gone = retention.clear_demo(conn)
    assert gone["contacts"] == 40 and gone["payments"] > 40 and gone["drafts"] == 1
    assert [r[0] for r in conn.execute("SELECT name FROM contacts WHERE name = 'Real person'")] == ["Real person"]
    assert conn.execute("SELECT COUNT(*) FROM contact_payments").fetchone()[0] == 3
    assert conn.execute("SELECT COUNT(*) FROM crm_contact_drafts").fetchone()[0] == 1
    assert retention.clear_demo(conn) == {"contacts": 0, "payments": 0, "drafts": 0}


def test_sample_contacts_do_not_inflate_the_sidebar_contact_count(conn):
    before = get_sidebar_counts(conn)["contacts"]
    retention.seed_demo(conn, TODAY, n=60)
    assert get_sidebar_counts(conn)["contacts"] == before


def test_a_database_from_before_the_demo_flag_gets_the_column(tmp_path):
    c = connect(tmp_path)
    c.execute("ALTER TABLE contacts DROP COLUMN is_demo")
    c.commit()
    c.close()
    c = connect(tmp_path)
    assert "is_demo" in {r[1] for r in c.execute("PRAGMA table_info(contacts)")}
    c.close()
