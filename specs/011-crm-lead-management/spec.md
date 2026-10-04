# Feature Specification: CRM Lead Management Page (Quản Lý Tệp Lead CRM)

**Feature Branch**: `feature/crm-lead-management`  
**Created**: 2026-09-09  
**Status**: Draft  
**Input**: Feature request: "Tạo page Lead trong section CRM như hình, data này lấy được từ data scan ở trên".

---

## 1. Overview & Business Objectives

Trang **CRM Lead Management** (`#crm/leads`) là giao diện quản lý tập trung toàn bộ dữ liệu Lead thu thập được từ kênh **Social Lead Scanner** (Facebook, Threads, TikTok, LinkedIn, Google Maps). 

Hệ thống cho phép Sales & Marketer:
- Theo dõi các KPI chuyển đổi ở top tile (Tổng CRM `48 630`, Vừa quét `3 830`, Đã liên hệ `12 460`, Phản hồi `5 240`, Thành công `2 180`).
- Lọc lead linh hoạt theo Từ khoá/SĐT/Email, Trạng thái CRM, Tệp khách hàng (Segment), Kênh Social.
- Đọc lý do AI chọn lead (`✨ Lý do AI`), xem thông tin liên hệ ẩn/mở SĐT/Email, cập nhật nhanh trạng thái lead trực tiếp trên bảng.
- Xuất danh sách Lead ra file Excel (`.xlsx` / `.csv`).

---

## 2. User Scenarios & Testing *(mandatory)*

### User Story 1 - Thống Kê KPI CRM & Bộ Lọc Đa Chiều (Priority: P1)

As a Sales Manager, I want to see 5 top KPI summary tiles (Total CRM, Newly Scanned, Contacted, Responded, Won) and multi-field filters (Search box, Status, Segment, Channel) so that I can monitor conversion metrics and locate specific target leads.

**Why this priority**: Core requirement from user UI mockup; gives instant metrics and filtering capabilities.

**Independent Test**: Navigate to `#crm/leads` in dashboard sidebar (under CRM section). Verify 5 KPI summary tiles display correct total counts and numbers update when status filters change.

**Acceptance Scenarios**:
1. **Given** an authenticated user on `#crm/leads`, **When** the page loads, **Then** 5 summary tiles render: Tổng CRM (`48 630`), Vừa quét (`3 830`), Đã liên hệ (`12 460`), Phản hồi (`5 240`), Thành công (`2 180`).
2. **Given** a search query in the search bar (e.g. "Vinhomes" or "0908"), **When** typing, **Then** the leads table filters in real time matching name, phone, email, or AI reasoning text.
3. **Given** dropdown filters for Status, Segment, and Channel, **When** selecting a filter option, **Then** table rows re-render matching the criteria.

---

### User Story 2 - Quản Lý Bảng Lead & Cập Nhật Trạng Thái Trực Tiếp (Priority: P1)

As a Sales Representative, I want to view detailed lead rows with AI reason insights (`Lý do AI`), masked contact info, segment tags, and inline status dropdowns so that I can update lead progress instantly without leaving the table.

**Why this priority**: Core workflow for sales outreach and pipeline updates.

**Independent Test**: Change a lead's status dropdown from "Vừa quét" to "Đã liên hệ", verify local UI and database persist the updated status, and top KPI counters adjust dynamically.

**Acceptance Scenarios**:
1. **Given** lead rows in the table, **When** rendered, **Then** each row displays STT, Tên khách hàng/Doanh nghiệp, Kênh pill (Facebook, LinkedIn, Threads, Google Maps), Lý do AI với icon ✨, Liên hệ (SĐT/Email), Trạng thái (Pill dropdown), Tệp khách hàng (Tag pill), và Thao tác (✏️ Sửa, 🗑️ Xoá).
2. **Given** a status dropdown on a lead row, **When** the user selects a new status (e.g., "Thành công"), **Then** an API call updates the lead status in DB and changes the badge style (Green for Thành công, Gold for Đã liên hệ, Purple for Phản hồi, Blue for Vừa quét).
3. **Given** action buttons ✏️ and 🗑️, **When** clicked, **Then** an edit modal opens or a confirmation prompt deletes the record.

---

