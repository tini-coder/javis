# Feature Specification Checklist: CRM Lead Management Page

## UI & Layout Requirements
- [ ] Add `Lead` item to `CRM` section in sidebar navigation (`#crm/leads`)
- [ ] Render 5 KPI summary tiles:
  - [ ] `📇 Tổng CRM` (e.g. `48 630`)
  - [ ] `🆕 Vừa quét` (e.g. `3 830`)
  - [ ] `📞 Đã liên hệ` (e.g. `12 460`)
  - [ ] `↩️ Phản hồi` (e.g. `5 240`)
  - [ ] `🥇 Thành công` (e.g. `2 180`)
- [ ] Render Filter & Search Header Bar:
  - [ ] Search input box (Name, Phone, Email, Company, Content)
  - [ ] Status dropdown filter (`Tất cả trạng thái`)
  - [ ] Segment dropdown filter (`Tất cả tệp`)
  - [ ] Channel dropdown filter (`Tất cả kênh`)
  - [ ] Button `📥 Xuất Excel (trang này: 100)`
- [ ] Render Lead Management Table Columns:
  - [ ] STT
  - [ ] Tên khách hàng (Individual / Company name)
  - [ ] Kênh (Facebook, LinkedIn, Threads, Google Maps, TikTok badge)
  - [ ] Lý do AI với icon ✨
  - [ ] Liên hệ (SĐT / Email với icon Copy, Call, Message)
  - [ ] Trạng thái (Inline dropdown selector pill with color status)
  - [ ] Tệp khách hàng (Segment tag pill)
  - [ ] Thao tác (✏️ Sửa, 🗑️ Xoá)

## Backend & Database Requirements
- [ ] Add `status`, `ai_reason`, `company_name` columns to `social_leads` table
- [ ] Seed mock dataset for CRM leads matching screenshot figures
- [ ] Implement `GET /api/crm/leads/stats` endpoint
- [ ] Implement `GET /api/crm/leads` endpoint with filtering & pagination
- [ ] Implement `PUT /api/crm/leads/{lead_id}/status` status update endpoint
- [ ] Implement `GET /api/crm/leads/export` CSV export endpoint
