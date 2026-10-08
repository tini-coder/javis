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
| FR-17 | Biểu đồ hexbin SVG: ô lục giác đều; màu xanh (đúng hạn) và nâu (quá hạn) theo token màu hệ thống, **độ đậm = số contact trong ô**; chú giải "Fewer ... more customers"; vạch "Đến hạn"; lưới theo thang log; avatar chữ cái cho một ít contact giá trị cao nhất. | Chú giải "Ít hơn ... nhiều contact hơn" gồm dãy ô mẫu đậm dần (xanh và nâu), đổi theo nhóm đang xem (chỉ nâu khi chỉ xem nhóm quá hạn).
| FR-18 | Dưới 40 contact, vẽ chấm tròn riêng từng người thay vì hexbin (hexbin chỉ có nghĩa khi có mật độ). |
| FR-19 | **Bộ lọc nhanh là công tắc**, không chỉ thu hẹp dữ liệu: "Quá hạn" và "Quá hạn, trên N" (N = phân vị 75 của tổng chi, làm tròn đẹp). Bấm một chip = đặt vị ngữ lọc (kéo chọn sau đó thu hẹp tiếp trong nhóm đang lọc), **zoom miền hai trục vào đúng nhóm đó** (ví dụ "Quá hạn" cho trục ngang bắt đầu từ vạch Đến hạn; "trên N" cho trục dọc bắt đầu từ N), tính lại ô lục giác theo miền mới, và chuyển động mượt. Bấm chip khác thì thay thế lựa chọn; bấm lại chip đang bật thì bỏ. Chip đang bật có kiểu "nhấn". |
| FR-20 | **Kéo chọn = zoom.** Kéo chuột trên biểu đồ vẽ khung chữ nhật nét đứt (con trỏ chữ thập; mô tả "Kéo để zoom" ở góc phải trên). Thả chuột: miền hai trục đổi thành đúng khung, ô lục giác được **tính lại ở độ phân giải mịn hơn**, nhãn trục đổi theo miền (xem FR-30), và các contact trong khung thành **vùng chọn**. Khung nhỏ hơn 6px thì coi như nhấp, không zoom. Esc, nút Clear hoặc nhấp ra ngoài bỏ chọn và trả miền về toàn cảnh. |

| FR-21 | Bảng Contact hiện có **giữ nguyên các cột và ô tìm kiếm**, thêm: Lifetime (tiền, số lần), Last payment ("35 ngày trước, thường mỗi 21 ngày"), Next (On time / Due / Drifting kèm "trễ 14 ngày"). Contact chưa có thanh toán để trống ba cột này. Click dòng mở ngăn phải. |
| FR-22 | Ngăn phải mở khi bấm **một dòng bảng hoặc một avatar trên biểu đồ** (con trỏ bàn tay); dòng và avatar đang chọn được tô nổi; bấm contact khác thì ngăn đổi nội dung ngay. Gồm: avatar, tên, email, công ty · kênh · "từ tháng", ba chỉ số (Tổng chi, Số lần trả, Thường mỗi N ngày), trạng thái (Đúng hạn / Đến hạn / Trôi đi, kèm "trễ N ngày so với thường lệ"), hai nút "Soạn tin nhắn" và "Tặng ưu đãi 10%", mục "Gói đang dùng", mục "Lịch sử" (tóm tắt "19 lần trả trước đó từ 10/2024", mở rộng được). Đóng bằng nút × và Esc. Khi ngăn mở, nội dung trang co lại bên cạnh nó (không che bảng). |
| FR-23 | **Hộp xác nhận ưu đãi.** Nền mờ, tiêu đề "Tặng ưu đãi 10% cho 142 contact" kèm **mô tả tự sinh từ lựa chọn** ("Tất cả contact quá hạn, tổng chi trên 5tr"), hàng avatar + "A, B và 140 người khác · 444tr tổng chi", khung "Họ nhận được" (lời nhắn mẫu + mã dạng chip + "dùng đến dd/mm"), nút "Để sau" / "Tạo 142 bản nháp". Mỗi contact có **lời nhắn và mã riêng** (tên + 10, ví dụ `PHUC10`) sinh từ mẫu, hạn dùng = hôm nay + 14 ngày. Chỉ tạo bản nháp. Sau khi tạo, dòng trạng thái ở góc phải trên đổi thành "Đã tạo 142 bản nháp (chưa gửi), mã GIAHAN10" kèm "Huỷ lô", nút CTA biến mất. |
| FR-24 | Dữ liệu demo có nhãn "demo" ở bảng/ngăn và công tắc "Hiện dữ liệu mẫu" (mặc định **tắt**, trừ khi chưa có contact thật nào có thanh toán). Phía trên biểu đồ ghi "N contact chưa có lịch sử gia hạn". Trạng thái trống có nút "Tạo dữ liệu mẫu". |
| FR-25 | Hàm tính toán phía trình duyệt (bin hexbin, thang log, chọn vùng, lọc) viết thành hàm thuần trong `retention.js`, kiểm thử bằng Node nếu có. Một nơi định nghĩa mỗi công thức: ngưỡng Due/Drifting lấy từ payload server (`thresholds`), không lặp lại ở JS. |

