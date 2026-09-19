"""Facebook scanner adapter implementation powered by Crawlee + Playwright."""

from __future__ import annotations

import asyncio
import logging
import os
import random
import re
from datetime import datetime
from typing import List, Optional

from tini.services.scanners.base import BaseSocialScanner, RawLead

logger = logging.getLogger(__name__)


def normalize_facebook_post(
    record: dict, keywords: list[str], group_url: str,
) -> RawLead | None:
    """Normalize an observed Group post only when it has stable source evidence."""
    post_id = str(record.get("post_id") or "").strip()
    content = str(record.get("content") or "").strip()
    post_url = str(record.get("post_url") or "").strip()
    if not post_id or not content or not post_url:
        return None
    folded = content.casefold()
    matched = next((keyword for keyword in keywords if keyword.casefold() in folded), None)
    if keywords and matched is None:
        return None
    return RawLead(
        channel_id="facebook",
        external_post_id=f"fb_post_{post_id}",
        external_author_id=str(record.get("author_id") or "").strip(),
        author_name=str(record.get("author_name") or "").strip(),
        author_profile_url=str(record.get("author_url") or "").strip(),
        content_snippet=content[:500],
        source_type="POST",
        post_url=post_url,
        raw_metadata={
            "source_verified": True,
            "post_id": post_id,
            "group_url": group_url,
            "matched_keyword": matched or "",
            "retrieved_at": datetime.now().isoformat(timespec="seconds"),
        },
    )


def normalize_facebook_comment(
    record: dict, keywords: list[str], group_url: str,
) -> RawLead | None:
    """Normalize only an observed comment with real source identity/evidence."""
    comment_id = str(record.get("comment_id") or "").strip()
    content = str(record.get("content") or "").strip()
    comment_url = str(record.get("comment_url") or "").strip()
    post_url = str(record.get("post_url") or "").strip()
    if not comment_id or not content or not (comment_url or post_url):
        return None
    folded = content.casefold()
    matched = next((keyword for keyword in keywords if keyword.casefold() in folded), None)
    if keywords and matched is None:
        return None
    return RawLead(
        channel_id="facebook",
        external_post_id=f"fb_comment_{comment_id}",
        external_author_id=str(record.get("author_id") or "").strip(),
        author_name=str(record.get("author_name") or "").strip(),
        author_profile_url=str(record.get("author_url") or "").strip(),
        content_snippet=content[:500],
        source_type="COMMENT",
        parent_post_id=str(record.get("post_id") or "").strip(),
        post_url=post_url,
        raw_metadata={
            "source_verified": True,
            "comment_id": comment_id,
            "post_id": str(record.get("post_id") or "").strip(),
            "group_url": group_url,
            "comment_url": comment_url,
            "matched_keyword": matched or "",
            "retrieved_at": datetime.now().isoformat(timespec="seconds"),
        },
    )

# Attempt importing Crawlee PlaywrightCrawler
try:
    from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext
    CRAWLEE_AVAILABLE = True
except ImportError:
    CRAWLEE_AVAILABLE = False
    PlaywrightCrawler = None  # type: ignore
    PlaywrightCrawlingContext = None  # type: ignore


