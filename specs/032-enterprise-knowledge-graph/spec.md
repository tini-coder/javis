# Feature Specification: Enterprise Knowledge Graph (Contact từ Lead + đồ thị con làm ngữ cảnh cho Agent)

**Feature Branch**: `032-enterprise-knowledge-graph`
**Created**: 2026-10-07
**Status**: Draft
**Input**: "Kiểm tra hệ thống có Contact (convert từ lead) chưa, chưa thì thêm. Sau đó spec Trụ cột 1 (Enterprise Knowledge Graph): lấy đồ thị con quanh thực thể rồi đưa cho LLM."

---

## 1. Problem

Hiện trạng (kiểm tra 2026-10-07):

- Lead nằm ở `social_leads`; trạng thái `WON` chỉ là một nhãn, **không sinh ra Contact/Client**.
  Không có bảng contact, client, contract, opportunity. `crm_workflows` chỉ đọc `WON` để dừng run.
- Dữ liệu liên quan tới một khách nằm rời rạc: lead (`social_leads`), thư (`tools/gmail.py`),
  lịch họp (`calendar_events`), bản nháp tin (`crm_message_drafts`), ghi chú/facts (`facts`).
  Không có thứ nào nối chúng lại.

Hệ quả: lệnh "Tạo hợp đồng với Client A" buộc agent gọi từng tool và tự ghép ngữ cảnh. Nó không
biết "Client A có bản thảo hợp đồng 3 ngày trước, hôm qua có cuộc họp phàn nàn về giá, sáng nay
có email hỏi báo giá" trừ khi người dùng kể lại.

## 2. Goals / Non-goals

**Goals**
- **Contact**: một Lead đạt `WON` (hoặc người dùng bấm "Chuyển thành Contact") tạo ra Contact,
  giữ liên kết ngược về Lead. Chuyển đổi idempotent.
- **Knowledge graph** trong `state.db` (SQLite thuần, không thêm dependency): thực thể
  (`Client`, `Contact`, `Contract`, `Opportunity`, `Email`, `Meeting`, `Product`, `Employee`)
  và quan hệ có hướng, có thời gian, có nguồn.
- **Truy xuất đồ thị con**: cho một thực thể, lấy các node trong N bước, xếp theo độ mới và
  độ liên quan, cắt theo ngân sách; render thành vài dòng văn bản gọn.
- **Đưa vào ngữ cảnh**: khi tin nhắn nhắc tới một thực thể đã biết, `session.build_system`
  thêm mục `Relevant context (graph)`. Đi qua `retrieval_gate`, không nạp mọi lượt.
- **Điền graph** từ dữ liệu sẵn có (lead, calendar, gmail, drafts) và từ `consolidation`.

**Non-goals (lần này)**
- Graph database ngoài (Neo4j...), embedding / vector search.
- Agent tự ghi/sửa graph theo ý (chỉ đọc; ghi qua ingestor và API có kiểm soát).
- Trụ cột 3 (tool động tự định nghĩa API). Trụ cột 2 giữ nguyên `tini/memory/`.
- Quyền truy cập theo từng node (xem mục Open questions).

## 3. User stories

1. *Chuyển đổi*: lead "Trần Thu Hà" chuyển `WON` → xuất hiện Contact "Trần Thu Hà", bấm vào
   thấy nguồn lead gốc. Chuyển lại lần nữa không tạo bản trùng.
2. *Tạo hợp đồng*: "Tạo hợp đồng với Client A" → agent nhận đồ thị con quanh Client A và
   trả lời có tính tới bản thảo cũ, cuộc họp về giá, email báo giá.
3. *Hỏi ngược*: "Mình đã hứa gì với khách bên cosmetics?" → truy ra các node liên quan thay vì
   đoán.
4. *Kiểm tra*: người dùng mở `#tools/graph`, chọn một thực thể, xem đồ thị con đúng như LLM thấy.

## 4. Requirements

