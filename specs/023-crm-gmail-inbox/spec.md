# Feature Specification: CRM Gmail Inbox Page

**Feature Branch**: `feature/crm-gmail-inbox`
**Created**: 2026-09-17
**Status**: Planned
**Input**: "sidebar, section CRM cần 1 page Index, page sẽ kéo all email trong gmail dc config, lên spec nên config ở đâu (connection,..)"

---

## Overview

Thêm một trang **Gmail Inbox** (`#crm/gmail`) vào mục **CRM** trên sidebar dashboard.
Trang này cho phép người dùng kết nối một tài khoản Gmail (qua OAuth 2.0 với Google), kéo toàn bộ email từ hộp thư đó về, hiển thị dạng danh sách — và sau này sẽ trở thành điểm khởi đầu để phân tích intent, gắn nhãn lead, hoặc đẩy vào pipeline CRM tự động.

Tính năng phải sử dụng **Gmail API** (không phải IMAP), tái dùng cơ chế OAuth đã có của Google Drive (`tini/memory/knowledge/google_drive.py`), và lưu connection token theo quy ước `.tini/gmail-token.json`. Config integration được khai báo trong `tini/integrations.py` — cùng kiến trúc với `google_drive`, `google_calendar`.

Phạm vi MVP gồm hai phần còn thiếu trong code hiện tại: trang `#crm/gmail` dưới CRM và luồng OAuth Gmail được gọi từ Connections hoặc Inbox. Inbox chỉ được gọi Gmail API khi token đã kết nối thành công; không hiển thị dữ liệu giả.

---

## User Scenarios & Testing

### User Story 1 — Mở trang Gmail Inbox dưới CRM (Priority: P1)

As a sales operator, I want a dedicated Gmail Inbox page under the CRM section so that I can view all emails from the configured account in one place without leaving the dashboard.

**Why this priority**: Entry point cần thiết trước mọi tính năng downstream.

**Independent Test**: Mở dashboard, kiểm tra `Gmail` xuất hiện dưới `CRM` trong sidebar; click vào, trang render được trạng thái kết nối, bảng email, và thanh bộ lọc.

**Acceptance Scenarios**

1. **Given** dashboard đã load, **When** user nhìn sidebar, **Then** `Gmail` xuất hiện dưới mục `CRM` (bên cạnh `Leads`, sau Sequence...).
2. **Given** user chọn `Gmail`, **When** trang load, **Then** trang hiển thị: trạng thái kết nối Gmail, nút "Kết nối Gmail", bảng email, thanh tìm kiếm / bộ lọc, và nút "Tải thêm".
3. **Given** Gmail chưa được kết nối, **When** trang mở, **Then** trang hiển thị banner hướng dẫn kết nối và không hiện email giả.

---

### User Story 2 — Cấu hình kết nối Gmail (Priority: P1)

As an admin, I want to configure a Gmail account connection through the Connections settings page so that the CRM Gmail Inbox knows which account to pull from.

**Why this priority**: Không có connection thì không có dữ liệu — là gating dependency cho tất cả tính năng email.

**Independent Test**: Vào Settings → Connections → Gmail; nhập credentials file path (hoặc chạy luồng OAuth); kiểm tra badge "Connected" xuất hiện và token file `gmail-token.json` tồn tại trong `.tini/`.

**Acceptance Scenarios**

1. **Given** user vào Settings → Connections, **When** trang load, **Then** `Gmail` xuất hiện trong nhóm `CRM` với badge trạng thái (Connected / Disconnected).
2. **Given** Gmail chưa connected, **When** user nhấn "Kết nối Gmail", **Then** hệ thống mở luồng OAuth Google (loopback `localhost` — Desktop app) và lưu token vào `.tini/gmail-token.json` sau khi user đồng ý.
3. **Given** Gmail đã connected, **When** user vào Settings, **Then** badge "Connected" và email account hiển thị; có nút "Huỷ kết nối" để xoá token.
4. **Given** token hết hạn (refresh token invalid), **When** hệ thống gọi Gmail API, **Then** trả lỗi rõ ràng "Session Gmail hết hạn — vui lòng kết nối lại" và không hiện email sai.
5. **Given** env var `GOOGLE_GMAIL_CREDENTIALS_FILE` được set, **When** agent khởi động, **Then** dùng file đó thay vì `credentials.json` mặc định — cùng pattern với Google Drive.

