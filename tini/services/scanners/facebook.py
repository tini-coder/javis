"""Facebook scanner adapter implementation."""

from __future__ import annotations

import random
from datetime import datetime
from typing import List

from tini.services.scanners.base import BaseSocialScanner, RawLead


class FacebookScanner(BaseSocialScanner):
    """Scanner adapter for Facebook Groups, Pages, and Post search."""

    def __init__(self):
        super().__init__(channel_id="facebook")

    def scan_channel(
        self,
        keywords: List[str],
        source_urls: List[str],
        limit: int = 50,
    ) -> List[RawLead]:
        # Simulated live scanning pipeline for Facebook groups & posts
        sample_contents = [
            "Mọi người ơi cho mình hỏi dự án Vinhomes Grand Park căn 2PN giờ giá tầm bao nhiêu vậy ạ? Cần tìm chính chủ hoặc môi giới có tâm. SĐT 0903123456",
            "Cần thuê đơn vị thiết kế nội thất chung cư ở Hà Nội, diện tích 85m2. Ai làm ib mình nhé!",
            "Tìm anh/chị dev làm tự động hoá workflow Python/FastAPI kinh nghiệm 2 năm+, liên hệ email hr@techcorp.vn",
            "Có ai nhận làm báo cáo thuế trọn gói cho công ty nhỏ không ạ? Cho em xin báo giá.",
            "✨ Mình cần thiết kế website ecommerce chuẩn SEO",
        ]
        sample_names = ["Nguyễn Văn Hùng", "Trần Thị Mai", "Lê Hoàng Nam", "Phạm Minh Đức", "Đỗ Thu Trang"]

        leads: List[RawLead] = []
        for i in range(min(limit, 10)):
            idx = i % len(sample_contents)
            post_id = f"fb_post_{random.randint(100000, 999999)}"
            author_id = f"fb_user_{random.randint(1000, 9999)}"
            content = sample_contents[idx]
            name = sample_names[idx]
            
            leads.append(
                RawLead(
                    channel_id=self.channel_id,
                    external_post_id=post_id,
                    external_author_id=author_id,
                    author_name=name,
                    author_profile_url=f"https://facebook.com/{author_id}",
                    content_snippet=content,
                    posted_at=datetime.now(),
                )
            )
        return leads