### 4a. Contact (tiên quyết)

| ID | Requirement |
|---|---|
| FR-1 | Bảng `contacts` (`id`, `name`, `company_name`, `email`, `phone`, `source_lead_id UNIQUE REFERENCES social_leads`, `status`, `created_at`). |
| FR-2 | `convert_lead(conn, lead_id)` tạo Contact từ Lead; đã tồn tại theo `source_lead_id` → trả bản cũ (idempotent). Lead `CANCELLED` bị từ chối. |
| FR-3 | `update_lead_status(..., "WON")` tự gọi `convert_lead`. Chuyển tay: API `POST /api/leads/<id>/convert`; quyền `leads.write` (hoặc tương đương hiện có). |
| FR-4 | Seed demo `WON` có sẵn cũng được chuyển (migration idempotent). |

### 4b. Graph

| ID | Requirement |
|---|---|
| FR-5 | Bảng `kg_entities(id, type, name, props JSON, created_at, updated_at)` và `kg_edges(id, src, rel, dst, ts, source_ref, props JSON)`; chỉ mục theo `src`, `dst`, `(rel)`. `type` và `rel` thuộc danh sách đóng (hằng số trong code) để tránh trôi nghĩa. |
| FR-6 | Mỗi edge **bắt buộc** có `source_ref` (ví dụ `social_leads:12`, `gmail:<msg id>`, `calendar:5`, `chat:<id>`) để truy ngược. Thiếu → từ chối ghi. |
| FR-7 | `upsert_entity` chống trùng theo `(type, khoá chuẩn hoá)`: email nếu có, nếu không thì tên đã bỏ dấu/chữ hoa. Có bảng `kg_aliases` để gộp tay "Công ty A" = "Client A". |
| FR-8 | `subgraph(entity_id, hops=2, max_nodes=25, since=None)`: duyệt hai chiều, xếp theo `ts` mới nhất rồi theo số bước, cắt ở `max_nodes`. BFS từng bước (mỗi bước một truy vấn SQL), không thăm node hai lần nên vòng tự dừng. |
| FR-9 | `render_subgraph(sg, budget_tokens=400)` ra văn bản gọn, mỗi dòng một sự kiện kèm ngày tương đối và `source_ref`. Vượt ngân sách → bỏ edge cũ nhất trước. |
| FR-10 | Edge có trạng thái (`active` / `superseded`); edge `superseded` không vào ngữ cảnh mặc định (tránh nhắc bản nháp đã ký). |

### 4c. Nạp vào agent

| ID | Requirement |
|---|---|
| FR-11 | Nhận diện thực thể (mọi loại) chạy độc lập với cổng model của `retrieval_gate` vì là tra chuỗi, không tốn gì: khớp tên/email/alias trong tin nhắn với `kg_entities` (không cần model). Khớp → lấy `subgraph`, thêm vào mục `Relevant context (graph)` ngay sau `Relevant memory`. Không khớp → không tốn gì. |
| FR-11b | Khớp gần đúng (lỗi gõ) chỉ chạy khi không có khớp chính xác; tên < 5 ký tự không bao giờ khớp mờ. Đúng **một** ứng viên: dùng và bảo agent nói rõ "đọc là X". **Hai ứng viên trở lên**: không đoán, không nạp hồ sơ nào; prompt bảo agent hỏi người dùng chọn (kèm công ty/nhu cầu để phân biệt). Chi phí khoảng 130 ms mỗi lượt không khớp ở 2000 thực thể. |
| FR-11c | Câu hỏi không có tên ("khách nào hỏi mua căn hộ?") tìm theo nội dung: chỉ mục FTS5 `kg_entities_fts` (tên + props, không email), nạp vào `gated_retrieve` bằng query của cổng. Mỗi hit kèm tối đa 3 thực thể liên kết. Khớp từ khóa, chưa hiểu nghĩa. |
| FR-12 | Tắt/bật bằng `TINI_KNOWLEDGE_GRAPH=0/1` (không đặt tên `TINI_GRAPH` vì đã có `TINI_GRAPH_WORKFLOWS`) (mặc định bật nhưng rỗng thì vô hình). Lỗi graph → bỏ qua, loop chạy như cũ (fail open, giống `tini/graph/`). |
| FR-13 | Trace ghi số node/edge đã nạp và thực thể khớp vào `meta` của lượt chat. |

