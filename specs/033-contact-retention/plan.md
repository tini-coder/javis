# Implementation Plan: Contact Retention

**Spec**: [spec.md](spec.md) · **Branch**: `033-contact-retention`

## Architecture

```
contacts ──< contact_payments            crm_contact_drafts >── contacts
                │                                  ▲
                ▼                                  │ (chỉ soạn, không gửi)
   services/retention.py                  POST /api/crm/contacts/drafts
     summarize(payments, today)                    ▲
     portfolio(conn, today, demo) ─► GET /api/crm/contacts ─► js/contacts.js (bảng, ngăn phải)
     headline(portfolio)                  (một request)   └─► js/retention.js (khối Gia hạn)
     seed_demo / clear_demo                                    ├─ hexbin (SVG, hàm thuần)
                                                               ├─ lọc nhanh + kéo chọn vùng
                                                               └─ hộp xác nhận soạn hàng loạt
```

## Modules

| File | Role |
|---|---|
| `tini/db.py` | `contact_payments`, `crm_contact_drafts`, migration `contacts.is_demo`. |
| `tini/services/retention.py` (mới) | Công thức mục 3, `portfolio`, `headline`, `seed_demo`, `clear_demo`, `draft_batch`. Thuần, nhận `today`. |
| `tini/ops/social_leads.py` | Số Contact ở sidebar không tính demo. |
| `tini/ops/dashboard.py` | Mở rộng `/api/crm/contacts`, thêm `/detail`, `/rows`, `/demo`, `/drafts`. |
| `tini/ops/static/js/retention.js` (mới) | Khối Gia hạn: hàm thuần (bin, thang log, chọn vùng, lọc) + vẽ + sự kiện. |
| `tini/ops/static/js/contacts.js` | Gắn khối, thêm cột, ngăn phải, lọc theo vùng chọn. |
| `evals/deterministic/test_retention.py`, `test_retention_js.py` (mới) | Công thức, demo, API, hàm JS bằng Node. |

## Key decisions

- **Gộp vào trang Contact**: bảng của video chính là bảng khách; một danh sách, một ngăn chi tiết.
- **Một request**: `/api/crm/contacts` trả cả bảng lẫn điểm biểu đồ, đúng tinh thần "đừng gọi nhiều API".
- **`today` luôn được truyền vào**: mọi phép tính ngày test được, không phụ thuộc đồng hồ.
- **Trung vị, không phải trung bình, cho chu kỳ**: một lần trễ dài không kéo "chu kỳ quen thuộc" lên.
- **Bin phía trình duyệt**: zoom và kéo chọn đổi miền liên tục; server chỉ gửi điểm nhẹ (4 số).
- **Ngưỡng ở server, một chỗ**: JS nhận `status` và `thresholds`, không tự tính lại.
- **Bảng bản nháp riêng**: không sửa `crm_message_drafts` (ràng buộc `lead_id`).
- **Demo tắt mặc định, xác định, cộng thêm**: không lẫn vào danh sách thật.

## Phasing

1. **Dữ liệu + tính toán + demo** (FR-1..9, 14b): giao được riêng, có test, chưa có giao diện.
2. **Khối chỉ đọc** (FR-10..13, 15..18, 21, 22, 24): biểu đồ, cột mới, ngăn phải, nút demo.
3. **Tương tác** (FR-19, 20): lọc nhanh, kéo chọn vùng, thanh trạng thái.
4. **Bản nháp hàng loạt** (FR-14, 23): hộp xác nhận, tạo và huỷ lô.
5. **Hàm JS thuần + Node test + chỉnh** (FR-25).
