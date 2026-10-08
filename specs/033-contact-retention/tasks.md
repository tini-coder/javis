# Tasks: Contact Retention

## Phase 1 — Dữ liệu, tính toán, demo
- [x] T1 Schema: `contact_payments`, `crm_contact_drafts`, migration `contacts.is_demo` trong `tini/db.py`
- [x] T2 `tini/services/retention.py`: `summarize` (trung vị, ratio, trạng thái), `portfolio`, `headline`
- [x] T3 `seed_demo` (xác định, cộng thêm) và `clear_demo` (chỉ `is_demo`)
- [x] T4 `evals/deterministic/test_retention.py`

## Phase 2 — Khối chỉ đọc (đã có)
- [x] T5 API: mở rộng `GET /api/crm/contacts`, thêm `/detail`, `POST /demo`, `/demo/clear`
- [x] T6 Khối "Gia hạn" trên trang Contact (thu gọn được), trạng thái trống, nút demo
- [x] T7 Hexbin SVG + vạch "Đến hạn" + chấm tròn khi dưới 40 contact + avatar tĩnh
- [x] T8 Ba cột mới + ngăn phải cơ bản (chỉ số, lịch sử trả tiền)
- [x] T13a Hàm thuần (thang log, hexbin, màu theo đa số) + test Node

## Phase 3 — Tương tác như video (FR-17b, 19, 20, 26, 28, 29, 30, 31)
- [x] T9 Mô hình miền/lựa chọn: `view {x0,x1,y0,y1}` + vị ngữ lọc; `rtScale` nhận miền; chấm tròn/hexbin tính lại theo miền
- [x] T10 Kéo chọn = zoom: khung nét đứt, con trỏ chữ thập, "Kéo để zoom", khung < 6px là nhấp; Esc / Clear / nhấp ra ngoài
- [x] T11 Hai chip lọc dạng công tắc (Quá hạn; Quá hạn, trên N) + zoom theo nhóm
- [x] T12 Thanh tóm tắt "N đã chọn · tổng chi · M quá hạn · Bỏ chọn" (nút CTA chuyển sang T18, vì chưa có hộp xác nhận thì nút sẽ là nút chết)
- [x] T13 `POST /api/crm/contacts/rows {ids}`: bảng theo vùng chọn (4 dòng), chân bảng "Và N nữa, M/N quá chu kỳ"; cột Since; ô "Lần trả cuối" hổ phách
- [x] T14 Nhãn trục theo miền (FR-30) + chú giải "Ít hơn ... nhiều hơn" đổi theo nhóm; tiêu đề khối + nhãn "N khách quen" (FR-31)
- [x] T15 Avatar ở hàng bảng + avatar chart bấm được, chỉ avatar trong miền (FR-29)
- [x] T16 Test: hàm miền/lọc/chọn thuần bằng Node; số liệu vùng chọn khớp tính tay

## Phase 4 — Ưu đãi và ngăn phải (FR-14, 22, 23, 33)
- [ ] T17 `retention.draft_batch`: lời nhắn + mã riêng từng contact, hạn dùng; `POST /api/crm/contacts/drafts`, `/drafts/discard`, `/drafts/sent`
- [ ] T18 Hộp xác nhận (mô tả tự sinh, avatar, tổng chi, lời nhắn mẫu, mã, Để sau / Tạo N bản nháp); thanh trạng thái "Đã tạo N bản nháp (chưa gửi)" + Huỷ lô
- [ ] T19 Ngăn phải đầy đủ: mở từ avatar, tô nổi dòng/avatar đang chọn, nội dung trang co lại, nút "Soạn tin nhắn" / "Tặng ưu đãi 10%", bản nháp hiện trong ngăn, "Đánh dấu đã gửi" / "Huỷ"
- [ ] T20 Test: N bản nháp `pending`, 0 tin gửi, mã khác nhau từng người, huỷ lô xoá sạch, đánh dấu đã gửi chỉ đổi trạng thái

## Phase 5 — Hoàn thiện
- [ ] T21 Chuyển động mượt khi zoom/đổi lọc, tôn trọng `prefers-reduced-motion` (FR-32)
- [ ] T22 Kiểm tra trực tiếp trên dashboard với 300 contact mẫu; README / ARCHITECHURE
