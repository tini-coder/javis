"""Public-feed lead sources: RSS/Atom, Hacker News and GitHub issues.

Unlike the browser scanners these read documented, public endpoints with plain HTTP, so
they need no login, no Playwright and cannot get an account banned. Each one returns
RawLead objects and the existing worker does the rest (dedupe, intent scoring, storage).

    rss     any RSS/Atom feed: a keyword-alert feed (Google Alerts, F5Bot, Syften), a forum
            (Voz), a blog or a subreddit (reddit.com/r/<name>/new.rss, paced and retried because
            Reddit throttles anonymous RSS).
            Feeds from f5bot.com and syften.com are already filtered by their keywords, so
            every item is kept; other feeds are filtered by the channel's keywords.
    hn      Hacker News stories and comments through the Algolia search API (no key).
    github  open GitHub issues through the search API (GITHUB_TOKEN raises the rate limit).

A source that fails is recorded in `last_errors` (the job ends PARTIAL) rather than raised,
so one dead feed never hides the others. Nothing here ever invents a lead.
"""

from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Iterable, List

from tini.services.scanners.base import BaseSocialScanner, RawLead

UA = "Mozilla/5.0 (compatible; tini-agent; +https://github.com/tini-coder/tini-agent)"
# Reddit asks API-style clients for a descriptive agent and throttles anonymous RSS hard: it
# answered ~2 requests, then 429, then recovered after a pause (measured 2026-10-04).
REDDIT_UA = "python:tini-agent:v0.1 (personal lead research; github.com/tini-coder/tini-agent)"
HOST_GAP = {"reddit.com": 30.0}     # minimum seconds between requests to a host
RETRY_AFTER_429 = 60.0              # wait this long (or the server's Retry-After) before the one retry
SNIPPET_CHARS = 600
PREFILTERED_HOSTS = ("f5bot.com", "syften.com")   # alert feeds: the keywords were applied upstream
PREFILTERED_PATHS = ("/alerts/feeds/",)           # Google Alerts: google.com/alerts/feeds/<id>/<id>

Fetch = Callable[[str, dict], bytes]


