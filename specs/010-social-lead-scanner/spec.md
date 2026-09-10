# Feature Specification: Multi-Channel Social Lead Scanner (Quét Lead từ Social)

**Feature Branch**: `feature/social-lead-scanner`  
**Created**: 2026-09-09  
**Status**: Draft  
**Input**: Feature request: "Quét lead từ social như hình" (Social media lead scanner dashboard & backend crawling pipeline for Facebook, Threads, TikTok).

---

## 1. Overview & Business Objectives

Hệ thống **Social Lead Scanner** giúp doanh nghiệp tự động tìm kiếm, thu thập, phân loại và chấm điểm khách hàng tiềm năng (leads) từ các nền tảng mạng xã hội popular (Facebook, Threads, TikTok). 

Giao diện chính trình bày danh sách các kênh (Social Channels) dưới dạng card tổng quan với metrics trực quan, danh sách tệp lead, biểu đồ phân bổ giờ đăng bài 14 ngày, cùng các nút thao tác kích hoạt quét ngay và cấu hình kênh.

---

## 2. User Scenarios & Testing *(mandatory)*

### User Story 1 - Tổng Quan Dashboard Quét Lead Mạng Xã Hội (Priority: P1)

As a Marketer or Sales Manager, I want to view a centralized dashboard displaying active lead scanning channels (Facebook, Threads, TikTok) with real-time total lead counters, 7-day growth percentages, active segment tags, and posting time distributions so that I can quickly assess lead generation performance across channels.

**Why this priority**: Core visual requirement from the user screenshot; provides immediate high-level business visibility.

**Independent Test**: Accessible at `/dashboard/social-leads`. Verified by displaying correct cards, counters (`18 420`, `9 860`, `12 540`), green trend percentages (`+24%`, `+42%`, `+65%`), segment chips, and hourly bar charts.

**Acceptance Scenarios**:
1. **Given** an authenticated user accessing the dashboard, **When** the page loads, **Then** all configured social channels (Facebook, Threads, TikTok) display their current status badge (e.g. "6 đang bật"), total leads counter, 7-day lead delta, and last update timestamp.
2. **Given** active lead segments for a channel, **When** rendered on the card, **Then** tags are shown as clickable pills with an overflow indicator (e.g. `+3`) when exceeding the visible limit.
3. **Given** a 14-day history of collected leads, **When** rendering the hourly distribution chart (`giờ đăng bài (14d)`), **Then** a 24-bar histogram displays the concentration of lead posts by hour of day (0-23h).

---

### User Story 2 - Kích Hoạt Quét Lead Tức Thời ("Quét ngay") (Priority: P1)

As a Sales Executive or Marketer, I want to click "⚡ Quét ngay" on any channel card to trigger an immediate ad-hoc scanning job so that I can pull fresh leads without waiting for the scheduled background scan.

**Why this priority**: Essential interactive control enabling on-demand lead harvesting.

**Independent Test**: Click "⚡ Quét ngay" on a channel card, verify the button state changes to "Scanning..." with a spinner, background task executes, and toast notification alerts upon completion with newly discovered lead count.

**Acceptance Scenarios**:
1. **Given** a user clicks "⚡ Quét ngay", **When** the request is dispatched, **Then** a background worker task (`ScanJob`) is queued and the UI displays loading status.
2. **Given** an ongoing scan job, **When** new leads are ingested and scored, **Then** total lead counters update dynamically and "Cập nhật: [Timestamp]" refreshes upon completion.
3. **Given** a scan job fails due to rate limits or API errors, **When** execution completes with errors, **Then** an error toast is shown and system logs record the failure trace cleanly.

---

### User Story 3 - Cấu Hình Kênh & Quản Lý Tệp Lead ("Xem tệp" & "Cấu hình kênh") (Priority: P2)

As an Administrator or Growth Specialist, I want to configure channel target keywords/sources ("Cấu hình kênh") and view filtered lead lists ("Xem tệp") so that I can refine search accuracy and export qualified leads.

**Why this priority**: Allows customization of scanning targets (groups, keywords, hashtags) and inspection of captured contacts.

**Independent Test**: Click "⚙️ Cấu hình kênh" to edit target keywords/groups; click "👥 Xem tệp" to view filtered table of lead profiles with phone, email, and intent score.

**Acceptance Scenarios**:
1. **Given** a user clicks "⚙️ Cấu hình kênh", **When** the modal opens, **Then** they can add/edit target keywords, public group URLs, hashtag filters, and scan frequency schedules.
2. **Given** a user clicks "👥 Xem tệp", **When** navigating to the lead list view, **Then** leads are pre-filtered by the selected channel and segment tags.
3. **Given** a user clicks "🔲 Mở giao diện kênh", **When** executed, **Then** the user is navigated to the full-screen detailed channel workspace.

---

### Edge Cases

- **Rate Limits & IP Blocks**: Platform scrapers encounter anti-bot or CAPTCHA challenges (Scanner MUST fallback to API rotation / exponential backoff / alert admin).
- **Duplicate Leads**: Same user posts identical buying request in multiple Facebook groups (System MUST deduplicate based on `author_id` + content hash within a 30-day window).
- **No Contact Info**: Lead post expresses high buying intent but lacks explicit phone/email (System MUST flag intent score high, generate direct profile link / Messenger / Zalo link).

---

## 3. System Requirements & Architecture

### Crawler Architecture (Crawlee + Playwright Pipeline)

