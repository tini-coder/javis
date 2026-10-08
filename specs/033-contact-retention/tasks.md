# Tasks: Contact Retention

## Phase 1 — Dữ liệu, tính toán, demo
- [x] T1 Schema: `contact_payments`, `crm_contact_drafts`, migration `contacts.is_demo` trong `tini/db.py`
- [x] T2 `tini/services/retention.py`: `summarize` (trung vị, ratio, trạng thái), `portfolio`, `headline`
- [x] T3 `seed_demo` (xác định, cộng thêm) và `clear_demo` (chỉ `is_demo`)
- [x] T4 `evals/deterministic/test_retention.py`: các ca ngưỡng, một lần trả, demo không nhân đôi, clear an toàn

## Phase 2 — Trang chỉ đọc
- [ ] T5 API: mở rộng `GET /api/crm/contacts`, thêm `/detail`, `/rows`, `POST /demo`, `/demo/clear`
- [ ] T6 Khối "Gia hạn" trên trang Contact (thu gọn được): dòng tóm tắt, trạng thái trống, nút demo
- [ ] T7 Hexbin SVG + vạch "Đến hạn" + chú giải + chấm tròn khi dưới 40 contact
- [ ] T8 Ba cột mới trong bảng Contact + ngăn phải (chỉ số, lịch sử trả tiền)

## Phase 3 — Tương tác
- [ ] T9 Lọc nhanh "Quá hạn" / "Quá hạn, trên N" + zoom trục
- [ ] T10 Kéo chọn vùng, thanh trạng thái, Clear, Esc

## Phase 4 — Bản nháp hàng loạt
- [ ] T11 `draft_batch` + `POST /api/crm/contacts/drafts` (+ huỷ lô); test: N bản nháp, 0 tin gửi
- [ ] T12 Hộp xác nhận, thanh trạng thái "Đã tạo N bản nháp (chưa gửi)" + Huỷ lô

## Phase 5 — Hoàn thiện
- [ ] T13 Hàm JS thuần (bin, thang log, chọn vùng) + test bằng Node
- [ ] T14 Kiểm tra trực tiếp trên dashboard; cập nhật README/ARCHITECHURE
