# Tasks: Enterprise Knowledge Graph

## Phase 1 — Contact
- [ ] T1 Schema `contacts` trong `tini/db.py` + migration cho lead `WON` sẵn có
- [ ] T2 `tini/services/contacts.py`: `convert_lead` (idempotent, từ chối `CANCELLED`)
- [ ] T3 `update_lead_status` gọi `convert_lead` khi `WON`; API `POST /api/leads/<id>/convert`
- [ ] T4 `evals/deterministic/test_contacts.py`

## Phase 2 — Graph core
- [x] T5 Schema `kg_entities`, `kg_edges`, `kg_aliases` + chỉ mục
- [x] T6 `memory/graph/store.py`: upsert + chuẩn hoá + alias; từ chối edge thiếu `source_ref`
- [x] T7 `memory/graph/query.py`: `subgraph` (BFS theo bước, chống vòng, `max_nodes`), `render_subgraph`
- [x] T8 `evals/deterministic/test_knowledge_graph.py`: ví dụ Client A, vòng, ngân sách, `superseded`

## Phase 3 — Nạp vào agent
- [ ] T9 `match_entities` + `context_for`, nối vào `session.build_system` (fail open, `TINI_GRAPH`)
- [ ] T10 Test: có thực thể ⇒ có đoạn graph; không nhắc ⇒ system prompt không đổi
- [ ] T11 Ingestor xác định từ lead / calendar / drafts (idempotent theo `source_ref`)
- [ ] T12 Trace: số node/edge và thực thể khớp vào `meta` của lượt chat

## Phase 4 — Điền bằng model + UI
- [ ] T13 `consolidation.py`: đề xuất bộ ba có `confidence`, hàng đợi duyệt
- [ ] T14 API `/api/graph/*` + `js/graph.js` (`#tools/graph`: tìm, xem đồ thị con, gộp alias, superseded)
- [ ] T15 Kiểm tra trực tiếp trên dashboard; cập nhật `ARCHITECHURE.md` / README mục memory