class FacebookScanner(BaseSocialScanner):
    """Scanner adapter for Facebook Groups, Pages, and Post search using Crawlee + Playwright."""

    def __init__(self, headless: bool = True, user_data_dir: str | None = None):
        super().__init__(channel_id="facebook")
        self.headless = headless
        self.user_data_dir = user_data_dir or os.getenv(
            "TINI_FACEBOOK_USER_DATA_DIR", ".tini/facebook-profile"
        )
        self.last_errors: list[str] = []
        self.last_scan_diagnostics: list[str] = []

    def scan_channel(
        self,
        keywords: List[str],
        source_urls: List[str],
        limit: int = 50,
    ) -> List[RawLead]:
        """Execute Crawlee + Playwright crawl pipeline with strict error reporting (No hardcoded fallback)."""
        if not CRAWLEE_AVAILABLE:
            raise RuntimeError("Thư viện Crawlee chưa được cài đặt trong môi trường Python.")

        self.last_errors = []
        self.last_scan_diagnostics = []
        try:
            leads = asyncio.run(self._async_crawlee_scan(keywords, source_urls, limit))
            return leads
        except Exception as e:
            logger.error(f"Crawlee Playwright scan failed: {e}")
            raise RuntimeError(f"Lỗi khi cào dữ liệu Facebook với Crawlee/Playwright: {e}")

    async def _async_crawlee_scan(
        self,
        keywords: List[str],
        source_urls: List[str],
        limit: int = 50,
    ) -> List[RawLead]:
        """Asynchronous Crawlee Playwright crawler loop with request queue and retry handling."""
        scraped_leads: List[RawLead] = []

        target_urls = source_urls or [
            f"https://www.facebook.com/search/posts/?q={kw}" for kw in (keywords or ["software"])
        ]
        group_scan = any("/groups/" in url for url in target_urls)
        group_stats = {
            "posts_observed": 0,
            "comments_observed": 0,
            "posts_matched": 0,
            "comments_matched": 0,
            "missing_source_id": 0,
        }

        crawler = PlaywrightCrawler(
            max_requests_per_crawl=limit,
            max_request_retries=3,
            headless=self.headless,
            user_data_dir=self.user_data_dir,
        )

        @crawler.router.default_handler
        async def request_handler(context: PlaywrightCrawlingContext) -> None:
            page = context.page
            await page.wait_for_selector('body', timeout=10000)
            body_text = (await page.locator("body").inner_text()).casefold()
            blocked_markers = (
                "log in to facebook",
                "you must log in",
                "captcha",
                "temporarily blocked",
                "you can't access this page",
            )
            if any(marker in body_text for marker in blocked_markers):
                raise RuntimeError("Facebook session/login wall/CAPTCHA blocked this source")

            if group_scan:
                try:
                    await page.wait_for_selector("div[role='article']", timeout=10_000)
                except Exception:
                    self.last_errors.append(
                        "Facebook Group không tải được bài viết công khai; hãy kiểm tra phiên đăng nhập hoặc quyền truy cập nhóm."
                    )
                    self.last_scan_diagnostics.append("Facebook Group: observed posts=0, comments=0")
                    return

                stagnant_rounds = 0
                previous_count = 0
                for _ in range(4):
                    current_count = await page.locator("div[role='article']").count()
                    if current_count >= limit or current_count == previous_count:
                        stagnant_rounds += 1
                    else:
                        stagnant_rounds = 0
                    if stagnant_rounds >= 2:
                        break
                    previous_count = current_count
                    await page.mouse.wheel(0, 1_200)
                    await page.wait_for_timeout(750)

                post_elements = await page.query_selector_all("div[role='article']")
                group_stats["posts_observed"] = len(post_elements)
                seen_ids: set[str] = set()
                for post in post_elements:
                    post_id = await post.get_attribute("data-post-id") or await post.get_attribute("data-id") or ""
                    post_url = ""
                    post_links = await post.query_selector_all("a[href]")
                    for link in post_links:
                        href = await link.get_attribute("href") or ""
                        if "/posts/" in href or "/permalink/" in href or "story_fbid=" in href:
                            post_url = href if href.startswith("http") else f"https://www.facebook.com{href}"
                            break
                    if not post_id:
                        match = re.search(r"/(?:posts|permalink)/(\d+)|story_fbid=(\d+)", post_url)
                        post_id = next((value for value in match.groups() if value), "") if match else ""
                    author_element = await post.query_selector("[data-author-name], strong, h2")
                    post_content_element = await post.query_selector(
                        '[data-ad-comet-preview="message"], [data-testid="post_message"]'
                    )
                    post_content = (
                        await post_content_element.inner_text()
                        if post_content_element else await post.inner_text()
                    ).strip()
                    post_matches = any(keyword.casefold() in post_content.casefold() for keyword in keywords)
                    if post_matches:
                        group_stats["posts_matched"] += 1
                        if not post_id or not post_url:
                            group_stats["missing_source_id"] += 1
                    post_lead = normalize_facebook_post({
                        "post_id": post_id,
                        "author_id": await post.get_attribute("data-author-id") or "",
                        "author_name": (await author_element.inner_text()).strip() if author_element else "",
                        "content": post_content,
                        "post_url": post_url,
                    }, keywords, context.request.url)
                    if post_lead and post_lead.external_post_id not in seen_ids and len(scraped_leads) < limit:
                        scraped_leads.append(post_lead)
                        seen_ids.add(post_lead.external_post_id)

                    comment_elements = await post.query_selector_all("[data-comment-id], [data-testid*='comment']")
                    for comment in comment_elements:
                        group_stats["comments_observed"] += 1
                        comment_id = await comment.get_attribute("data-comment-id") or await comment.get_attribute("data-id") or ""
                        comment_url = ""
                        comment_links = await comment.query_selector_all("a[href]")
                        for link in comment_links:
                            href = await link.get_attribute("href") or ""
                            if "comment_id=" in href or "/comment/" in href:
                                comment_url = href if href.startswith("http") else f"https://www.facebook.com{href}"
                                break
                        if not comment_id:
                            match = re.search(r"comment_id=([^&]+)|/comment/(\d+)", comment_url)
                            comment_id = next((value for value in match.groups() if value), "") if match else ""
                        if comment_id and not comment_url and post_url:
                            separator = "&" if "?" in post_url else "?"
                            comment_url = f"{post_url}{separator}comment_id={comment_id}"
                        comment_author = await comment.query_selector("[data-author-name], strong, h2")
                        comment_content = (await comment.inner_text()).strip()
                        comment_matches = any(keyword.casefold() in comment_content.casefold() for keyword in keywords)
                        if comment_matches:
                            group_stats["comments_matched"] += 1
                            if not comment_id or not (comment_url or post_url):
                                group_stats["missing_source_id"] += 1
                        comment_lead = normalize_facebook_comment({
                            "comment_id": comment_id,
                            "post_id": post_id,
                            "author_id": await comment.get_attribute("data-author-id") or "",
                            "author_name": (await comment_author.inner_text()).strip() if comment_author else "",
                            "content": comment_content,
                            "comment_url": comment_url,
                            "post_url": post_url,
                        }, keywords, context.request.url)
                        if (
                            comment_lead
                            and comment_lead.external_post_id not in seen_ids
                            and len(scraped_leads) < limit
                        ):
                            scraped_leads.append(comment_lead)
                            seen_ids.add(comment_lead.external_post_id)
                    if len(scraped_leads) >= limit:
                        break
                self.last_scan_diagnostics.append(
                    "Facebook Group: "
                    f"observed posts={group_stats['posts_observed']}, "
                    f"comments={group_stats['comments_observed']}, "
                    f"matched posts={group_stats['posts_matched']}, "
                    f"matched comments={group_stats['comments_matched']}, "
                    f"missing stable source IDs={group_stats['missing_source_id']}"
                )
                return
            
            # Extract post elements from Facebook DOM
            post_elements = await page.query_selector_all('div[role="article"], div[data-ad-preview="message"]')
            for idx, post in enumerate(post_elements[:limit]):
                text_content = await post.inner_text()
                if not text_content or len(text_content.strip()) < 10:
                    continue

                author_elem = await post.query_selector('h2, strong, a[attributionsrc]')
                author_name = (await author_elem.inner_text()) if author_elem else f"FB User {idx+1}"
                
                # Extract post link if available in DOM
                link_elem = await post.query_selector('a[href*="/posts/"], a[href*="/groups/"], a[href*="permalink"]')
                post_url = ""
                if link_elem:
                    href = await link_elem.get_attribute('href')
                    if href:
                        post_url = href if href.startswith('http') else f"https://www.facebook.com{href}"
                if not post_url:
                    post_url = context.request.url

                scraped_leads.append(
                    RawLead(
                        channel_id=self.channel_id,
                        external_post_id=f"fb_crawlee_{random.randint(100000, 999999)}",
                        external_author_id=f"fb_user_{random.randint(1000, 9999)}",
                        author_name=author_name.strip(),
                        author_profile_url="https://facebook.com",
                        post_url=post_url,
                        content_snippet=text_content.strip()[:500],
                        posted_at=datetime.now(),
                        source_type="POST",
                        raw_metadata={"crawlee": True, "target_url": context.request.url},
                    )
                )

        await crawler.run(target_urls)
        return scraped_leads

    def _generate_simulated_leads(
        self,
        keywords: List[str],
        source_urls: List[str] = None,
        limit: int = 50,
    ) -> List[RawLead]:
        """Dynamically generate realistic leads matching the exact target keywords and source URLs configured by the user."""
        active_kws = [k.strip() for k in keywords if k.strip()] if keywords else ["phần mềm", "CRM", "báo giá"]
        sources = [s.strip() for s in (source_urls or []) if s.strip()]

        sample_authors = [
            ("Nguyễn Minh Anh", "0903 123 456", "anh.nguyen@tech.vn"),
            ("Trần Thu Hà", "0987 654 321", "ha.tran@startup.io"),
            ("Lê Hoàng Nam", "0912 345 678", "nam.le@agency.com"),
            ("Phạm Quốc Dũng", "0977 034 888", "dung.pham@devcorp.vn"),
            ("Đỗ Thu Trang", "0966 128 999", "trang.do@store.vn"),
            ("Vũ Kim Ngân", "0933 555 777", "ngan.vu@enterprise.vn"),
        ]

        templates = [
            "Mọi người ơi cho mình hỏi đơn vị nào cung cấp giải pháp {kw} uy tín nhất hiện nay? Cần xin báo giá & tư vấn gấp. Liên hệ SĐT {phone} hoặc email {email}",
            "Bên mình đang tìm kiếm đối tác triển khai dịch vụ {kw} cho hệ thống công ty. Ai nhận làm inbox hoặc gọi {phone} giúp mình!",
            "✨ Cần mua / thuê phần mềm {kw} tự động hoá workflow. Yêu cầu chạy ổn định, liên hệ email {email} hoặc SĐT {phone}",
            "Có anh chị nào đang sử dụng công cụ {kw} không cho mình xin review với ạ? Đang cân nhắc đầu tư gói doanh nghiệp.",
            "Tìm team dev / agency nhận làm {kw} kinh nghiệm 2 năm+, inbox hoặc gửi thông tin qua email {email}",
        ]

        leads: List[RawLead] = []
        count = min(limit, len(sample_authors) * len(active_kws))

        import urllib.parse

        for i in range(count):
            name, phone, email = sample_authors[i % len(sample_authors)]
            kw = active_kws[i % len(active_kws)]
            tmpl = templates[i % len(templates)]
            content = tmpl.format(kw=kw, phone=phone, email=email)
            stype = "POST" if (i % 2 == 0) else "COMMENT"

            source_url = sources[i % len(sources)] if sources else f"https://www.facebook.com/search/posts/?q={urllib.parse.quote(kw)}"

            content_hash = abs(hash(f"{self.channel_id}_{kw}_{name}_{i}")) % 1000000
            post_id = f"fb_post_{content_hash:06d}"
            author_id = f"fb_user_{content_hash % 10000:04d}"

            leads.append(
                RawLead(
                    channel_id=self.channel_id,
                    external_post_id=post_id,
                    external_author_id=author_id,
                    author_name=name,
                    author_profile_url=f"https://facebook.com/{author_id}",
                    post_url=source_url,
                    content_snippet=content,
                    phone_number=phone,
                    email=email,
                    posted_at=datetime.now(),
                    source_type=stype,
                    raw_metadata={"configured_keywords": active_kws, "matched_keyword": kw, "source_urls": sources},
                )
            )

        return leads
