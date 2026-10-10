"""DETERMINISTIC EVAL — public-feed lead sources (RSS, Hacker News, GitHub issues)."""

import json
import urllib.error
from datetime import datetime, timezone

from tini import db
from tini.services.scanners import feeds, worker

RSS = b"""<?xml version="1.0"?><rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>
<item><title>Nen hoc lo trinh nao de lam lap trinh vien?</title><link>https://voz.vn/t/a.1/</link>
 <guid>voz-a1</guid><dc:creator>minh</dc:creator><pubDate>Sun, 04 Oct 2026 10:31:42 +0000</pubDate>
 <description><![CDATA[<p>Em muon tim <b>khoa hoc</b> tot</p>]]></description></item>
<item><title>Ban xe may cu</title><link>https://voz.vn/t/b.2/</link><guid>voz-b2</guid></item>
</channel></rss>"""

RSS_VI = "Cần tìm khóa học automation, ai có kinh nghiệm cho mình hỏi".encode()
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Looking for a CRM</title>
<link rel="alternate" href="https://example.com/p/1"/><id>tag:1</id><updated>2026-10-04T08:00:00Z</updated>
<author><name>An</name></author><summary>need a crm for 10 people</summary></entry></feed>"""


def fake(routes):
    def fetch(url, headers):
        key = next((k for k in routes if k in url), None)
        if key is None:
            raise urllib.error.URLError("no route")
        value = routes[key]
        if isinstance(value, Exception):
            raise value
        return value
    return fetch


def test_rss_filters_by_whole_keyword_and_parses_fields():
    scanner = feeds.RssScanner(fake({"voz.vn": RSS}))
    leads = scanner.scan_channel(["khoa hoc"], ["https://voz.vn/f/x/index.rss"], limit=10)
    assert [l.external_post_id for l in leads] == ["voz-a1"]
    lead = leads[0]
    assert (lead.author_name, lead.post_url) == ("minh", "https://voz.vn/t/a.1/")
    assert "Em muon tim khoa hoc tot" in lead.content_snippet and "<" not in lead.content_snippet
    assert lead.posted_at == datetime(2026, 10, 4, 10, 31, 42, tzinfo=timezone.utc)
    assert lead.raw_metadata["source_verified"] is True and lead.channel_id == "rss"


def test_rss_matches_vietnamese_with_diacritics_and_never_inside_a_word():
    body = b"<rss><channel><item><title>x</title><guid>g</guid><description>" + RSS_VI + b"</description></item></channel></rss>"
    scanner = feeds.RssScanner(fake({"a.vn": body}))
    assert len(scanner.scan_channel(["khóa học"], ["https://a.vn/rss"])) == 1
    assert scanner.scan_channel(["khóa"], ["https://a.vn/rss"]) != []          # whole word "khóa"
    assert scanner.scan_channel(["khoa"], ["https://a.vn/rss"]) == []          # no accent folding, no half-words
    assert scanner.scan_channel(["học"], ["https://a.vn/rss"]) != []


def test_alert_feeds_are_kept_whole_and_atom_is_read():
    scanner = feeds.RssScanner(fake({"f5bot.com": ATOM}))
    leads = scanner.scan_channel(["unrelated"], ["https://f5bot.com/rss?key=1"], limit=5)
    assert [(l.author_name, l.content_snippet) for l in leads] == [("An", "Looking for a CRM\nneed a crm for 10 people")]
    assert leads[0].post_url == "https://example.com/p/1"


def test_title_only_feed_is_flagged_and_one_dead_feed_does_not_hide_the_others():
    scanner = feeds.RssScanner(fake({"good.vn": RSS, "bad.vn": urllib.error.HTTPError("u", 503, "x", {}, None),
                                     "junk.vn": b"<html>not a feed"}))
    leads = scanner.scan_channel(["xe may"], ["https://bad.vn/r", "https://junk.vn/r", "https://good.vn/r"])
    assert [l.external_post_id for l in leads] == ["voz-b2"]
    assert leads[0].raw_metadata["title_only"] is True
    assert any("chỉ có tiêu đề" in d for d in scanner.last_scan_diagnostics)
    assert any("HTTP 503" in e for e in scanner.last_errors) and any("không phải RSS" in e for e in scanner.last_errors)


def test_rss_without_sources_says_so_and_limit_is_respected():
    scanner = feeds.RssScanner(fake({}))
    assert scanner.scan_channel(["x"], []) == [] and "Chưa có nguồn" in scanner.last_errors[0]
    many = b"<rss><channel>" + b"".join(b"<item><title>crm %d</title><guid>g%d</guid></item>" % (i, i) for i in range(9)) + b"</channel></rss>"
    assert len(feeds.RssScanner(fake({"m.vn": many})).scan_channel(["crm"], ["https://m.vn/r"], limit=4)) == 4


HN = json.dumps({"hits": [
    {"objectID": "1", "title": "Ask HN: best CRM for a 5 person team?", "story_text": "<p>Need <i>advice</i></p>",
     "author": "ann", "created_at": "2026-10-04T08:00:00Z", "_tags": ["story"]},
    {"objectID": "2", "story_title": "Show HN: n8n clone", "comment_text": "we want to <b>switch</b> from zapier",
     "author": "bob", "story_id": 9, "created_at": "2026-10-04T09:00:00Z", "_tags": ["comment"]},
]}).encode()


def test_hacker_news_stories_comments_dedupe_and_lookback():
    seen_urls = []

    def fetch(url, headers):
        seen_urls.append(url)
        return HN
    scanner = feeds.HackerNewsScanner(fetch)
    leads = scanner.scan_channel(["crm", "zapier"], [], limit=10)
    assert [l.external_post_id for l in leads] == ["2", "1"]            # same hits for both keywords: once each, newest first
    comment, story = leads                                               # newest first
    assert story.post_url == "https://news.ycombinator.com/item?id=1" and "Need advice" in story.content_snippet
    assert comment.source_type == "COMMENT" and comment.parent_post_id == "9"
    assert comment.content_snippet == "Show HN: n8n clone: we want to switch from zapier"
    assert "created_at_i%3E" in seen_urls[0] and "search_by_date" in seen_urls[0]
    assert "query=%22crm%22" in seen_urls[0]                            # phrase match, not loose words


def test_a_busy_first_keyword_does_not_starve_the_others():
    def fetch(url, headers):
        word = "alpha" if "alpha" in url else "beta"
        asked = int(url.split("hitsPerPage=")[1].split("&")[0])        # the real API honours this
        n = min(asked, 30 if word == "alpha" else 3)
        return json.dumps({"hits": [{"objectID": f"{word}{i}", "title": word, "author": "a", "_tags": ["story"],
                                     "created_at": f"2026-10-0{1 + (i % 4)}T00:00:00Z"} for i in range(n)]}).encode()
    leads = feeds.HackerNewsScanner(fetch).scan_channel(["alpha", "beta"], [], limit=10)
    assert sum(l.external_post_id.startswith("alpha") for l in leads) == 5     # half the quota, not all of it
    assert sum(l.external_post_id.startswith("beta") for l in leads) == 3
    assert [l.posted_at for l in leads] == sorted((l.posted_at for l in leads), reverse=True)
    assert feeds._share(30, 4) == 8 and feeds._share(30, 1) == 30 and feeds._share(3, 5) == 5


GH = json.dumps({"items": [
    {"id": 11, "title": "Need CRM integration", "body": "We are looking for a crm connector", "html_url": "https://github.com/o/r/issues/1",
     "user": {"login": "dev1", "html_url": "https://github.com/dev1", "type": "User"},
     "repository_url": "https://api.github.com/repos/o/r", "created_at": "2026-10-03T08:00:00Z"},
    {"id": 12, "title": "bump deps", "body": "", "user": {"login": "dependabot", "type": "Bot"}},
]}).encode()


def test_github_issues_skip_bots_and_send_token_only_when_set(monkeypatch):
    sent = {}

    def fetch(url, headers):
        sent.update(headers)
        return GH
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    leads = feeds.GitHubScanner(fetch).scan_channel(["crm"], [], limit=5)
    assert [(l.external_post_id, l.author_name, l.raw_metadata["repo"]) for l in leads] == [("gh-11", "dev1", "o/r")]
    assert sent["Authorization"] == "Bearer tok"
    monkeypatch.delenv("GITHUB_TOKEN")
    sent.clear()
    feeds.GitHubScanner(fetch).scan_channel(["crm"], [], limit=5)
    assert "Authorization" not in sent


def test_github_rate_limit_explains_the_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    scanner = feeds.GitHubScanner(fake({"github.com": urllib.error.HTTPError("u", 403, "rate", {}, None)}))
    assert scanner.scan_channel(["crm", "n8n"], []) == []
    assert any("GITHUB_TOKEN" in e for e in scanner.last_errors)


def test_channels_are_seeded_registered_and_run_through_the_worker(tmp_path, monkeypatch):
    conn = db.connect(tmp_path)
    rows = {r["id"]: r for r in conn.execute("SELECT * FROM social_channels")}
    assert {"rss", "hn", "github"} <= set(rows)
    assert "voz.vn/f/lap-trinh-cntt.91" in rows["rss"]["target_sources"] and "reddit.com/r/n8n/new.rss" in rows["rss"]["target_sources"]
    assert json.loads(rows["hn"]["target_keywords"])
    assert {"rss", "hn", "github"} <= set(worker.SCANNER_REGISTRY)

    conn.execute("UPDATE social_channels SET target_keywords = ?, target_sources = ? WHERE id = 'rss'",
                 (json.dumps(["khoa hoc"]), json.dumps(["https://voz.vn/f/x/index.rss"])))
    job = conn.execute("INSERT INTO scan_jobs (channel_id, trigger_type, status) VALUES ('rss','MANUAL','RUNNING')").lastrowid
    conn.commit()
    monkeypatch.setitem(worker.SCANNER_REGISTRY, "rss", lambda: feeds.RssScanner(fake({"voz.vn": RSS})))
    monkeypatch.delenv("TINI_LEAD_SCORING", raising=False)
    assert worker.process_scan_job(conn, job, "rss", limit=10) == 1
    lead = conn.execute("SELECT * FROM social_leads WHERE channel_id = 'rss'").fetchone()
    assert (lead["external_post_id"], lead["author_name"], lead["status"], lead["is_demo"]) == ("voz-a1", "minh", "NEW", 0)
    assert lead["ai_reason"] and lead["intent_level"] in ("HIGH", "MEDIUM", "LOW")
    assert worker.process_scan_job(conn, conn.execute("INSERT INTO scan_jobs (channel_id, trigger_type, status) "
                                   "VALUES ('rss','MANUAL','RUNNING')").lastrowid, "rss", limit=10) == 0   # re-scan: deduped


def test_reddit_is_paced_and_a_429_is_waited_out_then_retried():
    now = [0.0]
    naps = []

    def sleep(seconds):
        naps.append(round(seconds))
        now[0] += seconds
    calls = {"n": 0}

    def fetch(url, headers):
        calls["n"] += 1
        if calls["n"] == 2:                                         # the second request is throttled once
            raise urllib.error.HTTPError(url, 429, "slow down", {}, None)
        return ATOM
    scanner = feeds.RssScanner(fetch, sleep=sleep, clock=lambda: now[0])
    leads = scanner.scan_channel([], ["https://www.reddit.com/r/a/new.rss", "https://www.reddit.com/r/b/new.rss"])
    assert len(leads) == 2 and calls["n"] == 3 and scanner.last_errors == []
    assert naps == [30, 60]                                         # 30s gap before the 2nd feed, 60s after the 429
    other = feeds.RssScanner(fetch, sleep=sleep, clock=lambda: now[0])
    naps.clear()
    other.scan_channel([], ["https://voz.vn/a.rss", "https://voz.vn/b.rss"])
    assert naps == []                                               # no pacing for hosts that do not need it


def test_a_persistent_429_is_reported_after_one_retry_and_retry_after_is_honoured():
    naps = []

    def fetch(url, headers):
        raise urllib.error.HTTPError(url, 429, "x", {"Retry-After": "7"}, None)
    scanner = feeds.RssScanner(fetch, sleep=naps.append, clock=lambda: 1000.0)
    assert scanner.scan_channel([], ["https://www.reddit.com/r/a/new.rss"]) == []
    assert naps == [7.0] and scanner.last_errors == ["www.reddit.com: HTTP 429"]


def test_google_alerts_links_are_unwrapped_and_the_feed_is_kept_whole():
    alert = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>CRM cho doanh nghiep</title>'
             b'<link href="https://www.google.com/url?rct=j&amp;sa=t&amp;url=https://example.vn/crm&amp;ct=ga"/>'
             b'<id>tag:google.com,2013:alerts:1</id><updated>2026-10-04T08:00:00Z</updated></entry></feed>')
    scanner = feeds.RssScanner(fake({"google.com": alert}))
    leads = scanner.scan_channel(["unrelated"], ["https://www.google.com/alerts/feeds/123/456"])
    assert [l.post_url for l in leads] == ["https://example.vn/crm"]
    assert feeds.real_link("https://example.com/x") == "https://example.com/x"


def test_reddit_requests_use_a_descriptive_agent(monkeypatch):
    seen = {}

    class Reply:
        def read(self):
            return b""
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
    monkeypatch.setattr(feeds.urllib.request, "urlopen", lambda req, timeout=0: seen.setdefault("ua", req.get_header("User-agent")) and Reply())
    feeds.http_get("https://www.reddit.com/r/n8n/new.rss")
    assert seen["ua"].startswith("python:tini-agent")


def test_the_live_feed_shows_every_record_before_any_verdict(tmp_path, monkeypatch):
    """#crm/scan draws a card per record as it is found, then marks each one once scored."""
    conn = db.connect(tmp_path)
    conn.execute("UPDATE social_channels SET target_keywords = ?, target_sources = ? WHERE id = 'rss'",
                 (json.dumps(["khoa hoc"]), json.dumps(["https://voz.vn/f/x/index.rss"])))
    job = conn.execute("INSERT INTO scan_jobs (channel_id, trigger_type, status) VALUES ('rss','MANUAL','RUNNING')").lastrowid
    conn.commit()
    monkeypatch.setitem(worker.SCANNER_REGISTRY, "rss", lambda: feeds.RssScanner(fake({"voz.vn": RSS})))
    monkeypatch.delenv("TINI_LEAD_SCORING", raising=False)
    snapshots = []
    worker.process_scan_job(conn, job, "rss", limit=10, publish=lambda items: snapshots.append([dict(i) for i in items]))
    assert snapshots[0][0]["state"] == "found" and snapshots[0][0]["author"] == "minh"
    found_phase = [s for s in snapshots if all(i["state"] == "found" for i in s)]
    assert len(found_phase[-1]) == len(snapshots[-1]), "all records appear before scoring starts"
    final = snapshots[-1][0]
    assert final["state"] == ("qualified" if final["level"] == "HIGH" else "rejected") and "score" in final
