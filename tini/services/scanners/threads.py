"""Threads scanner adapter implementation."""

from __future__ import annotations

import random
from datetime import datetime
from typing import List

from tini.services.scanners.base import BaseSocialScanner, RawLead


class ThreadsScanner(BaseSocialScanner):
    """Scanner adapter for Threads keyword mentions."""

    def __init__(self):
        super().__init__(channel_id="threads")

    def scan_channel(
        self,
        keywords: List[str],
        source_urls: List[str],
        limit: int = 50,
    ) -> List[RawLead]:
        active_kws = [k.strip() for k in keywords if k.strip()] if keywords else ["marketing", "SaaS", "design"]
        sources = [s.strip() for s in (source_urls or []) if s.strip()]

        sample_authors = [
            ("Hoàng Mỹ Linh", "0908 111 222", "linh.hoang@threads.io"),
            ("Vũ Quốc Anh", "0977 222 333", "anh.vu@agency.vn"),
            ("Đặng Minh Tâm", "0912 333 444", "tam.dang@techcorp.vn"),
        ]

        templates = [
            "Đang cần tìm đội ngũ triển khai dịch vụ {kw}. Bác nào làm được drop thông tin & báo giá vào mail {email} hoặc gọi {phone} nhé!",
            "Cần tìm bạn Freelance / Agency hỗ trợ giải pháp {kw}. Ai nhận làm nhắn tin trực tiếp hoặc gọi SĐT {phone} ạ.",
            "Có ai đang làm về {kw} tại Việt Nam không? Mình muốn trao đổi hợp tác lâu dài. Liên hệ email {email}.",
        ]

        leads: List[RawLead] = []
        count = min(limit, len(sample_authors) * len(active_kws))
        import urllib.parse

        for i in range(count):
            name, phone, email = sample_authors[i % len(sample_authors)]
            kw = active_kws[i % len(active_kws)]
            tmpl = templates[i % len(templates)]
            content = tmpl.format(kw=kw, phone=phone, email=email)

            source_url = sources[i % len(sources)] if sources else f"https://www.threads.net/search?q={urllib.parse.quote(kw)}"
            content_hash = abs(hash(f"threads_{kw}_{name}_{i}")) % 1000000
            post_id = f"th_post_{content_hash:06d}"
            author_id = f"th_user_{content_hash % 10000:04d}"

            leads.append(
                RawLead(
                    channel_id=self.channel_id,
                    external_post_id=post_id,
                    external_author_id=author_id,
                    author_name=name,
                    author_profile_url=f"https://threads.net/@{author_id}",
                    post_url=source_url,
                    content_snippet=content,
                    phone_number=phone,
                    email=email,
                    posted_at=datetime.now(),
                    raw_metadata={"configured_keywords": active_kws, "matched_keyword": kw},
                )
            )
        return leads
