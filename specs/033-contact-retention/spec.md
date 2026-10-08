# Feature Specification: Contact Retention (khối Gia hạn trên trang Contact: ai sắp đến hạn, và họ đáng giá bao nhiêu)

**Feature Branch**: `033-contact-retention`
**Created**: 2026-10-08
**Status**: Draft
**Input**: Video tham chiếu `Lesson_14/XjmQK_qWUf4gM8s1.mp4` (trang "Who is due, and what they are worth"). "Contact có renew hàng tháng; chỉ demo."

---

## 1. Problem

Contact hiện chỉ là danh bạ (tên, công ty, email, SĐT, lead gốc). Không có gì cho biết contact
nào đang gia hạn đều, ai trễ, ai đáng giá nhất. Người dùng muốn một trang giống video: một biểu
đồ mật độ cho thấy **ai đã quá hạn gia hạn và họ chi bao nhiêu**, chọn nhóm trực tiếp trên biểu
đồ, rồi soạn tin chăm sóc cho cả nhóm.

Dữ liệu thanh toán thật chưa tồn tại và lần này **chỉ làm demo**: dữ liệu mẫu có nhãn rõ,
sinh ra bằng một nút (cộng thêm, không xoá gì), tách bạch khỏi contact thật.

## 2. Goals / Non-goals

**Goals**
- Mô hình dữ liệu cho thanh toán gia hạn hàng tháng của contact (`contact_payments`), đủ để
  tính: tổng chi, số lần, chu kỳ quen thuộc, lần trả cuối, ngày gia hạn kế tiếp, trạng thái.
- Khối **"Gia hạn"** trên trang Contact hiện có (`#crm/contacts`, không thêm mục sidebar) với đúng
  các phần của video: dòng tóm tắt, biểu đồ hexbin, bộ lọc nhanh, chọn vùng, ngăn chi tiết,
  hộp xác nhận. Bảng Contact có sẵn **là** bảng của video: thêm cột Lifetime / Last payment / Next.
- Hành động hàng loạt **chỉ soạn bản nháp** (người duyệt rồi gửi tay), không bao giờ tự gửi.
- Demo: một nút "Tạo dữ liệu mẫu" sinh vài trăm contact có lịch sử trả tiền, xác định
  (cùng seed ra cùng dữ liệu), đánh dấu `is_demo`, ẩn/hiện được, xoá riêng được.

**Non-goals (lần này)**
- Cổng thanh toán thật (Stripe...), nhập CSV, đồng bộ từ nguồn ngoài.
- Gửi tin thật; model viết nội dung (dùng mẫu có biến); mô hình dự đoán rời bỏ.
- Dùng trang cho lead. Đối tượng là Contact.

## 3. Cách tính (trọn bộ công thức, để test được)

Cho một contact có các lần trả `paid_at` (sắp tăng dần), `today`:

| Đại lượng | Định nghĩa |
|---|---|
| `orders` | số lần trả |
| `lifetime` | tổng `amount` |
| `gap` (chu kỳ quen thuộc, ngày) | **trung vị** các khoảng cách giữa hai lần trả liền nhau; dưới 2 lần trả thì 30 |
| `since_last` | `today - paid_at` cuối, tính theo ngày |
| `ratio` (trục ngang) | `since_last / gap` |
| `next_due` | `paid_at` cuối + `gap` |
| `status` | `ratio < 1.0` On time; `1.0 <= ratio < 1.25` Due; `ratio >= 1.25` Drifting |
| `past_due` | `ratio >= 1.0` (Due hoặc Drifting) |

Biểu đồ: trục ngang `ratio` kẹp trong [0, 2.5], nhãn "Vừa trả" / "Đến hạn" (ratio 1) /
"Gấp đôi chu kỳ" (2) / "2,5 lần trở lên"; trục dọc `lifetime` thang log.

## 4. User stories

1. *Nhìn tổng thể*: mở trang Contact, thấy khối Gia hạn với 1.800 contact trên biểu đồ, vùng xanh (đúng hạn) bên
   trái vạch "Đến hạn", vùng nâu (quá hạn) bên phải; dòng đầu nêu hai contact quá hạn đáng giá nhất.
2. *Lọc nhanh*: bấm "Quá hạn" hoặc "Quá hạn, trên 5 triệu": trục tự zoom vào nhóm đó.
3. *Chọn vùng*: kéo một khung trên biểu đồ, thấy "142 đã chọn, 444 triệu, 142 quá hạn",
   bảng chỉ còn họ; "Clear" bỏ chọn.
4. *Soạn ưu đãi cho nhóm*: bấm "Soạn ưu đãi cho 142 contact", xem trước nội dung và mã,
   xác nhận, hệ thống tạo 142 bản nháp chờ duyệt. Không gửi gì.
5. *Một contact*: bấm một dòng, ngăn bên phải hiện thông tin, các chỉ số, trạng thái,
   lịch sử trả tiền, nút "Soạn tin nhắn" (một bản nháp).
