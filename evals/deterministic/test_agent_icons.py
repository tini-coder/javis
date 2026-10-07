"""DETERMINISTIC EVAL — each kind of background agent has its own icon, from a closed list."""

import pytest

from tini.db import connect
from tini.subagents import background as bg


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    yield c
    c.close()


def test_the_seeded_agents_each_have_their_own_icon(conn):
    bg.seed_agents(conn)
    icons = {a["id"]: a["icon"] for a in bg.list_agents(conn)}
    assert icons == {"lead-watcher": "users", "inbox-watcher": "mail", "niche-news": "newspaper"}


def test_a_chosen_icon_is_kept_and_an_unknown_one_falls_back(conn):
    ok = bg.save_agent(conn, {"name": "Cal", "goal": "watch the calendar", "icon": "calendar-clock"})
    bad = bg.save_agent(conn, {"name": "X", "goal": "do x", "icon": "<script>"})
    none = bg.save_agent(conn, {"name": "Y", "goal": "do y"})
    assert (ok["icon"], bad["icon"], none["icon"]) == ("calendar-clock", "bot", "bot")


def test_saving_again_with_the_icon_keeps_it(conn):
    a = bg.save_agent(conn, {"name": "Cal", "goal": "g", "icon": "search"})
    again = bg.save_agent(conn, {"id": a["id"], "name": "Cal", "goal": "g", "icon": "search", "enabled": True})
    assert again["icon"] == "search"


def test_runs_carry_the_icon_of_their_agent(conn):
    bg.seed_agents(conn)
    conn.execute("INSERT INTO background_agent_runs (agent_id, status, level, title, started_at) "
                 "VALUES ('inbox-watcher', 'completed', 'info', 'ok', '2026-10-07T08:00:00')")
    conn.commit()
    (run,) = bg.list_runs(conn)
    assert run["agent_name"] == "Inbox watcher" and run["agent_icon"] == "mail"


def test_a_database_from_before_icons_gets_the_column_and_the_seed_icons(tmp_path):
    c = connect(tmp_path)
    bg.seed_agents(c)
    c.execute("ALTER TABLE background_agents DROP COLUMN icon")
    c.commit()
    c.close()
    c = connect(tmp_path)   # migration runs here
    assert {a["id"]: a["icon"] for a in bg.list_agents(c)}["lead-watcher"] == "users"
    c.close()


def test_every_icon_in_the_list_is_a_lucide_name_the_page_can_draw():
    assert set(bg.AGENT_ICONS) >= {"bot", "users", "mail", "newspaper"}
    assert all(name == name.lower() and " " not in name for name in bg.AGENT_ICONS)
