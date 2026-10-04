"""DETERMINISTIC EVAL — Facebook scan: parsing the live DOM shape, and scoring intent.

Live bugs this pins:
  - the scan profile was logged out; Facebook showed ~1 post and the job still
    reported "done, 0 leads" (login detection only knew English text)
  - keyword "AI" matched "hai"/"tại"/"mai" as substrings
  - the scorer rated seller ads ("inbox em", "liên hệ") as hot buyers
Records below mirror what READ_JS returned from a real group in Oct 2026.
"""

from tini.services.lead_scoring import score_lead_intent
from tini.services.scanners.facebook import (
    comment_id_from,
    leads_from_records,
    match_keyword,
    post_id_from,
)

GROUP = "https://www.facebook.com/groups/aiartworksvn"
POST_LINK = (GROUP + "/posts/4556523164560532/?__cft__[0]=AZhjUy&__tn__=%2CO%2CP-R")
COMMENT_LINK = (GROUP + "/posts/4556523164560532/?comment_id=4556529537893228&__cft__[0]=AZ&__tn__=R-R")
AUTHOR = GROUP + "/user/100012345678901/?__cft__[0]=AZ"


def _stats():
    return {"posts_observed": 0, "comments_observed": 0, "matched": 0, "missing_id": 0}


def test_post_and_comment_ids_come_from_real_permalinks():
    assert post_id_from([AUTHOR, COMMENT_LINK, POST_LINK]) == (
        "4556523164560532", GROUP + "/posts/4556523164560532/")
    assert comment_id_from([AUTHOR, COMMENT_LINK]) == "4556529537893228"


def test_keyword_matches_whole_words_only():
    assert match_keyword("Hai bạn ơi, tại sao mai mới có?", ["AI"]) is None
    assert match_keyword("Cần tìm dịch vụ AI agent", ["AI"]) == "AI"
    assert match_keyword("Bên mình cần CRM", ["phần mềm", "crm"]) == "crm"


def test_records_become_verified_leads_with_clean_urls():
    records = [{
        "author_name": "Hai Dao", "author_url": AUTHOR,
        "content": "Cần tìm bên làm chatbot AI cho shop, ai biết giới thiệu giúp? Xem thêm",
        "links": [AUTHOR, POST_LINK, COMMENT_LINK],
        "comments": [{"author_name": "Lan", "author_url": AUTHOR,
                      "content": "Mình cũng đang cần AI chatbot", "links": [COMMENT_LINK]}],
    }, {
        "author_name": "X", "author_url": "", "content": "AI post with no permalink",
        "links": [], "comments": [],
    }]
    stats = _stats()
    leads = leads_from_records(records, ["AI"], GROUP, stats)
    assert [lead.source_type for lead in leads] == ["POST", "COMMENT"]
    post, comment = leads
    assert post.external_post_id == "fb_post_4556523164560532"
    assert post.post_url == GROUP + "/posts/4556523164560532/"
    assert "__cft__" not in post.author_profile_url
    assert post.external_author_id == "100012345678901"
    assert not post.content_snippet.endswith("Xem thêm")
    assert comment.external_post_id == "fb_comment_4556529537893228"
    assert comment.raw_metadata["comment_url"].endswith("?comment_id=4556529537893228")
    assert stats == {"posts_observed": 2, "comments_observed": 1, "matched": 2, "missing_id": 1}


# Hand-labelled posts in the shape a Vietnamese tech/business group produces.
LABELLED = [
    ("Mọi người ơi cần tìm đơn vị làm phần mềm CRM cho công ty 20 người, ai biết giới thiệu giúp mình?", "buyer"),
    ("Cho xin báo giá làm website bán hàng với ạ, inbox mình 0903123456", "buyer"),
    ("Có ai đang dùng chatbot AI cho fanpage không, xin review với ạ?", "buyer"),
    ("Shop mình muốn thuê người làm app đặt lịch, giá bao nhiêu thì hợp lý?", "buyer"),
    ("Need a dev to build an automation for our sales lead pipeline, anyone know a good team?", "buyer"),
    ("Đang tìm phần mềm quản lý kho, bên nào làm tốt recommend giúp em", "buyer"),
    ("Bên em cung cấp phần mềm CRM trọn gói, ưu đãi 50% tháng này, inbox em để nhận demo", "seller"),
    ("Nhận làm website, landing page giá rẻ. Hotline 0987654321", "seller"),
    ("1 TỶ TOKEN MIỄN PHÍ từ Muse Spark của Meta! Đăng ký qua mã giới thiệu bên dưới", "seller"),
    ("Chuyên cung cấp dịch vụ chatbot AI cho doanh nghiệp, liên hệ ngay để được tư vấn", "seller"),
    ("Khuyến mãi khoá học AI agent, giảm giá 40% cho 100 bạn đầu tiên", "seller"),
    ("Tuyển dụng dev Python, gửi CV qua email hr@company.vn", "seller"),
    ("Chia sẻ bức tranh AI mình vừa vẽ bằng Midjourney, mọi người thấy sao", "other"),
    ("Hôm nay trời đẹp quá, đi cafe code dạo", "other"),
    # Paraphrased from a live group scan (Oct 2026), where the first scorer erred:
    ("Cho mình hỏi gói không giới hạn 30 ngày của tool này dùng có ổn không ạ? Mình đang dự định làm video", "buyer"),
    ("Dạ anh có dạy không ạ, em làm marketing, giờ công ty yêu cầu ứng dụng AI vào công việc", "buyer"),
    ("Bạn ơi cho xin video nha, mình sẽ ghi nguồn đầy đủ", "other"),
    ("Ảnh này mình tự làm bằng Claude, không dùng thêm phần mềm thiết kế nào", "other"),
    ("Mẹo dùng prompt để ảnh AI sắc nét hơn: thêm từ khoá 8k và lighting", "other"),
]


def _accuracy(scorer) -> float:
    """A buyer must score MEDIUM or HIGH; a seller or other post must score LOW."""
    hits = sum((scorer(text).intent_level != "LOW") == (label == "buyer") for text, label in LABELLED)
    return hits / len(LABELLED)


def test_scorer_separates_buyers_from_sellers():
    for text, label in LABELLED:
        level = score_lead_intent(text).intent_level
        if label == "buyer":
            assert level != "LOW", f"missed buyer: {text}"
        else:
            assert level == "LOW", f"{label} scored {level}: {text}"
    assert _accuracy(score_lead_intent) == 1.0