### 4d. Điền dữ liệu

| ID | Requirement |
|---|---|
| FR-14 | Ingestor xác định (không model), idempotent theo `source_ref`: contact (+ công ty) → `Contact`/`Client` + `WORKS_AT`; calendar event nhắc tới thực thể đã biết → `Meeting` + `DISCUSSED_IN` / `ATTENDED` / `MENTIONED_NEED`; draft đã gửi cho contact → `Email` + `ABOUT`. Không tạo thực thể mới từ văn bản tự do. Chạy tối đa mỗi phút một lần trong `Memory.graph_context`. Gmail chưa vào (cần API, để sau). |
| FR-15 | `consolidation.py` (mỗi N lượt) đề xuất thêm bộ ba (thực thể, quan hệ, thực thể) từ hội thoại. Bộ ba LLM trích ra có `confidence`; từ 0.85 trở lên ghi thẳng (`source_ref = chat:<id>`), dưới ngưỡng vào `kg_proposals` chờ duyệt (API `/api/kg/proposals`, approve / reject). Loại/quan hệ ngoài danh sách đóng bị bỏ; ngày tương đối được đổi thành ngày tuyệt đối trong prompt. |
| FR-16 | Dashboard `#tools/graph`: tìm thực thể, xem đồ thị con (đúng văn bản LLM nhận), gộp alias, đánh dấu edge `superseded`. |

## 5. Safety & cost

- Chỉ đọc cho agent: không có tool ghi graph trong registry (giữ footprint hẹp). Ghi chỉ qua
  ingestor, consolidation (có duyệt) và API dashboard.
- Ngân sách cứng: tối đa 25 node, ~400 token mỗi lượt; không gọi model thêm cho truy xuất.
- Dữ liệu cá nhân (email/điện thoại) không vào văn bản ngữ cảnh trừ khi tin nhắn đòi hỏi
  (mặc định chỉ tên, loại, ngày, nguồn).

## 6. Success criteria

- Lead `WON` ⇒ đúng một Contact; gọi lại không đổi gì.
- Seed graph nhỏ (Client A, bản thảo, họp, email): `subgraph(Client A)` trả đúng ba sự kiện,
  không kéo thực thể không liên quan; có vòng vẫn dừng.
- "Tạo hợp đồng với Client A" có đoạn graph trong system prompt; tin nhắn không nhắc thực thể
  nào thì system prompt **không đổi** so với trước.
- Graph lỗi/rỗng ⇒ agent trả lời bình thường.
- Test xác định (không mạng, không model) cho FR-2, 6, 7, 8, 9, 10, 11, 12.

## 7. Open questions

1. Phân quyền: `knowledge_groups` / `auth_role_knowledge_groups` đã có cho tri thức Markdown.
   Edge của graph có kế thừa nhóm quyền của nguồn (`source_ref`) không, hay lọc theo role ở
   bước `subgraph`? Đề xuất: lọc ở `subgraph`, theo nhóm của `source_ref`.
2. `Client` và `Contact` tách hai loại, hay `Client` chỉ là Contact có hợp đồng? Đề xuất: tách,
   vì một Client (công ty) có nhiều Contact (người).
3. `Contract` / `Opportunity` chưa có nguồn dữ liệu nào trong hệ thống: tạo thủ công qua API,
   hay hoãn tới spec sau? Đề xuất: hoãn; lần này chỉ hỗ trợ kiểu thực thể, chưa có UI tạo.
