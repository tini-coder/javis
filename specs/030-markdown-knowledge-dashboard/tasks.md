# Task Breakdown: Markdown Knowledge Dashboard & Vault Graph

**Feature Branch**: `030-markdown-knowledge-dashboard`  
**Spec Document**: [spec.md](file:///home/kane/ProJECTS/tini-agent/specs/030-markdown-knowledge-dashboard/spec.md)  
**Technical Plan**: [plan.md](file:///home/kane/ProJECTS/tini-agent/specs/030-markdown-knowledge-dashboard/plan.md)  
**Status**: Implemented & Verified  

---

## Task List

### Phase 1: Markdown Link Extraction & Path Resolution Core
- [x] **T001**: Xây dựng module trích xuất liên kết `extractMarkdownLinks(content)` loại trừ fenced code blocks, hỗ trợ `[[wiki-link]]` (strip `#heading`, `|alias`) và `[md-link](url)` trong [markdown_graph.js](file:///home/kane/ProJECTS/tini-agent/tini/ops/static/js/markdown_graph.js).
- [x] **T002**: Xây dựng thuật toán lập chỉ mục `buildMarkdownPathIndex(paths)` và phân giải liên kết `resolveMarkdownLink(target, fromPath, pathIndex, kind)` trong [markdown_graph.js](file:///home/kane/ProJECTS/tini-agent/tini/ops/static/js/markdown_graph.js).
- [x] **T003**: Viết bộ test fixture deterministic kiểm tra độ chính xác của extractor và resolver trên các định dạng link phức tạp trong [test_markdown_knowledge_graph.py](file:///home/kane/ProJECTS/tini-agent/evals/deterministic/test_markdown_knowledge_graph.py).

### Phase 2: Folder Ingestion & File Traversal
- [x] **T004**: Hiện thực hàm quét thư mục cục bộ sử dụng `window.showDirectoryPicker()` duyệt đệ quy cây thư mục (File System Access API).
- [x] **T005**: Thêm fallback xử lý thư mục qua `<input type="file" webkitdirectory directory multiple>` cho trình duyệt không hỗ trợ File System Access API.
- [x] **T006**: Thêm bộ lọc exclude patterns (bỏ qua `.git`, `.obsidian`, file nhị phân, file lớn hơn 2MB).

### Phase 3: Interactive Graph Visualization
- [x] **T007**: Xây dựng engine mô phỏng lực SVG Force Simulation cho các note và links với `runSimpleForceSimulation()`.
- [x] **T008**: Bổ sung tương tác Pan và Zoom mượt mà trên vùng đồ thị (`zoomVaultGraph()`, `resetVaultZoom()`).
- [x] **T009**: Hiện thực logic tương tác: Click chọn node để làm nổi bật (highlight) các node liên kết trực tiếp (1st-degree neighbors) và làm mờ các node còn lại.
- [x] **T010**: Thiết kế thanh điều khiển đồ thị: Filter tìm kiếm node, các nút điều khiển zoom, và hiển thị thống kê tổng quan (Notes count, Links count).

### Phase 4: UI Integration & Inspector Drawer
- [x] **T011**: Tích hợp nút "Open Folder" và nút chuyển chế độ xem "Vault Graph" vào thanh công cụ của `#crm/knowledge` trong [views.js](file:///home/kane/ProJECTS/tini-agent/tini/ops/static/js/views.js) và [index.html](file:///home/kane/ProJECTS/tini-agent/tini/ops/static/index.html).
- [x] **T012**: Xây dựng Side Drawer hiển thị chi tiết khi click vào node: metadata, danh sách Inbound Links, Outbound Links, và trình đọc toàn văn nội dung Markdown (`renderVaultDrawer()`).
- [x] **T013**: Cập nhật file kiểu dáng [style.css](file:///home/kane/ProJECTS/tini-agent/tini/ops/static/style.css) đảm bảo giao diện cao cấp, chuẩn aesthetic, không có emoji.
- [x] **T014**: Thêm chức năng "Import to Knowledge Base" (`importVaultNoteToKnowledge()`) để đồng bộ ghi chú được chọn vào bộ nhớ của Tini Agent.

### Phase 5: Verification & Gate Pass
- [x] **T015**: Chạy kiểm thử static assets [test_static_assets.py](file:///home/kane/ProJECTS/tini-agent/evals/deterministic/test_static_assets.py), static js parsing [test_static_js_parses.py](file:///home/kane/ProJECTS/tini-agent/evals/deterministic/test_static_js_parses.py), và [test_markdown_knowledge_graph.py](file:///home/kane/ProJECTS/tini-agent/evals/deterministic/test_markdown_knowledge_graph.py).
