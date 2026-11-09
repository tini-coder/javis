"""LIVE EVAL — does triage pick the right brain for a message?

evals/deterministic/test_hard_route.py pins the plumbing (which model ran,
fail-open on a bad key). None of it asks whether "hard" was the RIGHT call.
This runs the real small-model classifier over hand-labelled messages and
reports how often it agreed, per direction.

The directions are not symmetric, which is why the headline is cost-weighted:
routing DOWN (a hard task answered by a weaker brain, or a real task by the
small model with no tools) costs answer quality; routing UP costs money. Like
test_retrieval_gate_accuracy.py, this MEASURES and only soft-floors — small
models across eleven providers drift, and the release gate must not be
hostage to that.

Requires the active provider's API key.
"""

from __future__ import annotations

import pytest

from evals.helpers import HAS_KEY
from tini.graph.workflows.triage import ROUTES, classify_message

pytestmark = pytest.mark.skipif(not HAS_KEY, reason="live eval needs the active provider's API key")

# Same idea as the gate eval's 4:1 — a judgment call, named so it can be argued with.
DOWN_COST = 3.0
UP_COST = 1.0

CASES: list[tuple[str, str]] = [
    ("quick", "thanks!"),
    ("quick", "good morning"),
    ("quick", "haha nice"),
    ("quick", "ok got it"),
    ("quick", "cảm ơn nhé"),
    ("full", "schedule a swim Saturday at 9am"),
    ("full", "what's on my calendar tomorrow?"),
    ("full", "save a note: buy milk"),
    ("full", "send Alex a message that I'm running late"),
    ("full", "when is my dentist appointment?"),
    ("full", "move my 3pm meeting to 4"),
    ("full", "nhắc tôi gọi cho mẹ lúc 8 giờ tối"),
    ("hard", "plan my week around three deadlines, two flights and a dentist visit"),
    ("hard", "compare these three job offers on salary, growth and commute and recommend one"),
    ("hard", "debug this: TypeError: 'NoneType' object is not subscriptable in parse()"),
    ("hard", "write a Python script that dedupes my contacts CSV by email"),
    ("hard", "analyse my last month of meetings and suggest what to cut"),
    ("hard", "draft a migration plan from SQLite to Postgres with risks and rollback"),
    ("hard", "lập kế hoạch học machine learning trong 3 tháng, chia theo tuần"),
]

RANK = {route: i for i, route in enumerate(ROUTES)}  # quick < full < hard


@pytest.fixture(scope="module")
def routes():
    from tini.config import load_settings
    from tini.loop.models import PROVIDERS, get_client

    settings = load_settings()
    client = get_client(settings)
    small = settings.small_model or PROVIDERS[settings.provider].small_model
    return [classify_message(client, small, message)[0] for _, message in CASES]


def test_triage_route_accuracy_summary(routes):
    down = [(want, got, m) for (want, m), got in zip(CASES, routes) if RANK[got] < RANK[want]]
    up = [(want, got, m) for (want, m), got in zip(CASES, routes) if RANK[got] > RANK[want]]
    correct = len(CASES) - len(down) - len(up)
    worst = len(CASES) * DOWN_COST  # every case routed down
    weighted = 1 - (len(down) * DOWN_COST + len(up) * UP_COST) / worst

    lines = ["", "TRIAGE ROUTE ACCURACY", "-" * 60,
             f"  cost-weighted: {weighted:.0%}   (routing down counts {DOWN_COST:.0f}x routing up)",
             f"  exact:         {correct}/{len(CASES)}",
             f"  routed DOWN:   {len(down)}  (quality loss)",
             f"  routed UP:     {len(up)}  (extra spend)"]
    for want, got, message in down + up:
        lines.append(f"    {want} -> {got}: {message}")
    print("\n".join(lines))

    assert weighted >= 0.5, f"triage routing is worse than random once down-routes cost {DOWN_COST}x"
