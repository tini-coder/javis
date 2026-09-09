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
        sample_contents = [
            "Đang cần tìm Agency làm Performance Marketing cho chuỗi mỹ phẩm handmade. Bác nào nhận drop slide & case study vào mail contact@beautybrand.vn giúp em nhé!",
            "Tìm bạn Freelance Graphic Design thiết kế bộ nhận diện thương hiệu logo & packaging.",
            "Có ai làm SaaS về CRM cho thị trường Việt Nam không? Mình muốn tìm giải pháp kết nối Zalo OA & Facebook Lead.",
        ]
        sample_names = ["Hoàng Mỹ Linh", "Vũ Quốc Anh", "Đặng Minh Tâm"]

        leads: List[RawLead] = []
        for i in range(min(limit, 8)):
            idx = i % len(sample_contents)
            post_id = f"th_post_{random.randint(100000, 999999)}"
            author_id = f"th_user_{random.randint(1000, 9999)}"
            content = sample_contents[idx]
            name = sample_names[idx]

            leads.append(
                RawLead(
                    channel_id=self.channel_id,
                    external_post_id=post_id,
                    external_author_id=author_id,
                    author_name=name,
                    author_profile_url=f"https://threads.net/@{author_id}",
                    content_snippet=content,
                    posted_at=datetime.now(),
                )
            )
        return leads