---

### Connection Config — nơi cấu hình

| Layer | Vị trí | Nội dung |
|---|---|---|
| Env var | `.env` / `.env.example` | `TINI_GMAIL=1`, `GOOGLE_GMAIL_CREDENTIALS_FILE=.tini/credentials.json` |
| Token cache | `.tini/gmail-token.json` | OAuth refresh token (không commit vào source) |
| Integration registry | `tini/integrations.py` | `Integration("gmail", "CRM", ...)` với probe, fields, scopes |
| Config class | `tini/config.py` | `gmail: bool`, `gmail_credentials_file: str` |
| Settings UI | `tini/ops/dashboard.py` (Connections) | Render form, nút kết nối, badge status |

---

### User Story 3 — Kéo và hiển thị danh sách email (Priority: P1)

As a sales operator, I want to see a paginated list of all emails from the connected Gmail account so that I can review correspondence history and identify potential leads.

**Why this priority**: Core feature của trang — không có list email thì trang không có giá trị.

**Independent Test**: Với Gmail đã kết nối và token hợp lệ, call `GET /api/crm/gmail/messages`, verify trả về list email thực (từ API), không có email mock.

**Acceptance Scenarios**

1. **Given** Gmail connected, **When** trang `#crm/gmail` load, **Then** bảng hiển thị tối đa 50 email đầu tiên (mới nhất trước) với các cột: ☐ (checkbox), Người gửi, Tiêu đề, Trích đoạn nội dung, Nhãn Gmail, Ngày nhận.
2. **Given** người dùng nhấn "Tải thêm" hoặc scroll xuống cuối, **When** triggered, **Then** 50 email tiếp theo được kéo về và gắn thêm vào bảng (cursor-based pagination dùng `pageToken` của Gmail API).
3. **Given** hộp thư có 0 email hoặc filter không match, **When** render, **Then** hiển thị trạng thái empty state "Không có email nào" thay vì bảng trống.
4. **Given** Gmail API trả lỗi (rate limit, token lỗi), **When** fetch, **Then** hiện thông báo lỗi rõ ràng và không crash trang.

---

### User Story 4 — Tìm kiếm và lọc email (Priority: P2)

As a sales operator, I want to filter emails by keyword, sender, label, and date range so that I can find relevant conversations quickly.

**Why this priority**: Hộp thư thực tế có hàng nghìn email; bộ lọc là điều kiện tối thiểu để trang có thể dùng được.

**Independent Test**: Nhập keyword "Vinhomes" vào search box, verify API gọi với query `q=Vinhomes` tới Gmail API và bảng cập nhật, không có reload.

**Acceptance Scenarios**

1. **Given** search box hiển thị, **When** user gõ keyword (min 2 ký tự + 500ms debounce), **Then** API gọi với Gmail search syntax (`q=<keyword>`) và bảng reload.
2. **Given** dropdown Label có danh sách nhãn Gmail (INBOX, SENT, IMPORTANT, SPAM, và nhãn tự tạo), **When** user chọn, **Then** filter áp dụng.
3. **Given** date range picker (từ / đến), **When** user chọn, **Then** query thêm `after:YYYY/MM/DD before:YYYY/MM/DD` vào Gmail search.

---

### User Story 5 — Xem nội dung email (Priority: P2)

As a sales operator, I want to click an email row to see its full content in a side panel so that I can read the message without leaving the CRM page.

**Why this priority**: Without detail view, the list is read-only triage; sales needs to read full content in context.

