"""TikTok scanner adapter implementation."""

from __future__ import annotations

import random
from datetime import datetime
from typing import List

from tini.services.scanners.base import BaseSocialScanner, RawLead


class TikTokScanner(BaseSocialScanner):
    """Scanner adapter for TikTok comments and video post mentions."""

    def __init__(self):
        super().__init__(channel_id="tiktok")

    def scan_channel(
        self,
        keywords: List[str],
        source_urls: List[str],
        limit: int = 50,
    ) -> List[RawLead]:
        sample_contents = [
            "Shop cho mình xin giá set đồ gia dụng thông minh với ạ, có ship COD tỉnh không?",
            "Bên bạn có cung cấp nguyên liệu Fine Dining nhập khẩu cho nhà hàng ở TP.HCM không? Zalo 0988776655",
            "Serum này dùng cho da nhạy cảm được không ạ? Cho mình xin link mua chính hãng với.",
        ]
        sample_names = ["Thanh Hằng", "Phan Tuấn Kiệt", "Nguyễn Yến Nhi"]

        leads: List[RawLead] = []
        for i in range(min(limit, 8)):
            idx = i % len(sample_contents)
            post_id = f"tt_comment_{random.randint(100000, 999999)}"
            author_id = f"tt_user_{random.randint(1000, 9999)}"
            content = sample_contents[idx]
            name = sample_names[idx]

            leads.append(
                RawLead(
                    channel_id=self.channel_id,
                    external_post_id=post_id,
                    external_author_id=author_id,
                    author_name=name,
                    author_profile_url=f"https://tiktok.com/@{author_id}",
                    content_snippet=content,
                    posted_at=datetime.now(),
                )
            )
        return leads
