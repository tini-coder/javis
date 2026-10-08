"""Buying-intent scoring for scanned social posts — rules, no model call.

Audience: Vietnamese people who want to learn AI tools to sharpen their skills (courses,
mentors, roadmaps, how-to-learn questions). Posts not written in Vietnamese are dropped
before scoring (`is_vietnamese`).

The question is "is this person looking to BUY?", not "does this post mention
software". In a Facebook group most posts that say "inbox", "liên hệ", "báo giá"
are SELLERS advertising, so those words lower the score instead of raising it.

    base 30
    + buyer phrase   (cần tìm, ai biết, xin báo giá, ...)    +35
    + topic word     (phần mềm, crm, website, ...)           +15
    + a question     ("?")                                    +5
    + contact info   (phone / email in the text)              +5 each
    - seller phrase  (nhận làm, bên em cung cấp, ưu đãi, ...) -40

HIGH >= 70, MEDIUM >= 55, else LOW: a topic word plus a question (50) is not
enough on its own; it takes a buyer phrase. Every phrase is matched as whole
words, so "ib" no longer fires on "lib" or "dev" on "device".
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class ScoredLeadResult:
    phone_number: str
    email: str
    intent_score: int
    intent_level: str  # 'HIGH' | 'MEDIUM' | 'LOW'
    ai_reason: str = ""


PHONE_REGEX = re.compile(r"(?:\+84|0)[35789](?:[\s.-]?\d){8}\b")
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

BUYER_PHRASES = [
    "cần mua", "cần tìm", "cần thuê", "muốn thuê", "muốn mua", "đang tìm", "tìm đơn vị",
    "tìm bên", "tìm người", "ai biết", "ai có", "có ai", "xin giới thiệu", "xin review",
    # not bare "cho xin": "cho xin video nha" asks for a repost, not a purchase
    "cho xin giá", "cho xin báo giá", "cho xin review", "xin báo giá", "báo giá giúp",
    "giá bao nhiêu", "bao nhiêu tiền", "nhờ tư vấn", "cần tư vấn",
    # pre-purchase questions seen in real group posts
    "cho mình hỏi", "cho em hỏi", "có ổn không", "có ổn k", "nên mua", "nên dùng",
    "dự định mua", "đang dự định", "có dạy không", "học ở đâu", "khóa học nào",
    "recommend", "looking for", "need a", "anyone know",
    # learners
    "muốn học", "cần học", "đang học", "nên học", "học như thế nào", "học thế nào", "học từ đâu",
    "bắt đầu học", "bắt đầu từ đâu", "lộ trình học", "có lớp", "có khóa", "có khoá",
    "khóa học nào", "khoá học nào", "ai dạy", "xin tài liệu", "nâng cao tay nghề",
]
SELLER_PHRASES = [
    "nhận làm", "nhận thiết kế", "nhận code", "bên em cung cấp", "bên mình cung cấp",
    "chuyên cung cấp", "cung cấp dịch vụ", "dịch vụ trọn gói", "khuyến mãi", "giảm giá",
    "ưu đãi", "inbox em", "ib em", "liên hệ ngay", "đăng ký ngay", "mã giới thiệu",
    "link đăng ký", "hotline", "tuyển dụng", "we offer", "dm me",
]
TOPIC_WORDS = [
    "phần mềm", "software", "crm", "erp", "chatbot", "website", "web", "app", "ứng dụng",
    "automation", "tự động hoá", "tự động hóa", "ai agent", "lead",
    # AI tools worth learning
    "ai", "chatgpt", "claude", "gemini", "cursor", "copilot", "n8n", "prompt", "llm", "rag",
    "vibe coding", "agent", "mcp", "midjourney", "khóa học", "khoá học", "lộ trình",
]
VIETNAMESE_CHARS = set("ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉĩịọỏốồổỗộớờởỡợụủũứừửữựỳỵỷỹ")


# Forums like Voz are often typed without accents, so a few unambiguous words count too.
UNACCENTED_WORDS = re.compile(
    r"(?<!\w)(muon|hoc|khong|nao|dau|minh|toi|nen|cac|nhung|duoc|giup|khoa|lo trinh|"
    r"the nao|cho hoi|co ai|ai biet|em)(?!\w)")


def is_vietnamese(text: str) -> bool:
    """True when the text has Vietnamese-only letters, or unaccented Vietnamese words."""
    folded = text.casefold()
    return any(ch in VIETNAMESE_CHARS for ch in folded) or bool(UNACCENTED_WORDS.search(folded))


def _find(text: str, phrases: list[str]) -> str | None:
    for phrase in phrases:
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text):
            return phrase
    return None


def extract_contact_info(text: str) -> tuple[str, str]:
    phone = PHONE_REGEX.search(text)
    email = EMAIL_REGEX.search(text)
    return (phone.group(0).strip() if phone else "", email.group(0).strip() if email else "")


def score_lead_intent(text: str) -> ScoredLeadResult:
    phone, email = extract_contact_info(text)
    folded = text.casefold()
    score, reasons = 30, []

    if buyer := _find(folded, BUYER_PHRASES):
        score += 35
        reasons.append(f"Nhu cầu mua: '{buyer}'")
    if topic := _find(folded, TOPIC_WORDS):
        score += 15
        reasons.append(f"Chủ đề: '{topic}'")
    if "?" in text:
        score += 5
        reasons.append("Đặt câu hỏi")
    if phone:
        score += 5
        reasons.append("Có SĐT")
    if email:
        score += 5
        reasons.append("Có email")
    if seller := _find(folded, SELLER_PHRASES):
        score -= 40
        reasons.append(f"Có vẻ là người bán: '{seller}'")

    score = min(100, max(0, score))
    level = "HIGH" if score >= 70 else "MEDIUM" if score >= 55 else "LOW"
    return ScoredLeadResult(phone_number=phone, email=email, intent_score=score,
                            intent_level=level,
                            ai_reason=" · ".join(reasons) or "Không có tín hiệu mua rõ ràng")


# Starting keywords for every scan channel: Vietnamese people asking how to learn AI tools.
LEARNER_KEYWORDS = [
    "học AI", "học ChatGPT", "học Claude", "học n8n", "học vibe coding", "lộ trình học AI",
    "khóa học AI", "khoá học AI", "muốn học AI", "học prompt", "học AI agent", "nâng cao tay nghề AI",
]
