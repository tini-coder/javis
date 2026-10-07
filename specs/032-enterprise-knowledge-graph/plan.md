# Implementation Plan: Enterprise Knowledge Graph

**Spec**: [spec.md](spec.md) · **Branch**: `032-enterprise-knowledge-graph`

## Architecture

```
user message
   │
   ▼
session.build_system ──► memory.gated_retrieve (như cũ)
   │
   └─► graph.context_for(message)         # tini/memory/graph/ (mới)
          ├─ match_entities(message)      # tên/alias, không model
          ├─ subgraph(entity, hops, max)  # BFS theo bước trên kg_edges
          └─ render_subgraph(budget)      # vài dòng văn bản + source_ref
                  │
                  ▼
          "Relevant context (graph):" ─► system prompt

ghi (không qua agent):
 leads ──convert_lead──► contacts ──► ingestor ─┐
 calendar / drafts ─────────────────► ingestor ─┼─► kg_entities / kg_edges
 consolidation (LLM, có confidence) ► review queue ─┘
```

## Modules

| File | Role |
|---|---|
| `tini/db.py` | Bảng `contacts`, `kg_entities`, `kg_edges`, `kg_aliases` + chỉ mục; migration seed `WON`. |
| `tini/services/contacts.py` (mới) | `convert_lead`, idempotent; gọi từ `update_lead_status` khi `WON`. |
| `tini/memory/graph/store.py` (mới) | CRUD, `upsert_entity` + chuẩn hoá, alias, kiểm tra `source_ref`. |
| `tini/memory/graph/query.py` (mới) | `match_entities`, `subgraph`, `render_subgraph`. Thuần SQL + Python. |
| `tini/memory/graph/ingest.py` (mới) | Ingestor xác định từ lead / calendar / drafts. |
| `tini/memory/consolidation.py` | Thêm bước đề xuất bộ ba (có `confidence`, vào hàng đợi duyệt). |
| `tini/runtime/session.py` | Nối `context_for` sau `Relevant memory`, fail open. |
| `tini/ops/dashboard.py`, `static/js/graph.js` | API `/api/graph/*`, trang `#tools/graph`. |
| `evals/deterministic/test_knowledge_graph.py`, `test_contacts.py` (mới) | Offline. |

## Key decisions

- **SQLite, không graph DB.** Quy mô lead/khách cỡ nghìn node; truy vấn SQL theo từng bước đủ. Giữ nguyên
  "stdlib + anthropic/openai", không dependency mới.
- **Nhận diện thực thể bằng khớp chuỗi, không model.** Rẻ, xác định, test được; model chỉ
  tham gia khi *điền* graph (consolidation), không khi *đọc*.
- **Danh sách đóng cho `type`/`rel`.** LLM tự đặt quan hệ sẽ làm graph loãng; thêm loại mới là
  một thay đổi code có chủ đích.
- **`source_ref` bắt buộc.** Mọi dòng trong ngữ cảnh truy ngược được; agent không thể bịa
  "sự kiện" không có nguồn.
- **Ngân sách trước độ phủ.** Cắt theo độ mới; thà thiếu edge cũ hơn tràn prompt.
- **Fail open.** Giống `tini/graph/`: lỗi truy xuất ⇒ vòng lặp chạy như chưa có tính năng này.

## Phasing

1. **Contact** (FR-1..4): độc lập, giao được riêng.
2. **Store + query + render** (FR-5..10) với dữ liệu seed trong test.
3. **Ingestor xác định + nạp vào session** (FR-11..14).
4. **Consolidation đề xuất bộ ba + dashboard** (FR-15, 16).