def http_get(url: str, headers: dict | None = None, timeout: int = 20) -> bytes:
    agent = REDDIT_UA if "reddit.com" in urllib.parse.urlparse(url).netloc else UA
    request = urllib.request.Request(url, headers={"User-Agent": agent, **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def plain(markup: str | None) -> str:
    """HTML or markdown-ish text as one tidy line of plain text."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", markup or ""))
    return re.sub(r"\s+", " ", text).strip()


def first_keyword(text: str, keywords: Iterable[str]) -> str | None:
    """The first keyword found as a whole word (Unicode-aware, so Vietnamese works)."""
    folded = text.casefold()
    for keyword in keywords:
        key = keyword.strip().casefold()
        if key and re.search(rf"(?<!\w){re.escape(key)}(?!\w)", folded):
            return keyword
    return None


def real_link(link: str) -> str:
    """Google Alerts wraps each link as google.com/url?...&url=<page>; store the page itself."""
    parts = urllib.parse.urlparse(link)
    if parts.netloc.endswith("google.com") and parts.path == "/url":
        target = urllib.parse.parse_qs(parts.query).get("url", [""])[0]
        return target or link
    return link


def _when(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)            # RSS: RFC 822
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))   # Atom / JSON: ISO 8601
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _share(limit: int, keywords: int) -> int:
    """Hits to ask for per keyword, so a busy first keyword cannot starve the rest."""
    return min(100, max(5, -(-max(limit, 1) // max(keywords, 1))))


def _newest(leads: Iterable[RawLead], limit: int) -> list[RawLead]:
    epoch = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(leads, key=lambda l: l.posted_at or epoch, reverse=True)[:limit]


class _FeedScanner(BaseSocialScanner):
    def __init__(self, channel_id: str, fetch: Fetch | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        super().__init__(channel_id)
        self._fetch = fetch or (lambda url, headers: http_get(url, headers))
        self._sleep, self._clock = sleep, clock
        self._last_hit: dict[str, float] = {}
        self.last_errors: list[str] = []
        self.last_scan_diagnostics: list[str] = []

    def _get(self, url: str, headers: dict | None = None) -> bytes | None:
        """One request, paced per host; a 429 is waited out and retried once."""
        host = urllib.parse.urlparse(url).netloc or url
        gap = next((g for h, g in HOST_GAP.items() if host.endswith(h)), 0.0)
        for attempt in (0, 1):
            wait = self._last_hit.get(host, float("-inf")) + gap - self._clock()
            if wait > 0:
                self.progress(f"{host}: đợi {int(wait) + 1}s để không bị giới hạn tốc độ")
                self._sleep(wait)
            self._last_hit[host] = self._clock()
            try:
                return self._fetch(url, headers or {})
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempt == 0:
                    try:
                        pause = float((exc.headers or {}).get("Retry-After") or RETRY_AFTER_429)
                    except (TypeError, ValueError):
                        pause = RETRY_AFTER_429
                    self.progress(f"{host}: bị giới hạn tốc độ (429), đợi {int(pause)}s rồi thử lại")
                    self._sleep(min(pause, 300.0))
                    self._last_hit.pop(host, None)     # the pause already covers the pacing gap
                    continue
                self.last_errors.append(f"{host}: HTTP {exc.code}")
                return None
            except (OSError, ValueError) as exc:
                self.last_errors.append(f"{host}: {exc}")
                return None
        return None


class RssScanner(_FeedScanner):
    def __init__(self, fetch: Fetch | None = None, **kw):
        super().__init__("rss", fetch, **kw)

    def scan_channel(self, keywords: List[str], source_urls: List[str], limit: int = 50) -> List[RawLead]:
        self.last_errors, self.last_scan_diagnostics = [], []
        if not source_urls:
            self.last_errors.append("Chưa có nguồn RSS: thêm URL feed vào mục Nguồn của kênh")
            return []
        leads: list[RawLead] = []
        for url in source_urls:
            body = self._get(url)
            if body is None:
                continue
            host = urllib.parse.urlparse(url).netloc
            try:
                items = self._parse(body)
            except ET.ParseError:
                self.last_errors.append(f"{host}: không phải RSS/Atom hợp lệ")
                continue
            prefiltered = (any(host.endswith(h) for h in PREFILTERED_HOSTS)
                           or any(p in url for p in PREFILTERED_PATHS))
            kept = title_only = 0
            for item in items:
                text = f"{item['title']}\n{item['body']}".strip()
                if not prefiltered and keywords and not first_keyword(text, keywords):
                    continue
                kept += 1
                title_only += not item["body"]
                leads.append(RawLead(
                    channel_id="rss", external_post_id=item["id"], external_author_id=item["author"],
                    author_name=item["author"] or host, author_profile_url="", post_url=item["link"],
                    content_snippet=text[:SNIPPET_CHARS], posted_at=item["when"],
                    raw_metadata={"source_verified": True, "feed": url, "host": host,
                                  "title_only": not item["body"]}))
            note = f"{host}: đọc {len(items)} mục, {kept} khớp"
            if kept and title_only == kept:
                note += " (feed chỉ có tiêu đề, điểm ý định kém tin cậy)"
            self.last_scan_diagnostics.append(note)
            if len(leads) >= limit:
                break
        return leads[:limit]

    @staticmethod
    def _parse(body: bytes) -> list[dict]:
        root = ET.fromstring(body)
        out = []
        for node in root.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag not in ("item", "entry"):
                continue
            kid = {c.tag.rsplit("}", 1)[-1]: c for c in node}
            link = real_link((kid["link"].get("href") or kid["link"].text or "").strip()) if "link" in kid else ""
            author = ""
            if "creator" in kid:
                author = (kid["creator"].text or "").strip()
            elif "author" in kid:
                inner = {c.tag.rsplit("}", 1)[-1]: c for c in kid["author"]}
                author = (inner["name"].text if "name" in inner else kid["author"].text or "").strip()
            body_node = next((kid[k] for k in ("encoded", "content", "description", "summary") if k in kid), None)
            title = plain(kid["title"].text) if "title" in kid else ""
            ident = ((kid["guid"].text if "guid" in kid else None)
                     or (kid["id"].text if "id" in kid else None) or link or title).strip()
            when = next((_when(kid[k].text) for k in ("pubDate", "published", "updated", "date") if k in kid), None)
            out.append({"id": ident, "title": title, "link": link, "author": author, "when": when,
                        "body": plain(body_node.text) if body_node is not None else ""})
        return out


class HackerNewsScanner(_FeedScanner):
    api = "https://hn.algolia.com/api/v1/search_by_date"
    lookback_days = 7

    def __init__(self, fetch: Fetch | None = None, **kw):
        super().__init__("hn", fetch, **kw)

    def scan_channel(self, keywords: List[str], source_urls: List[str], limit: int = 50) -> List[RawLead]:
        self.last_errors, self.last_scan_diagnostics = [], []
        since = int((datetime.now(timezone.utc) - timedelta(days=self.lookback_days)).timestamp())
        seen: dict[str, RawLead] = {}
        share = _share(limit, len(keywords))
        for keyword in keywords:
            # Quoted: Algolia matches loosely otherwise ("n8n alternative" returned unrelated posts).
            query = urllib.parse.urlencode({"query": f'"{keyword}"', "tags": "(story,comment)",
                                            "hitsPerPage": share,
                                            "numericFilters": f"created_at_i>{since}"})
            body = self._get(f"{self.api}?{query}")
            if body is None:
                continue
            try:
                hits = json.loads(body).get("hits", [])
            except (ValueError, AttributeError):
                self.last_errors.append("hn.algolia.com: phản hồi không phải JSON")
                continue
            for hit in hits:
                ident = str(hit.get("objectID") or "")
                if not ident or ident in seen:
                    continue
                is_comment = "comment" in (hit.get("_tags") or [])
                title = hit.get("title") or hit.get("story_title") or ""
                text = plain(hit.get("comment_text") if is_comment else hit.get("story_text"))
                snippet = f"{title}: {text}".strip(": ") if is_comment else f"{title}\n{text}".strip()
                author = hit.get("author") or ""
                seen[ident] = RawLead(
                    channel_id="hn", external_post_id=ident, external_author_id=author, author_name=author,
                    author_profile_url=f"https://news.ycombinator.com/user?id={author}" if author else "",
                    post_url=f"https://news.ycombinator.com/item?id={ident}",
                    content_snippet=snippet[:SNIPPET_CHARS], posted_at=_when(hit.get("created_at")),
                    source_type="COMMENT" if is_comment else "POST",
                    parent_post_id=str(hit.get("story_id") or ""),
                    raw_metadata={"source_verified": True, "keyword": keyword})
            self.last_scan_diagnostics.append(f"hn: '{keyword}' {len(hits)} kết quả")
        return _newest(seen.values(), limit)


class GitHubScanner(_FeedScanner):
    api = "https://api.github.com/search/issues"
    lookback_days = 14

    def __init__(self, fetch: Fetch | None = None, **kw):
        super().__init__("github", fetch, **kw)

    def scan_channel(self, keywords: List[str], source_urls: List[str], limit: int = 50) -> List[RawLead]:
        self.last_errors, self.last_scan_diagnostics = [], []
        token = os.getenv("GITHUB_TOKEN", "").strip()
        headers = {"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {token}"} if token else {})}
        since = (datetime.now(timezone.utc) - timedelta(days=self.lookback_days)).strftime("%Y-%m-%d")
        seen: dict[str, RawLead] = {}
        share = _share(limit, len(keywords))
        for keyword in keywords:
            query = urllib.parse.urlencode({"q": f'"{keyword}" is:issue is:open created:>{since}',
                                            "sort": "created", "order": "desc", "per_page": share})
            body = self._get(f"{self.api}?{query}", headers)
            if body is None:
                if any("HTTP 403" in e or "HTTP 429" in e for e in self.last_errors) and not token:
                    self.last_errors.append("GitHub giới hạn tần suất: đặt GITHUB_TOKEN để tăng hạn mức")
                    break
                continue
            try:
                items = json.loads(body).get("items", [])
            except (ValueError, AttributeError):
                self.last_errors.append("api.github.com: phản hồi không phải JSON")
                continue
            for issue in items:
                user = issue.get("user") or {}
                ident = f"gh-{issue.get('id')}"
                if not issue.get("id") or ident in seen or user.get("type") == "Bot":
                    continue
                text = f"{issue.get('title') or ''}\n{plain(issue.get('body'))}".strip()
                seen[ident] = RawLead(
                    channel_id="github", external_post_id=ident, external_author_id=user.get("login") or "",
                    author_name=user.get("login") or "", author_profile_url=user.get("html_url") or "",
                    post_url=issue.get("html_url") or "", content_snippet=text[:SNIPPET_CHARS],
                    posted_at=_when(issue.get("created_at")),
                    raw_metadata={"source_verified": True, "keyword": keyword,
                                  "repo": (issue.get("repository_url") or "").rsplit("/repos/", 1)[-1]})
            self.last_scan_diagnostics.append(f"github: '{keyword}' {len(items)} issue")
        return _newest(seen.values(), limit)
