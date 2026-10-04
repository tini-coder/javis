# Technical Implementation Plan: Markdown Knowledge Dashboard & Vault Graph

**Feature Branch**: `030-markdown-knowledge-dashboard`  
**Spec Document**: [spec.md](file:///home/kane/ProJECTS/tini-agent/specs/030-markdown-knowledge-dashboard/spec.md)  
**Status**: Pending Review  

---

## 1. Architecture Overview

Tính năng được xây dựng bám sát kiến trúc Vanilla JS + SVG của Tini Dashboard (`tini/ops/static/`):
- **Phía Client (Trình duyệt)**:
  - `tini/ops/static/js/views.js`: Mở rộng giao diện Knowledge (`#crm/knowledge`), thêm nút "Open Local Folder" và nút chuyển đổi chế độ xem thứ 3 ("Vault Graph").
  - `tini/ops/static/js/markdown_graph.js`: Module chuyên trách (không module bundle, chia sẻ global scope theo convention của Tini):
    - Quét thư mục đệ quy qua `showDirectoryPicker()` / `<input webkitdirectory>`.
    - `extractMarkdownLinks(content)`: Bóc tách `[[wiki-link]]` và `[md-link](url)`.
    - `buildMarkdownPathIndex(paths)` & `resolveMarkdownLink(target, fromPath, index, kind)`.
    - `renderMarkdownGraph(container, nodes, links)`: Khởi tạo mô phỏng đồ thị lực (Force Simulation) vẽ trên SVG, hỗ trợ drag, zoom, click highlight và inspector panel.
  - `tini/ops/static/style.css`: Các lớp CSS cho giao diện Graph canvas, Node styles, Edge links, Tooltips và Note Drawer.
- **Phía Backend (Tùy chọn)**:
  - Tận dụng các API Knowledge sẵn có (`POST /api/knowledge/sources`) nếu người dùng muốn import các ghi chú từ local folder vào backend storage (`state.db`).

---

## 2. Technical Decisions & Trade-offs

| Thành phần | Lựa chọn kỹ thuật | Lý do / Lợi ích |
| :--- | :--- | :--- |
| **Folder Picker** | `window.showDirectoryPicker` + `webkitdirectory` fallback | Chuẩn Web API hiện đại, xử lý 100% tại máy người dùng, an toàn bảo mật, hoạt động trên mọi trình duyệt. |
| **Parsing Engine** | Regex 2 giai đoạn (Strip code block -> Parse links) | Không cần nạp thư viện AST cồng kềnh; đã được chứng minh hiệu năng cao và độ chính xác trong CodeFlow. |
| **Graph Rendering** | Pure SVG + Force Relaxation Engine (tương tự `graph.js` hiện tại của Tini hoặc lightweight D3 Force) | Không đưa thêm dependencies nặng vào repo, giữ đúng tinh thần của Tini Dashboard, mượt mà và nhẹ nhàng. |
| **State Management** | Bộ nhớ cục bộ trong session của tab (`activeVaultState`) | Đảm bảo tính riêng tư, không lưu trữ tạm dữ liệu nhạy cảm vào ổ đĩa máy chủ trừ khi được người dùng yêu cầu. |

---

## 3. Data Flow Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User as Operator
    participant UI as Views & Knowledge Toolbar
    participant FS as Web File System API
    participant Extractor as Link Extractor & Path Indexer
    participant Graph as SVG Force Engine
    participant Drawer as Note Inspector Drawer

    User->>UI: Click "Open Local Folder"
    UI->>FS: Request Directory Access
    FS-->>UI: File handles / file list
    UI->>Extractor: Pass array of files (.md)
    Extractor->>Extractor: Strip code blocks
    Extractor->>Extractor: Extract [[wiki-links]] & [md-links]
    Extractor->>Extractor: Resolve links relative / basename
    Extractor-->>UI: { nodes, links, issues }
    UI->>Graph: Render Force Graph onto Canvas/SVG
    Graph-->>User: Display interactive network graph

    User->>Graph: Click Node (e.g. "Architecture.md")
    Graph->>Graph: Highlight connected edges & neighbors
    Graph->>Drawer: Open Note Inspector Drawer
    Drawer-->>User: Display Note content, Inbound & Outbound links
```

---

## 4. Verification & Testing Strategy

1. **Unit Tests (Parser & Resolver)**:
   - Thêm test suite deterministic trong `evals/deterministic/test_markdown_extractors.py` (hoặc node/js test tương ứng) kiểm thử:
     - Trích xuất wiki-link chuẩn, wiki-link kèm heading `#heading`, kèm alias `|alias`.
     - Bỏ qua code block ba dấu backtick và tilde.
     - Phân giải đường dẫn tương đối `./`, `../` và fallback theo tên file hoa/thường.
2. **Dashboard UI Integration**:
   - Khởi chạy `make dashboard` (cổng 9000), điều hướng tới `#crm/knowledge`.
   - Kiểm tra visual layout ở cả desktop và mobile viewport.
   - Thử nghiệm với một thư mục test markdown vault chứa file liên kết chéo.