6. *Demo an toàn*: nút "Tạo dữ liệu mẫu" thêm contact demo có nhãn; công tắc "Hiện dữ liệu mẫu";
   "Xoá dữ liệu mẫu" chỉ xoá hàng `is_demo` (có hỏi xác nhận).

## 5. Requirements

### 5a. Dữ liệu

| ID | Requirement |
|---|---|
| FR-1 | Bảng `contact_payments(id, contact_id REFERENCES contacts ON DELETE CASCADE, paid_at, amount, product, is_demo)`; chỉ mục `(contact_id, paid_at)`. `amount` tính bằng đồng (số nguyên). |
| FR-2 | Cột `contacts.is_demo` (migration cộng thêm, mặc định 0). Contact sinh từ lead demo `WON` có sẵn không bị đổi. |
| FR-3 | Bảng `crm_contact_drafts(id, contact_id, batch_id, channel, subject, body, status pending/sent/discarded, created_at)` riêng, vì `crm_message_drafts` bắt buộc có `lead_id` mà contact demo không có lead. |

### 5b. Tính toán (tini/services/retention.py, thuần, không model)

| ID | Requirement |
|---|---|
| FR-4 | `summarize(payments, today)` trả đúng các đại lượng ở mục 3. Deterministic, `today` truyền vào. |
| FR-5 | `portfolio(conn, today, include_demo)` trả cho mọi contact có thanh toán: các đại lượng trên + tên, công ty, kênh, `since` (tháng đầu trả); một lệnh SQL lấy thanh toán, tính trong Python. |
| FR-6 | `headline(portfolio)`: câu tóm tắt (hai contact quá hạn có `lifetime` lớn nhất + trung bình mỗi lần trả của hai người). Không gọi model. |

### 5c. Demo

| ID | Requirement |
|---|---|
| FR-7 | `seed_demo(conn, n=300, seed=42, today)` tạo `n` contact demo (`is_demo=1`) kèm lịch sử trả hàng tháng: chu kỳ gốc 30 ngày có nhiễu ±3 ngày, một phần nhỏ trễ dần, một phần đã bỏ, số tiền theo bậc (vd 299k / 599k / 1,2tr / 2,9tr). Cùng `seed` thì cùng dữ liệu. |
| FR-8 | `seed_demo` chỉ **thêm**; gọi lại không nhân đôi (đặt tên có chỉ số, bỏ qua khi đã đủ `n`). Không đụng hàng thật. |
| FR-9 | `clear_demo(conn)` chỉ xoá hàng `is_demo=1` (contact, thanh toán, bản nháp của chúng). Không có đường nào xoá hàng thật. |

### 5d. API (dashboard) — gộp vào `/api/crm/contacts`, không thêm request cho trang

| ID | Requirement |
|---|---|
| FR-10 | `GET /api/crm/contacts?demo=0|1`: `{contacts:[tối đa 100 dòng, sắp theo lifetime giảm rồi mới nhất], total, retention:{headline, thresholds:{due, drifting}, totals:{contacts, on_time, past_due, without_history}, points:[{id, ratio, lifetime, status}], avatars:[top giá trị], has_demo}}`. Một request cho cả bảng và biểu đồ. Mặc định `demo=0`. |
| FR-11 | `GET /api/crm/contacts/detail?id=`: một contact đầy đủ (đại lượng, email, SĐT, danh sách thanh toán, bản nháp). Email/SĐT chỉ ở đây, không ở `points`. |
| FR-12 | `POST /api/crm/contacts/rows {ids}`: các dòng của một vùng chọn (sắp theo lifetime giảm, tối đa 50) + `total` để in "Và N contact nữa". |
| FR-13 | `POST /api/crm/contacts/demo` (tạo) và `/demo/clear` (xoá); quyền `settings.write`. |
| FR-14 | `POST /api/crm/contacts/drafts {ids, template}` tạo bản nháp `pending` hàng loạt trong một giao dịch, trả `batch_id` và số lượng; `.../drafts/discard {batch_id}` huỷ cả lô. Không có route nào gửi tin. |
| FR-14b | Con số Contact ở sidebar **không tính** contact demo (`get_sidebar_counts`). |

### 5e. Giao diện (`js/retention.js` là khối mới; `js/contacts.js` gọi nó)