**Independent Test**: Click vào 1 email row, verify side panel mở và hiển thị `from`, `to`, `subject`, `date`, và body (plain-text fallback nếu không có HTML).

**Acceptance Scenarios**

1. **Given** email row được click, **When** triggered, **Then** side panel trượt ra từ phải, hiển thị: Người gửi, Người nhận (CC/BCC), Tiêu đề, Ngày giờ, Nội dung (HTML safe render hoặc plain-text).
2. **Given** email có attachment, **When** side panel mở, **Then** danh sách file đính kèm hiển thị (filename, size) nhưng không download tự động.
3. **Given** side panel đang mở, **When** user nhấn `Esc` hoặc click ra ngoài, **Then** panel đóng.

---

## Edge Cases

- Token refresh thất bại giữa session → show lỗi, yêu cầu reconnect, không mất email đã load.
- Gmail API rate limit (`429`) → retry với backoff, hiển thị "Đang thử lại..." trên UI.
- Email body quá lớn (> 1 MB) → truncate ở 50 KB + "Xem thêm" link mở trực tiếp Gmail.
- Thread email (nhiều reply chung 1 threadId) → MVP hiển thị message mới nhất trong thread, không cần expand.
- OAuth consent bị user từ chối → hiển thị hướng dẫn thử lại, không lưu token rỗng.
- Hộp thư SPAM / TRASH → mặc định filter ra; cho phép user opt-in qua label picker.
- Credentials file bị xoá sau khi token đã cache → dùng cached refresh token, không yêu cầu file lại.
- Nhiều tab dashboard cùng mở → mỗi tab fetch độc lập, không share state client-side.

---

## Requirements

### Functional Requirements

- **FR-001**: Dashboard PHẢI render `Gmail` dưới mục `CRM` trong sidebar.
- **FR-002**: Integration `gmail` PHẢI được khai báo trong `tini/integrations.py` với category `"CRM"`, các `EnvField` (`TINI_GMAIL`, `GOOGLE_GMAIL_CREDENTIALS_FILE`), pip extra `gcal` (tái dùng `google-auth-oauthlib`), và probe function kiểm tra token.
- **FR-003**: OAuth flow PHẢI dùng `InstalledAppFlow` (Desktop app, loopback) giống hệt `google_drive.connect()`, lưu token vào `.tini/gmail-token.json`.
- **FR-004**: Gmail scopes BẮT BUỘC bao gồm `https://www.googleapis.com/auth/gmail.readonly` — read-only. Không request write scope trừ khi spec mới yêu cầu.
- **FR-005**: API backend PHẢI dùng `googleapiclient.discovery.build("gmail", "v1")` — không dùng IMAP.
- **FR-006**: Trang PHẢI fetch email qua `GET /api/crm/gmail/messages` (server-side proxy) — client không gọi Gmail API trực tiếp để tránh expose token.
- **FR-007**: Pagination PHẢI dùng `pageToken` (cursor-based) của Gmail API — không dùng offset.
- **FR-008**: Tìm kiếm PHẢI truyền `q` parameter thẳng vào Gmail API search syntax.
- **FR-009**: Email body PHẢI được sanitize trước khi render (strip script tags, external images opt-in only).
- **FR-010**: Huỷ kết nối (disconnect) PHẢI xoá `gmail-token.json` khỏi `.tini/` và reset badge về Disconnected.
- **FR-011**: Automated tests PHẢI cover: navigation, connection states, token probe, fetch with mock Gmail API response, pagination cursor, search query passthrough, và disconnect.
- **FR-012**: Email thực từ Gmail API PHẢI giữ nguyên `messageId` thực — không sinh random ID.
- **FR-013**: Khi Gmail chưa connected, Inbox PHẢI hiển thị trạng thái hướng dẫn kết nối và không gọi endpoint messages.
- **FR-014**: Luồng "Kết nối Gmail" PHẢI gọi OAuth server-side, lưu token vào `.tini/gmail-token.json`, rồi cập nhật trạng thái Inbox mà không yêu cầu người dùng nhập token vào trình duyệt.

