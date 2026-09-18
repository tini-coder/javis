TIKTOK_VIDEO_HTML = """<!doctype html>
<html>
  <head>
    <meta property="og:title" content="Tìm phần mềm CRM cho doanh nghiệp">
    <meta property="og:description" content="Mình cần xin báo giá phần mềm CRM, liên hệ test@example.com">
    <meta property="og:url" content="https://www.tiktok.com/@company/video/1234567890">
    <meta name="author" content="Company Buyer">
  </head>
</html>
"""

TIKTOK_RESEARCH_RESPONSE = {
  "data": {
    "cursor": 100,
    "has_more": False,
    "search_id": "search-1",
    "videos": [
      {
        "id": "1234567890",
        "share_url": "https://www.tiktok.com/@company/video/1234567890",
        "video_description": "Tư vấn phần mềm CRM cho doanh nghiệp",
        "username": "company",
        "create_time": 1760000000,
      },
      {
        "id": "missing-url",
        "video_description": "Tư vấn phần mềm nhưng thiếu bằng chứng URL",
        "username": "unknown",
      },
    ],
  }
}