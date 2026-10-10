---
name: create-contract
description: Tạo, soạn hoặc viết bản thảo hợp đồng với một khách hàng hoặc contact (draft a contract, hợp đồng mua bán, hợp đồng dịch vụ). Use when the user asks to create, draft or prepare a contract for a named client or contact.
---

## Khi có tool `create_contract` (Google Drive đã kết nối)

Người dùng muốn tạo hợp đồng với một contact: gọi `create_contract` với tên contact.
Tool chép file mẫu trong Drive (Contract.docx) thành file mới và điền thông tin contact
vào phần Bên sử dụng. Trả lời bằng link file mới, giữ nguyên dạng [tên file](link) tool trả về, và những mục còn trống mà tool báo.
Tool báo có nhiều contact trùng tên thì hỏi chọn ai; báo không thấy contact hay file mẫu
thì nói đúng như vậy. Chỉ soạn bản thảo bằng chữ (phần dưới) khi người dùng muốn thế,
hoặc khi không có tool này.

## Cách soạn bản thảo bằng chữ

1. Đọc trước phần "Relevant context (knowledge graph)" trong prompt: nó cho biết
   người/công ty này là ai, họ đến từ đâu, họ cần gì, và các bản thảo, cuộc họp,
   email gần đây. Dùng những gì đã có, đừng hỏi lại.
2. Soạn ngay một bản thảo đầy đủ bằng tiếng Việt, theo khung: các bên, đối tượng
   hợp đồng, giá và thanh toán, tiến độ, trách nhiệm hai bên, chấm dứt và tranh chấp.
3. Điền mọi chỗ đã biết từ ngữ cảnh (tên, công ty, nhu cầu, ngân sách, cuộc họp
   đã bàn về giá). Chỗ chưa biết ghi rõ `[CẦN BỔ SUNG: ...]`, không tự bịa số liệu.
4. Cuối bản thảo, hỏi tối đa 3 câu cho đúng những mục còn `[CẦN BỔ SUNG]`.
5. Nhắc nếu ngữ cảnh có điểm cần cân nhắc (ví dụ khách vừa phàn nàn về giá), và
   nhắc đây là bản thảo cần người có thẩm quyền xem trước khi ký.
6. Nếu người dùng muốn giữ bản thảo, gọi `save_note` ghi: tên khách, ngày, và
   "bản thảo hợp đồng do <người dùng> soạn", để lần sau agent nhớ.

## Edge cases

| Tình huống | Làm |
|---|---|
| Không thấy khách trong ngữ cảnh | Nói rõ chưa có dữ liệu về người này, rồi hỏi một câu: họ là ai và cần gì |
| Có hai người trùng tên | Hỏi chọn người nào (nêu công ty hoặc email để phân biệt) |
| Người dùng chưa nói loại hợp đồng | Suy ra từ nhu cầu trong ngữ cảnh (mua bán, dịch vụ), nêu giả định ở dòng đầu |
| Yêu cầu gửi hợp đồng đi | Chỉ soạn, không gọi `send_message` trừ khi người dùng yêu cầu rõ |
