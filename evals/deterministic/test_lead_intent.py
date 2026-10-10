"""DETERMINISTIC EVAL — JEV buying-intent scoring: class -> score, caps, fallback.

Offline tests use a scripted judge. The live test (needs TYPESAFE_API_KEY) runs the labelled
posts in evals/data/lead_intent_cases.jsonl through the real JEV.
"""

import json
import os
from pathlib import Path

import pytest

from tini import jev
from tini.services import lead_intent as li
from tini.services.lead_scoring import score_lead_intent

CASES = [json.loads(line) for line in
         (Path(__file__).resolve().parents[1] / "data" / "lead_intent_cases.jsonl").read_text().splitlines()]


def judge(intent, confidence=0.9):
    return lambda text: (intent, confidence)


@pytest.mark.parametrize("intent,score,level", [
    ("asking_price", 90, "HIGH"), ("comparing_tools", 85, "HIGH"), ("dissatisfied", 75, "HIGH"),
    ("seeking_recommendation", 70, "HIGH"), ("none", 20, "LOW"), ("seller", 5, "LOW")])
def test_each_class_maps_to_a_score_and_level(intent, score, level):
    out = li.score_with_judge("x", judge(intent))
    assert (out.intent_score, out.intent_level) == (score, level)
    assert out.ai_reason.startswith("JEV: ") and li.LABEL[intent] in out.ai_reason and "90%" in out.ai_reason


def test_an_unsure_pick_never_reads_as_high():
    out = li.score_with_judge("x", judge("asking_price", 0.4))
    assert (out.intent_score, out.intent_level) == (55, "MEDIUM") and "chưa chắc" in out.ai_reason
    assert li.score_with_judge("x", judge("asking_price", 0.5)).intent_level == "HIGH"
    assert li.score_with_judge("x", judge("dissatisfied", None)).intent_level == "HIGH"   # no confidence given


def test_contact_info_adds_five_each_and_is_returned():
    out = li.score_with_judge("báo giá giúp, 0912345678 hoặc a@b.co", judge("asking_price"))
    assert out.intent_score == 100 and out.phone_number == "0912345678" and out.email == "a@b.co"
    assert "Có SĐT" in out.ai_reason and "Có email" in out.ai_reason


def test_rules_are_the_default_and_the_fallback(monkeypatch):
    text = "Mình đang cân nhắc giữa HubSpot và Zoho CRM, bên nào dễ dùng hơn?"
    monkeypatch.delenv("TINI_LEAD_SCORING", raising=False)
    assert li.score_lead(text).ai_reason == score_lead_intent(text).ai_reason      # off by default
    monkeypatch.setenv("TINI_LEAD_SCORING", "jev")
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    assert "JEV" not in li.score_lead(text).ai_reason                              # no key: rules
    def boom(_):
        raise jev.JEVError("JEV API unavailable")
    assert li.score_lead(text, judge=boom).ai_reason == score_lead_intent(text).ai_reason
    assert li.score_lead(text, judge=judge("nonsense")).ai_reason == score_lead_intent(text).ai_reason


def test_enabled_scoring_uses_jev(monkeypatch):
    monkeypatch.setenv("TINI_LEAD_SCORING", "jev")
    assert li.score_lead("x", judge=judge("comparing_tools")).intent_level == "HIGH"


def test_question_covers_every_scored_class_and_the_scanner_uses_it():
    assert set(li.QUESTION["intent"]["criteria"]) == set(li.WEIGHT) == set(li.LABEL)
    worker = (Path(__file__).resolve().parents[2] / "tini" / "services" / "scanners" / "worker.py").read_text()
    assert "score_lead(" in worker and "score_lead_intent(" not in worker


@pytest.mark.skipif(not os.getenv("TYPESAFE_API_KEY"), reason="live JEV needs TYPESAFE_API_KEY")
def test_live_jev_separates_buyers_from_the_rest():
    buyers = {"asking_price", "comparing_tools", "dissatisfied", "seeking_recommendation"}
    right = group_right = judged = 0
    for case in CASES:
        try:
            got, _ = li.jev_judge(case["text"])
        except jev.JEVError:
            continue   # a transient API failure is not a wrong answer
        judged += 1
        right += got == case["intent"]
        group_right += (got in buyers) == (case["intent"] in buyers)
    assert judged >= len(CASES) - 3
    assert right / judged >= 0.85
    assert group_right == judged        # never mistakes a buyer for a non-buyer or the reverse


def test_vietnamese_gate_and_learner_posts():
    from tini.services.lead_scoring import is_vietnamese, score_lead_intent
    assert is_vietnamese("Mình muốn học AI, bắt đầu từ đâu?")
    assert not is_vietnamese("Looking for a developer to build a chatbot")
    assert score_lead_intent("Mình muốn học ChatGPT và n8n, có khóa học nào không?").intent_level == "HIGH"


def test_the_question_rules_out_off_topic_shopping_and_review_site_spam():
    # A live scan scored SEO spam about solar-power courses HIGH as "comparing_tools".
    q = li.QUESTION["intent"]
    assert "Only learning AI tools counts" in q["instructions"]
    assert "review, ranking or affiliate site" in q["criteria"]["seller"]