### 5f. Chênh lệch với video (rà soát từng khung hình, 2026-10-08)

| ID | Requirement |
|---|---|
| FR-26 | **Thanh tóm tắt vùng chọn** ở góc phải trên thay cho số đúng hạn/quá hạn khi có vùng chọn: "870 đã chọn  361tr · 0 quá hạn  Clear" (tổng chi của vùng, số quá hạn trong vùng). |
| FR-27 | **Nút CTA chính** "Tặng ưu đãi 10% cho N contact" hiện cạnh thanh tóm tắt khi có vùng chọn, kể cả vùng toàn contact đúng hạn. |
| FR-28 | **Bảng theo vùng chọn:** chỉ các contact trong vùng, tổng chi giảm dần, tối đa 10 dòng; chân bảng "Và 1.287 contact nữa, 1.290 trong 1.290 đã quá chu kỳ thường lệ" (số còn lại và số quá hạn trong vùng). Có cột **Since** (tháng trả đầu tiên). Ô "Lần trả cuối" tô màu hổ phách khi quá hạn. |
| FR-29 | **Avatar ở hàng bảng** (chữ cái, màu theo tên) kèm dấu nhỏ loại kênh, dòng phụ "thành phố · kênh" nếu có. Avatar trên biểu đồ chỉ gồm contact giá trị cao nhất nằm trong miền đang xem, bấm được. |
| FR-30 | **Nhãn trục theo miền:** miền toàn cảnh: "Vừa trả" / "Đến hạn" / "Gấp đôi chu kỳ" / "2,5 lần trở lên"; miền đã zoom ở đầu trái: "Vừa trả" và "25% chu kỳ"; miền bắt đầu từ vạch Đến hạn: "Đến hạn", "1,5 lần", "Gấp đôi", "2,5 lần trở lên". Nhãn tiền dùng 1/3/10 theo thang log cho mọi miền (50k, 100k, 300k ... 100tr). |
| FR-31 | **Đầu trang khối:** tiêu đề "Ai sắp đến hạn, và họ đáng giá bao nhiêu" kèm nhãn số contact thường xuyên ("3.420 khách quen" ở video); hai chấm đếm "đúng hạn / quá hạn" ở góc phải trên khi chưa chọn. |
| FR-32 | **Chuyển động:** zoom và đổi bộ lọc có chuyển tiếp mượt (ô mờ dần, ô mới hiện), tôn trọng `prefers-reduced-motion`. Không bắt buộc cho bản đầu. |
| FR-33 | **Ngăn phải, sau khi tạo bản nháp cho một contact:** thay hai nút bằng dòng "Đã soạn ưu đãi 10% cho Phúc, dùng đến 22/10" và trích dẫn lời nhắn (bản nháp chờ duyệt) kèm "Đánh dấu đã gửi" (do người dùng bấm tay) và "Huỷ". |

Chưa làm ở bản này (video không có hoặc ngoài phạm vi): tooltip khi rê chuột lên ô lục giác, gửi thật qua kênh, đồng bộ đơn hàng ngoài.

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