The Facebook lead scanning pipeline uses **Crawlee** (open-source web scraping framework) paired with **Playwright** (headless browser automation) to reliably crawl Facebook Groups, Pages, Posts, and Comments:

```
Facebook (Groups / Pages / Posts / Comments)
   ↓
Playwright (Headless Chrome Automation)
   ↓
Crawlee Engine
   ├── Request Queue & Concurrency Management
   ├── Automatic Retries & Session Management (Cookies / Storage)
   └── Anti-blocking & Proxy Rotation
        ↓
Post & Comment Raw Extractor
        ↓
Regex Keyword & Contact Filter (Phone, Email, Software Intent)
        ↓
LLM Classifier (Gemini 3.6 Flash / Local Model)
        ↓
🔥 Software Leads Update -> Database (`social_leads`)
```

### Functional Requirements

- **FR-001**: System MUST render social channel cards for Facebook, Threads, and TikTok with stats, tags, chart, and action controls matching the spec UI.
- **FR-002**: System MUST provide an extensible `BaseSocialScanner` adapter pattern supporting platform-specific crawlers (`FacebookScanner`, `ThreadsScanner`, `TikTokScanner`).
- **FR-003**: System MUST execute the Facebook crawler via Crawlee + Playwright runner with Request Queue, automatic retry handling, concurrency controls, and session persistence.
- **FR-004**: System MUST perform automated AI Intent Analysis & Contact Extraction (Phone number regex, Email regex, LLM Buying Intent classification score 0-100) on scraped posts and comments.
- **FR-005**: System MUST compute and cache 14-day hourly posting activity (`giờ đăng bài (14d)`) aggregated from 0 to 23 hours.
- **FR-006**: System MUST deduplicate incoming leads across channels using unique author fingerprinting and canonical URL hashes.

---

## 4. Key Entities & Database Schema

### Data Models (`tini/db.py`)

1. **`SocialChannel`**:
   - `id`: string (e.g. `facebook`, `threads`, `tiktok`)
   - `name`: string ("Facebook", "Threads", "TikTok")
   - `icon`: string
   - `description`: string
   - `active_campaigns_count`: integer (e.g. 6, 3, 4)
   - `active_segments_count`: integer
   - `total_leads`: integer
   - `growth_7d_percent`: float (e.g. +24.0)
   - `leads_added_7d`: integer (e.g. +1240)
   - `last_scanned_at`: datetime
   - `status`: string (`ACTIVE`, `PAUSED`, `ERROR`)

2. **`LeadSegment`**:
   - `id`: UUID / Primary Key
   - `channel_id`: Foreign Key (`SocialChannel.id`)
   - `name`: string (e.g. "Môi giới dự án Vinhomes", "Khách IT", "Software Leads")
   - `keywords`: JSON array of strings
   - `source_urls`: JSON array of strings (Groups, Pages, Hashtags)
   - `lead_count`: integer

3. **`SocialLead`**:
   - `id`: UUID
   - `channel_id`: Foreign Key
   - `segment_id`: Foreign Key (optional)
   - `external_post_id`: string
   - `external_author_id`: string
   - `author_name`: string
   - `author_profile_url`: string
   - `content_snippet`: text
   - `phone_number`: string (nullable)
   - `email`: string (nullable)
   - `intent_score`: integer (0 - 100)
   - `intent_level`: enum (`HIGH`, `MEDIUM`, `LOW`)
   - `posted_at`: datetime
   - `scanned_at`: datetime

4. **`HourlyLeadActivity`**:
   - `channel_id`: Foreign Key
   - `hour_of_day`: integer (0 - 23)
   - `lead_count`: integer
   - `updated_at`: datetime

---

## 5. API Specification (`tini/gateway/routes/social_leads.py`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/social-leads/channels` | Get all channel cards summary data for dashboard |
| `GET` | `/api/v1/social-leads/channels/{channel_id}` | Get detailed single channel metrics & configuration |
| `POST` | `/api/v1/social-leads/channels/{channel_id}/scan-now` | Trigger asynchronous Crawlee + Playwright scan job |
| `GET` | `/api/v1/social-leads/channels/{channel_id}/segments` | List active lead segments/tags for a channel |
| `GET` | `/api/v1/social-leads/channels/{channel_id}/activity-chart` | Get 14-day 24-hour histogram data |
| `GET` | `/api/v1/social-leads/leads` | Query paginated collected leads (filter by channel, segment, score) |
| `PUT` | `/api/v1/social-leads/channels/{channel_id}/config` | Update scanning keywords, target sources, and frequency |

---

## 6. Success Criteria *(mandatory)*

- **SC-001**: Dashboard load time for channel cards and metrics completes in under 300ms.
- **SC-002**: Crawlee + Playwright scan job triggers asynchronously and returns job ID in under 100ms.
- **SC-003**: AI Intent Scoring & Contact Extraction processes incoming raw posts/comments at >50 posts/second.
- **SC-004**: Deduplication engine eliminates 100% of duplicate post entries per author within 30 days.

---

## 7. Assumptions & Technical Constraints

- Primary Facebook crawler utilizes **Crawlee + Playwright** (Python/Node.js Playwright Crawler) for automated headless browser session management, request queues, anti-blocking retries, and concurrency.
- LLM scoring leverages local/fast model inference (e.g. Gemini 3.6 Flash / Qwen) for cost-effective buying intent classification into "Software Leads".
