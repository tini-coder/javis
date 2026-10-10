"""Buying-intent scoring with TypeSafe JEV, falling back to the keyword rules.

The rules in lead_scoring.py match phrases. JEV reads the post and picks WHAT KIND of
buying signal it is, which is what a salesperson needs: someone comparing tools, someone
fed up with the one they have, someone asking a price, someone asking for a
recommendation, a seller advertising, or nothing. JEV returns a class and a confidence,
not prose, so the stored reason is that class in plain words plus the confidence, never
an invented explanation.

Opt in with TINI_LEAD_SCORING=jev (needs TYPESAFE_API_KEY). Any JEV failure falls back to
the rules for that post, so a scan never fails because of it.

    class                   score
    asking_price             90
    comparing_tools          85
    dissatisfied             75
    seeking_recommendation   70
    none                     20
    seller                    5

A pick JEV is less than 50% sure of is capped at 55 (MEDIUM): unsure never reads as HIGH.
Phone and email in the text still add 5 each. HIGH >= 70, MEDIUM >= 55, else LOW, the
same cut-offs as the rules.
"""

from __future__ import annotations

import os
from collections.abc import Callable

from tini.services.lead_scoring import ScoredLeadResult, extract_contact_info, score_lead_intent

QUESTION = {
    "intent": {
        "type": "choice",
        "instructions": (
            "A public post from a Vietnamese forum, group or comment thread. The audience is "
            "people who want to learn AI tools (ChatGPT, Claude, Cursor, n8n, agents) to improve "
            "their skills or career. What is the author's intent to learn or buy training? "
            "Only learning AI tools counts: a course or tool for anything else (solar power, "
            "cooking, a kids' app) is none, however clearly the author is shopping."
        ),
        "criteria": {
            "asking_price": "Asks what a course, mentor, class or AI tool plan costs.",
            "comparing_tools": "Is choosing between courses, mentors or AI tools, or asks which "
                               "is better to learn.",
            "dissatisfied": "Complains about, or wants to leave, the tool or service they use now "
                            "and is looking for something else.",
            "seeking_recommendation": "Wants to learn AI tools and asks where to start, for a roadmap, "
                                      "a course, a teacher or learning material.",
            "seller": "Advertises or offers their own product, service, course or referral link, "
                      "or steers readers to a review, ranking or affiliate site.",
            "none": "Chit-chat, news, a how-to question, or anything with no intent to buy.",
        },
    },
}
WEIGHT = {"asking_price": 90, "comparing_tools": 85, "dissatisfied": 75,
          "seeking_recommendation": 70, "none": 20, "seller": 5}
LABEL = {"asking_price": "Hỏi giá", "comparing_tools": "Đang so sánh công cụ",
         "dissatisfied": "Đang chê giải pháp hiện tại", "seeking_recommendation": "Tìm giải pháp / xin gợi ý",
         "seller": "Có vẻ là người bán", "none": "Không có tín hiệu mua"}
MIN_CONFIDENCE = 0.5
UNSURE_CAP = 55

Judge = Callable[[str], tuple[str, float | None]]


def jev_enabled() -> bool:
    return os.getenv("TINI_LEAD_SCORING", "").strip().lower() == "jev"


def jev_judge(text: str) -> tuple[str, float | None]:
    from tini.jev import evaluate_system_one

    answer = evaluate_system_one(text, QUESTION)["answers"]["intent"]
    return answer["value"], answer.get("confidence")


def score_with_judge(text: str, judge: Judge) -> ScoredLeadResult:
    """Score from a judge's (class, confidence). Raises whatever the judge raises."""
    intent, confidence = judge(text)
    score = WEIGHT[intent]
    unsure = confidence is not None and confidence < MIN_CONFIDENCE
    if unsure:
        score = min(score, UNSURE_CAP)
    phone, email = extract_contact_info(text)
    reasons = [LABEL[intent] + (f" ({confidence:.0%})" if confidence is not None else "")]
    if unsure:
        reasons.append("JEV chưa chắc")
    if phone:
        score += 5
        reasons.append("Có SĐT")
    if email:
        score += 5
        reasons.append("Có email")
    score = min(100, score)
    level = "HIGH" if score >= 70 else "MEDIUM" if score >= 55 else "LOW"
    return ScoredLeadResult(phone_number=phone, email=email, intent_score=score,
                            intent_level=level, ai_reason="JEV: " + " · ".join(reasons))


def score_lead(text: str, judge: Judge | None = None) -> ScoredLeadResult:
    """The scanner's entry point: JEV when enabled, otherwise (or on any failure) the rules."""
    if judge is None and not jev_enabled():
        return score_lead_intent(text)
    try:
        return score_with_judge(text, judge or jev_judge)
    except Exception:  # noqa: BLE001 — JEVError, bad class, network: never fail the scan over a score
        return score_lead_intent(text)