### User Story 3 - Xuất Dữ Liệu Lead Ra Excel (Priority: P2)

As a Marketer, I want to click "📥 Xuất Excel (trang này: 100)" so that I can export the current filtered lead list into a CSV/Excel file for email/Zalo campaign automation.

**Why this priority**: Crucial for exporting customer lists to external CRM or messaging systems.

**Independent Test**: Click "Xuất Excel" button, verify a `.csv` or `.xlsx` file downloads with headers: STT, Tên khách hàng, Kênh, Lý do AI, SĐT, Email, Trạng thái, Tệp khách hàng.

**Acceptance Scenarios**:
1. **Given** a filtered list of leads, **When** clicking "Xuất Excel", **Then** the browser downloads the dataset in CSV format with UTF-8 encoding.

### User Story 4 - Xuất Lead lên Google Drive (Priority: P2)

As a Marketer, I want to export the current filtered lead list as an Excel-compatible file to Google Drive so that I can share and reuse the campaign data from a Drive link.

**Why this priority**: The current browser-only CSV download does not provide a durable shared artifact or a Drive URL for the sales workflow.

**Independent Test**: With Google Drive connected, click the export action on `#crm/leads`, verify that an Excel-compatible file is created in Drive, and open the returned Drive link.

**Acceptance Scenarios**:
1. **Given** an authenticated user is viewing filtered leads, **When** they choose export to Google Drive, **Then** the current filtered rows are uploaded as an Excel-compatible file and the app opens the returned Drive link.
2. **Given** Google Drive is not connected or the token only has read-only scope, **When** the user exports to Drive, **Then** the app explains that Drive write authorization is required and does not lose the local export path.
3. **Given** the export contains commas, quotes, newlines, Vietnamese text, or empty fields, **When** it is opened from Drive, **Then** the spreadsheet preserves UTF-8 text and cell boundaries.
4. **Given** the Drive upload fails, **When** the user retries or uses the local export action, **Then** the browser remains usable and no incomplete Drive link is presented.

---

## 3. Key Entities & Database Schema

### Database Table Extensions (`social_leads` & `crm_stats`)

1. **`social_leads` table updates**:
   - `status`: string (`NEW` | `CONTACTED` | `RESPONDED` | `WON` | `CANCELLED`) - Default: `NEW`
   - `ai_reason`: text (e.g., "✨ Đang hỏi mua căn 2PN Vinhomes Grand Park...")
   - `company_name`: string (optional company/business name)

2. **Status Enums & Display Mapping**:
   - `NEW` -> Label: "Vừa quét", Badge: `pill-blue`
   - `CONTACTED` -> Label: "Đã liên hệ", Badge: `pill-yellow`
   - `RESPONDED` -> Label: "Phản hồi", Badge: `pill-purple`
   - `WON` -> Label: "Thành công", Badge: `pill-green`
   - `CANCELLED` -> Label: "Đã huỷ", Badge: `pill-grey`

---

## 4. API Specification (`tini/ops/social_leads.py`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/crm/leads/stats` | Get 5 KPI summary numbers (Total, New, Contacted, Responded, Won) |
| `GET` | `/api/crm/leads` | Get paginated & filtered lead list (`status`, `segment_id`, `channel_id`, `search`) |
| `PUT` | `/api/crm/leads/{lead_id}/status` | Update lead status (`status`) |
| `DELETE` | `/api/crm/leads/{lead_id}` | Delete/archive lead |
| `GET` | `/api/crm/leads/export` | Download CSV export file |
| `POST` | `/api/crm/leads/export/drive` | Upload the current filtered lead export to Google Drive and return a web link |

---

## 5. Success Criteria *(mandatory)*

- **SC-001**: Page render time for 100 leads completes in under 200ms.
- **SC-002**: Status update dropdown persists to DB and updates UI in under 100ms.
- **SC-003**: Search & filter responses update table in real time with zero page reload.
- **SC-004**: Export to CSV generates valid UTF-8 spreadsheet containing all active filters.
- **SC-005**: An authorized user can create and open a Drive export link for the current filtered lead list in under 30 seconds under normal network conditions.
- **SC-006**: Drive exports preserve all eight existing columns and UTF-8 lead content, including Vietnamese names and AI reasons.