### Non-Functional Requirements

- **NFR-001**: Page load (50 emails) < 2 giây trên kết nối thông thường.
- **NFR-002**: Token file PHẢI nằm ngoài source tree (`.gitignore`).
- **NFR-003**: Credentials file path PHẢI đọc từ env var, không hardcode.

---

## Key Entities

- **Gmail Connection**: OAuth token (`gmail-token.json`) đại diện cho 1 Google account được kết nối; phạm vi: read-only inbox.
- **Gmail Message**: Email thực từ Gmail API — có `messageId`, `threadId`, `from`, `to`, `subject`, `date`, `snippet`, `labelIds`, `payload` (body).
- **Gmail Fetch Job**: Server-side call tới Gmail API khi client request, trả về list messages + `nextPageToken`.
- **Gmail Label**: Nhãn hệ thống (`INBOX`, `SENT`, `SPAM`) và nhãn người dùng — dùng cho filter.

---

## API Specification (`tini/ops/dashboard.py` + `tini/ops/gmail.py`)

| Method | Endpoint | Mô tả |
|:---|:---|:---|
| `GET` | `/api/crm/gmail/status` | Trả trạng thái connection: `{connected: bool, email: str\|null}` |
| `GET` | `/api/crm/gmail/messages` | Fetch email list. Query params: `q` (search), `labelIds`, `pageToken`, `maxResults` (default 50) |
| `GET` | `/api/crm/gmail/messages/{message_id}` | Fetch full content 1 email (body, attachments list) |
| `GET` | `/api/crm/gmail/labels` | Danh sách nhãn của tài khoản (cho dropdown filter) |
| `POST` | `/api/crm/gmail/connect` | Trigger OAuth flow (server-side) |
| `POST` | `/api/crm/gmail/disconnect` | Xoá token, reset connection |

---

## Success Criteria

- **SC-001**: `Gmail` hiển thị dưới `CRM` trong sidebar và mở được trang trong 1 click.
- **SC-002**: OAuth flow kết nối thành công tạo ra `gmail-token.json` trong `.tini/`; badge chuyển sang "Connected".
- **SC-003**: `GET /api/crm/gmail/messages` trả về 100% message ID thực từ Gmail API; không có ID giả.
- **SC-004**: Tìm kiếm với keyword truyền đúng `q` param tới Gmail API; bảng update không reload trang.
- **SC-005**: Disconnect xoá `gmail-token.json` và badge reset về "Disconnected" trong < 1 giây.
- **SC-006**: Tất cả fixture tests pass không cần Gmail account thực.
- **SC-007**: Sau OAuth thành công, mở Inbox hiển thị dữ liệu Gmail thật; trước OAuth, Inbox hiển thị empty/connect state và không tạo request lấy email.

---

## Assumptions

- MVP read-only: không cần send email, reply, archive, hay label từ dashboard.
- 1 Gmail account duy nhất kết nối tại 1 thời điểm (single-account MVP).
- OAuth credentials (`credentials.json`) là Desktop app type — người dùng tự tạo trên Google Cloud Console.
- Existing `gcal` pip extra (`google-auth-oauthlib`, `google-api-python-client`) đã đủ — không cần thêm dependency mới.
- Thread grouping (email conversations) nằm ngoài scope MVP; hiển thị message-by-message.
- Attachment download nằm ngoài scope MVP; chỉ hiển thị attachment list metadata.

---

## Verbatim Constraints

- `Gmail`
- `CRM`
- `gmail-token.json`
- `TINI_GMAIL`
- `GOOGLE_GMAIL_CREDENTIALS_FILE`
- `gmail.readonly`
- `InstalledAppFlow`
- `tini/ops/gmail.py`
- `tini/integrations.py`
