"""DETERMINISTIC EVAL — background agents (spec 031): schedule, level, notify, dedupe.

Everything offline: the model runner, the chat/alert delivery and JEV are fakes.
"""

from datetime import datetime, timedelta

import pytest

from tini.db import connect
from tini.subagents import background as bg

T0 = datetime(2026, 10, 3, 9, 0)


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    yield c
    c.close()


def agent(conn, **over):
    data = {"id": "watch", "name": "Watcher", "goal": "check things", "tools": ["search_web"],
            "schedule": "interval", "every_minutes": 60, "notify_level": "warning", "enabled": True, **over}
    return bg.save_agent(conn, data, now=T0)


def reply(level, title, body="Found something."):
    return f"{body}\nLEVEL: {level}\nTITLE: {title}"


class Inbox:
    def __init__(self):
        self.sent = []

    def __call__(self, cfg, run):
        self.sent.append((cfg["name"], run["level"], run["title"]))


def test_schedule_math():
    assert bg.next_run({"schedule": "interval", "every_minutes": 5}, T0) == T0 + timedelta(minutes=15), "15 min floor"
    assert bg.next_run({"schedule": "daily", "daily_at": "07:00"}, T0) == datetime(2026, 10, 4, 7, 0)
    assert bg.next_run({"schedule": "daily", "daily_at": "10:30"}, T0) == datetime(2026, 10, 3, 10, 30)
    assert bg.next_run({"schedule": "manual"}, T0) is None


def test_result_contract_and_missing_level_is_quiet():
    assert bg.parse_result(reply("urgent", "Buyer waiting"))[:2] == ("urgent", "Buyer waiting")
    level, _, body = bg.parse_result("I looked around, nothing new.")
    assert level == "info" and "LEVEL" not in body


def test_jev_can_lower_but_never_raise():
    assert bg.combine_levels("urgent", "info", 0.9) == "info"
    assert bg.combine_levels("info", "urgent", 0.95) == "info"
    assert bg.combine_levels("urgent", "info", 0.4) == "urgent", "unsure JEV is ignored"


def test_warning_reaches_chat_info_does_not(conn):
    a, inbox = agent(conn), Inbox()
    run = bg.run_agent(conn, a, lambda cfg: reply("warning", "2 new buyers"), inbox, now=T0)
    assert run["status"] == "completed" and run["notified"] == 1
    assert inbox.sent == [("Watcher", "warning", "2 new buyers")]
    bg.run_agent(conn, a, lambda cfg: reply("info", "nothing new"), inbox, now=T0 + timedelta(hours=1))
    assert len(inbox.sent) == 1


def test_same_alert_is_not_resent_within_24h(conn):
    a, inbox = agent(conn), Inbox()
    bg.run_agent(conn, a, lambda cfg: reply("urgent", "Buyer waiting!"), inbox, now=T0)
    again = bg.run_agent(conn, a, lambda cfg: reply("urgent", "buyer   waiting"), inbox, now=T0 + timedelta(hours=3))
    assert len(inbox.sent) == 1 and again["note"] == "deduped"
    bg.run_agent(conn, a, lambda cfg: reply("urgent", "Buyer waiting!"), inbox, now=T0 + timedelta(hours=25))
    assert len(inbox.sent) == 2, "a day later it may be news again"


def test_jev_lowering_stops_a_false_alarm(conn):
    a, inbox = agent(conn), Inbox()
    run = bg.run_agent(conn, a, lambda cfg: reply("urgent", "Weekly newsletter"), inbox,
                       judge=lambda text: ("info", 0.9), now=T0)
    assert run["level"] == "info" and run["agent_level"] == "urgent" and inbox.sent == []


def test_a_failed_run_is_recorded_and_releases_the_agent(conn):
    a = agent(conn)

    def boom(cfg):
        raise RuntimeError("sub-agent timed_out")

    run = bg.run_agent(conn, a, boom, Inbox(), now=T0)
    assert run["status"] == "failed" and "timed_out" in run["result"]
    assert bg.get_agent(conn, "watch")["running"] is False


def test_no_parallel_run_of_the_same_agent(conn):
    a = agent(conn)
    conn.execute("UPDATE background_agents SET running = 1 WHERE id = 'watch'")
    assert bg.run_agent(conn, a, lambda cfg: reply("urgent", "x"), Inbox(), now=T0)["status"] == "skipped"


def test_tick_runs_only_due_enabled_agents(conn):
    agent(conn)                                                   # next run T0 + 60 min
    agent(conn, id="off", enabled=False)
    calls = []
    runner = lambda cfg: (calls.append(cfg["id"]), reply("info", "ok"))[1]   # noqa: E731
    assert bg.tick(conn, runner, Inbox(), now=T0 + timedelta(minutes=30)) == 0
    assert bg.tick(conn, runner, Inbox(), now=T0 + timedelta(minutes=61)) == 1
    assert calls == ["watch"]
    assert bg.get_agent(conn, "watch")["next_run_at"] == (T0 + timedelta(minutes=121)).isoformat()


def test_acting_tools_are_refused_and_seeds_start_disabled(conn):
    a = agent(conn, tools=["search_web", "send_message", "delete_user"])
    assert a["tools"] == ["search_web"]
    bg.seed_agents(conn)
    seeded = [x for x in bg.list_agents(conn) if x["id"] in {"lead-watcher", "inbox-watcher", "niche-news"}]
    assert len(seeded) == 3 and not any(x["enabled"] for x in seeded)


def test_mcp_write_tools_are_refused_by_name():
    """Live: the tool list offered linear_save_issue / save_note to unattended agents."""
    offered = ["linear_save_issue", "linear_save_comment", "save_note", "schedule_task",
               "linear_list_issues", "search_web", "read_gmail_today", "trigger_lead_scan"]
    assert bg.allowed_tools(offered) == ["linear_list_issues", "search_web", "read_gmail_today",
                                         "trigger_lead_scan"]


def test_telegram_push_only_to_allowed_users(monkeypatch):
    """Urgent findings go to the phone, but only to TELEGRAM_ALLOWED_USER — never to "anyone"."""
    from tini.gateway import telegram

    sent = []
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "x")
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER", "")
    assert telegram.push("hi", sender=sent.append) == 0 and sent == []
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER", "111,222")
    assert telegram.push("hi", sender=sent.append) == 2 and sent == ["111", "222"]
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
    assert telegram.push("hi", sender=sent.append) == 0