| ID | Requirement |
|---|---|
| FR-15 | Không thêm mục sidebar. Khối "Gia hạn" nằm giữa các ô số liệu và ô tìm kiếm của trang Contact, **thu gọn được** (nhớ lựa chọn trong trình duyệt). |
| FR-16 | Dòng đầu: avatar chữ cái + câu `headline` + nhãn giá trị trung bình, nền nhạt như video. |
| FR-17 | Biểu đồ hexbin SVG: ô lục giác đều; màu xanh (đúng hạn) và nâu (quá hạn) theo token màu hệ thống, **độ đậm = số contact trong ô**; chú giải "Fewer ... more customers"; vạch "Đến hạn"; lưới theo thang log; avatar chữ cái cho một ít contact giá trị cao nhất. |
| FR-18 | Dưới 40 contact, vẽ chấm tròn riêng từng người thay vì hexbin (hexbin chỉ có nghĩa khi có mật độ). |
| FR-19 | Bộ lọc nhanh "Quá hạn", "Quá hạn, trên N" (N lấy từ phân vị 75 của giá trị) thu hẹp miền hai trục kèm chuyển động ngắn; bấm lần nữa để bỏ. |
| FR-20 | Kéo chọn vùng (hình chữ nhật); thanh trạng thái "K đã chọn, tổng giá trị, M quá hạn" và nút Clear; bảng lọc theo vùng. Phím Esc bỏ chọn. |
| FR-21 | Bảng Contact hiện có **giữ nguyên các cột và ô tìm kiếm**, thêm: Lifetime (tiền, số lần), Last payment ("35 ngày trước, thường mỗi 21 ngày"), Next (On time / Due / Drifting kèm "trễ 14 ngày"). Contact chưa có thanh toán để trống ba cột này. Click dòng mở ngăn phải. |
| FR-22 | Ngăn phải (mới cho trang Contact): tên, email, công ty, ba chỉ số (Lifetime, Orders, Usually every), trạng thái, nút "Soạn tin nhắn", lịch sử trả tiền, bản nháp đã soạn. Đóng bằng nút và Esc. |
| FR-23 | Hộp xác nhận soạn hàng loạt: số người, tổng giá trị, nội dung mẫu có biến (`{name}`, `{code}`, `{valid_until}`), nút "Để sau" / "Tạo N bản nháp". Sau khi xong, thanh trạng thái ghi "Đã tạo N bản nháp (chưa gửi)" kèm "Huỷ lô". |
| FR-24 | Dữ liệu demo có nhãn "demo" ở bảng/ngăn và công tắc "Hiện dữ liệu mẫu" (mặc định **tắt**, trừ khi chưa có contact thật nào có thanh toán). Phía trên biểu đồ ghi "N contact chưa có lịch sử gia hạn". Trạng thái trống có nút "Tạo dữ liệu mẫu". |
| FR-25 | Hàm tính toán phía trình duyệt (bin hexbin, thang log, chọn vùng, lọc) viết thành hàm thuần trong `retention.js`, kiểm thử bằng Node nếu có. Một nơi định nghĩa mỗi công thức: ngưỡng Due/Drifting lấy từ payload server (`thresholds`), không lặp lại ở JS. |

## 6. Safety & cost

- Chỉ soạn bản nháp; không route nào gửi. Người dùng bấm gửi ở nơi khác sau khi duyệt.
- Seed demo chỉ thêm; xoá chỉ theo `is_demo=1` và có hỏi xác nhận. Tuân thủ quy tắc dự án:
  không đụng `.tini` thật ngoài việc thêm hàng `is_demo` do người dùng bấm nút.
- Giới hạn tải: `points` chỉ 4 trường số cho mỗi contact (vài nghìn contact vẫn nhẹ); bảng tối đa
  50 dòng một lần; không gọi model.
- Không đưa email/SĐT vào `points` hay bản ghi của biểu đồ.

## 7. Success criteria

- `summarize` đúng trên các ca: đều 30 ngày, có nhiễu, một lần trả, bỏ giữa chừng, đúng ngưỡng
  1,0 và 1,25. `portfolio` khớp từng contact.
- `seed_demo` xác định, không nhân đôi khi gọi lại; `clear_demo` không đụng hàng thật.
- Với 300 contact demo: biểu đồ có cả vùng xanh và nâu, bộ lọc "Quá hạn" chỉ còn nâu, kéo
  chọn cho số liệu bằng đúng tập đã chọn (so với tính tay trong test).
- Bấm "Soạn ưu đãi" tạo đúng N bản nháp `pending`, 0 tin gửi đi; huỷ lô xoá sạch lô đó.
- Dưới 40 contact thấy chấm tròn, không thấy hexbin.

## 8. Open questions

1. **Tên khối:** "Gia hạn" trên trang Contact (nhãn nội bộ `retention`). Không còn là trang riêng nên tên không quan trọng.
2. **Tiền tệ:** VND (đề xuất, hiển thị gọn: 299k, 1,2tr) hay USD.
3. **Ngưỡng Due / Drifting** 1,0 và 1,25: giữ như video hay chỉnh cho gói tháng (gia hạn
   trễ vài ngày là chuyện thường).
4. **Bản nháp hàng loạt xem ở đâu:** đề xuất ngăn phải của từng contact + một danh sách "Bản nháp
   chờ duyệt" ngay trong khối Gia hạn; chưa nối vào trang Workflows hiện có.
