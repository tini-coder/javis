# Implementation Plan: Contact Retention

**Spec**: [spec.md](spec.md) · **Branch**: `033-contact-retention`

## Architecture

```
contacts ──< contact_payments            crm_contact_drafts >── contacts
                │                                  ▲
                ▼                                  │ (chỉ soạn, không gửi)
   services/retention.py                    POST /api/retention/drafts
     summarize(payments, today)                    ▲
     portfolio(conn, today, demo) ─► GET /api/retention ─► js/retention.js
     headline(portfolio)                              ├─ hexbin (SVG, hàm thuần)
     seed_demo / clear_demo                           ├─ lọc nhanh + kéo chọn vùng
                                                      ├─ bảng + ngăn phải
                                                      └─ hộp xác nhận soạn hàng loạt
```

## Modules

| File | Role |
|---|---|
| `tini/db.py` | `contact_payments`, `crm_contact_drafts`, migration `contacts.is_demo`. |
| `tini/services/retention.py` (mới) | Công thức mục 3, `portfolio`, `headline`, `seed_demo`, `clear_demo`, `draft_batch`. Thuần, nhận `today`. |
| `tini/ops/dashboard.py` | Các route `/api/retention*`; quyền theo spec. |
| `tini/ops/static/js/retention.js` (mới) | Trang: hàm thuần (bin, thang log, chọn vùng, lọc) + vẽ + sự kiện. |
| `tini/ops/static/index.html`, `js/main.js`, `js/views.js`, `style.css` | Mục sidebar, route `#crm/retention`, kiểu dáng. |
| `evals/deterministic/test_retention.py`, `test_retention_js.py` (mới) | Công thức, demo, API, hàm JS bằng Node. |

## Key decisions

- **`today` luôn được truyền vào**: mọi phép tính ngày test được, không phụ thuộc đồng hồ.
- **Trung vị, không phải trung bình, cho chu kỳ**: một lần trễ dài không kéo "chu kỳ quen thuộc" lên.
- **Bin phía trình duyệt**: zoom và kéo chọn đổi miền liên tục nên bin lại mỗi lần; server chỉ
  gửi điểm nhẹ (4 số), nên vài nghìn contact vẫn mượt.
- **Ngưỡng ở server, một chỗ**: JS nhận `status` đã tính, không tự tính lại.
- **Bảng bản nháp riêng**: không sửa `crm_message_drafts` (ràng buộc `lead_id`), tránh migration
  rủi ro trên bảng đang dùng.
- **Dưới 40 contact vẽ chấm tròn**: hexbin chỉ hợp lý khi có mật độ.
- **Demo xác định và cộng thêm**: cùng `seed` ra cùng dữ liệu; test được; không nhân đôi.

## Phasing

1. **Dữ liệu + tính toán + demo** (FR-1..9): giao được riêng, có test, chưa có giao diện.
2. **Trang chỉ đọc** (FR-10..13, 15..18, 21, 22, 24): biểu đồ, bảng, ngăn phải, nút demo.
3. **Tương tác** (FR-19, 20): lọc nhanh, kéo chọn vùng, thanh trạng thái.
4. **Bản nháp hàng loạt** (FR-14, 23): hộp xác nhận, tạo và huỷ lô.
5. **Hàm JS thuần + Node test + chỉnh** (FR-25).
