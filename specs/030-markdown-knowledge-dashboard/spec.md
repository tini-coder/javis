# Feature Specification: Markdown Knowledge Dashboard & Vault Graph

**Feature Branch**: `030-markdown-knowledge-dashboard`  
**Created**: 2026-09-26  
**Status**: Draft  
**Input**: Phân tích kỹ thuật từ repository `braedonsaunders/codeflow` và yêu cầu người dùng: "mở folder thì các file md sẽ lên graph như trong repo".

---

## 1. Overview & Problem Statement

Hệ thống Knowledge hiện tại trên Tini Assistant (`#crm/knowledge`) cho phép lưu trữ tài liệu đơn lẻ và tổ chức theo nhóm danh mục tĩnh (Knowledge Groups), hiển thị qua bảng (Table View) hoặc danh sách nhóm phân cụm (Group Map). Tuy nhiên, người dùng cá nhân và các chuyên gia tri thức thường quản lý ghi chú dưới dạng một mạng lưới liên kết (Obsidian Vault, Zettelkasten, thư mục Markdown) sử dụng cú pháp `[[Wiki-links]]` và `[Markdown links](./rel.md)`.

Tính năng này học hỏi kiến trúc kỹ thuật client-side của `braedonsaunders/codeflow` để bổ sung khả năng:
1. **Open Local Folder**: Cho phép người dùng chọn trực tiếp một thư mục cục bộ (Local Vault / Docs folder) qua File System Access API hoặc file picker.
2. **Deterministic Markdown Link Parsing**: Quét toàn bộ các file `.md` / `.markdown`, loại bỏ code block và trích xuất cả hai dạng liên kết: `[[Target]]` (wiki-link, bao gồm cả `#heading` và `|alias`) cùng `[text](target.md)` (standard relative link).
3. **Smart Path Resolution**: Resolve tự động liên kết tương đối (relative path) và liên kết theo tên file (case-insensitive basename fallback).
4. **Interactive Force-Directed Graph**: Render toàn bộ cấu trúc liên kết các ghi chú thành biểu đồ mạng lưới tương tác (zoom, pan, node highlight, cluster theo thư mục con) chạy mượt mà ngay trên trình duyệt mà không cần cài đặt thêm server hay build step.

---

## 2. Technical Findings from CodeFlow (`braedonsaunders/codeflow`)

Qua khảo sát chi tiết mã nguồn CodeFlow, các giải pháp kỹ thuật cốt lõi được chắt lọc và áp dụng bao gồm:

### 2.1. File Ingestion & Directory Traversal
- **Trình duyệt hiện đại**: Sử dụng `window.showDirectoryPicker()` (File System Access API) để xin quyền đọc thư mục từ người dùng mà không cần upload file lên máy chủ.
- **Fallback**: Dùng input ẩn `<input type="file" webkitdirectory directory mozdirectory multiple />` cho các trình duyệt không hỗ trợ showDirectoryPicker hoặc thiết bị di động.
- **Exclusion & Guardrails**: Bỏ qua các thư mục hệ thống như `.git`, `.obsidian/cache`, `node_modules`, các file media nhị phân (`.png`, `.pdf` nếu chỉ vẽ graph văn bản), và giới hạn file quá lớn (> 2MB) để tránh lag UI.

### 2.2. Trích xuất Liên kết (Link Extraction)
- **Code Block Stripping**: Trước khi regex bắt link, loại bỏ toàn bộ fenced code blocks (` ```...``` `, ` ~~~...~~~ `) và inline code (`` `...` ``) nhằm loại trừ 100% false-positive khi tài liệu markdown có chứa code mẫu hoặc cú pháp wiki giả định.
- **Wiki-links Regex**:
  ```javascript
  /\[\[([^\]|#]+?)(?:#[^\]|]*)?(?:\|[^\]]+)?\]\]/g
  ```
  Trích xuất phần target cốt lõi, tự động bỏ qua phần neo tiêu đề (`#section`) và bí danh hiển thị (`|alias`).
- **Markdown Links Regex**:
  ```javascript
  /(!?)\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\(([^)\s]+?)(?:\s+"[^"]*")?\)/g
  ```
  Bỏ qua hình ảnh (dấu `!`), loại bỏ các giao thức bên ngoài (`http://`, `https://`, `mailto:`, `ftp:`) và neo cục bộ thuần túy (`#`), chỉ giữ lại các liên kết file nội bộ.

### 2.3. Path Resolution Engine
- **Indexing 3 tầng (`buildMarkdownPathIndex`)**:
  - `exact`: Map đường dẫn chữ thường (`folder/sub/note.md`).
  - `byBase`: Map theo tên file kèm phần mở rộng (`note.md`).
  - `markdownByStem`: Map theo tên thân file không có phần mở rộng (`note`).
- **Độ ưu tiên phân giải**:
  1. Với Markdown link chuẩn: Tính toán đường dẫn tương đối từ file cha (`fromPath`), hỗ trợ `../` và `./`.
  2. Fallback cho cả Wiki-link & Markdown link: Tìm kiếm không phân biệt hoa thường theo basename trong danh mục file đã lập chỉ mục.

### 2.4. Graph Data Structure & Visualization
- **Data Model**:
  - `nodes`: `{ id: file.path, name: file.name, folder: file.folder, layer: "note", size: file.size, linkCount: n }`
  - `links`: `{ source: file.path, target: resolved.path, kind: "wikilink"|"mdlink", raw: link.raw, count: 1 }`
- **Simulation**: Tận dụng D3 Force Layout (hoặc SVG Force Simulation) với các lực:
  - `forceLink`: Giữ khoảng cách giữa các file có liên kết trỏ tới nhau.
  - `forceManyBody`: Lực đẩy (charge repulsion) giữa các node để tránh chụm cục.
  - `forceCollide`: Ngăn các node hình tròn và nhãn chữ đè lên nhau.
  - `forceCenter`: Cân bằng tọa độ đồ thị về tâm màn hình.

---

## 3. User Scenarios & Testing

### User Story 1 - Mở Folder Markdown cục bộ (Priority: P1)
**Là một** người dùng quản lý ghi chú cá nhân / tài liệu dự án,  
**Tôi muốn** click nút "Open Folder" và chọn một thư mục bất kỳ trên máy tính,  
**Để** hệ thống tự động quét và nhận diện danh sách các tài liệu Markdown có trong thư mục.

- **Independent Test**: Mở trang `#crm/knowledge`, click "Open Folder", chọn một thư mục mẫu chứa 5 file `.md` phân bổ ở 2 thư mục con. Xác nhận hệ thống hiển thị tổng số file đã quét được mà không gửi dữ liệu lên server.
- **Acceptance Scenarios**:
  1. **Given** người dùng mở `#crm/knowledge`, **When** click "Open Folder", **Then** cửa sổ chọn thư mục hệ thống xuất hiện.
  2. **Given** thư mục có chứa file `.md`, `.txt`, `.png` và thư mục `.git`, **When** quá trình quét hoàn tất, **Then** chỉ các file markdown được lập danh sách phân tích, các thư mục ẩn và nhị phân bị bỏ qua.
  3. **Given** trình duyệt không hỗ trợ File System Access API, **When** click "Open Folder", **Then** hệ thống tự động fallback sang input file dạng `webkitdirectory`.

### User Story 2 - Tự động trích xuất liên kết và hiển thị Graph (Priority: P1)
**Là một** người dùng nghiên cứu tài liệu,  
**Tôi muốn** các liên kết chéo giữa các ghi chú được thể hiện trực quan dưới dạng biểu đồ mạng lưới (Knowledge Graph),  
**Để** tôi nhìn thấy ngay cấu trúc tri thức, các chủ đề trung tâm (hub notes) và các tài liệu độc lập (orphan notes).

- **Independent Test**: Chọn thư mục có các file `index.md`, `arch.md`, `guide.md` trong đó `index.md` liên kết tới `[[arch]]` và `[guide](./guide.md)`. Xác nhận đồ thị vẽ 3 node tròn với 2 cạnh kết nối hướng từ `index` tới `arch` và `guide`.
- **Acceptance Scenarios**:
  1. **Given** các file markdown có chứa `[[wiki-link]]` hoặc `[md-link](path.md)`, **When** quét xong, **Then** đồ thị mạng lưới hiển thị các node nối với nhau bằng đường nối có mũi tên/hướng liên kết.
  2. **Given** một liên kết trỏ tới một file không tồn tại (broken link), **When** render đồ thị, **Then** hệ thống đánh dấu liên kết đó là unresolved (hoặc node ảo có nét đứt) và không gây lỗi crash ứng dụng.
  3. **Given** đồ thị đang hiển thị, **When** người dùng click vào một node, **Then** node đó và các node liên kết trực tiếp cấp 1 được highlight sáng lên, các node khác mờ đi (Blast Radius / Neighborhood Focus).

### User Story 3 - Tương tác và Khám phá Nội dung Node (Priority: P2)
**Là một** người nghiên cứu,  
**Tôi muốn** hover hoặc click vào một node để xem tóm tắt thông tin và đọc nội dung file ghi chú ngay trong dashboard,  
**Để** tôi không phải mở ứng dụng ngoài để tra cứu nội dung.

- **Independent Test**: Click vào một node trên đồ thị; xác nhận thanh bên (Side Drawer / Modal) trượt ra hiển thị tên file, đường dẫn, danh sách inbound/outbound links và toàn văn nội dung Markdown.
- **Acceptance Scenarios**:
  1. **Given** đồ thị đang hiển thị, **When** di chuột (hover) qua một node, **Then** tooltip hiển thị tên file, thư mục cha và số lượng liên kết vào/ra.
  2. **Given** người dùng click đúp hoặc chọn "View Note", **When** modal/drawer mở ra, **Then** nội dung văn bản markdown được hiển thị đầy đủ và có thể cuộn đọc.
  3. **Given** thanh tìm kiếm (Filter bar), **When** người dùng gõ từ khóa, **Then** các node khớp tên sẽ nổi bật và các node không khớp sẽ thu nhỏ hoặc ẩn mờ.

### User Story 4 - Tùy chọn Đồng bộ vào Tini Knowledge Core (Priority: P2)
**Là một** người vận hành Tini Agent,  
**Tôi muốn** có nút bấm chọn lọc "Import to Tini Knowledge Sources" từ folder đã mở,  
**Để** AI agent (Tini) có thể sử dụng các ghi chú này làm bộ nhớ kiến thức (RAG) khi trả lời câu hỏi.

- **Acceptance Scenarios**:
  1. **Given** folder đã được load thành công, **When** người dùng chọn một hoặc tất cả các file và click "Import to Agent", **Then** các file được chuyển thành Knowledge Source chính thức trong cơ sở dữ liệu `state.db` của Tini.

---

## 4. Edge Cases & Error Handling

1. **Thư mục trống hoặc không có file `.md`**: Hiển thị empty state thông báo rõ ràng "No markdown files found in the selected folder".
2. **Circular Dependencies (Vòng lặp liên kết)**: Note A liên kết tới Note B, Note B liên kết tới Note A. Thuật toán D3 Force Simulation phải ổn định, không rơi vào vòng lặp vô tận.
3. **Đường dẫn có ký tự đặc biệt hoặc tiếng Việt có dấu**: Phân giải đường dẫn chính xác qua decode URI / chuẩn hóa Unicode NFC.
4. **Code block chứa cú pháp liên kết giả lập**: Kiểm tra regex link extractor luôn chạy sau khi đã strip toàn bộ block ```...```.
5. **Số lượng file lớn (> 1000 files)**: Chế độ render đồ thị phải tối ưu hiệu năng (giới hạn alpha target của simulation, tắt hoạt ảnh nặng, hoặc gom cụm theo folder).

---

## 5. Requirements

### Functional Requirements
- **FR-001**: Giao diện Knowledge (`#crm/knowledge`) PHẢI có nút điều khiển rõ ràng "Open Local Folder" bên cạnh các nút thêm nguồn hiện tại.
- **FR-002**: Hệ thống PHẢI hỗ trợ File System Access API (`showDirectoryPicker`) và tự động fallback sang thẻ `<input type="file" webkitdirectory>` khi API này không khả dụng.
- **FR-003**: Trình bóc tách liên kết (Link Extractor) PHẢI loại bỏ code block và inline code trước khi phân tích cú pháp liên kết.
- **FR-004**: Trình bóc tách PHẢI hỗ trợ Wiki-links dạng `[[Target]]`, `[[Target#Heading]]`, `[[Target|Alias]]` và Markdown links dạng `[Anchor](./path/to/file.md)`.
- **FR-005**: Bộ phân giải đường dẫn (Resolver) PHẢI ưu tiên phân giải tương đối theo thư mục của file nguồn, sau đó fallback sang tìm kiếm basename không phân biệt chữ hoa/thường.
- **FR-006**: Đồ thị mạng lưới PHẢI được vẽ động bằng công nghệ vector SVG/Canvas, hỗ trợ tương tác thu phóng tiêu điểm (focal zoom) bằng cử chỉ pinch trên trackpad / chuột, kéo rê di chuyển toàn bộ vùng nhìn (canvas pan), và kéo thả định vị từng node (node reposition drag).
- **FR-007**: Đồ thị PHẢI hỗ trợ nhấp chọn node (selection) để làm sáng các liên kết trực thuộc và mờ các node không liên quan.
- **FR-008**: Khi chọn một node, giao diện PHẢI hiển thị bảng chi tiết gồm metadata (tên file, đường dẫn, kích thước, danh sách liên kết vào/ra) và khung đọc nội dung.
- **FR-009**: Hệ thống PHẢI tích hợp bộ lọc tìm kiếm thời gian thực để tìm nhanh các node theo tên file hoặc đường dẫn.
- **FR-010**: Không có bất kỳ dữ liệu file cục bộ nào bị tải lên internet trừ khi người dùng chủ động nhấn nút "Import to Knowledge".
- **FR-011**: Mọi đường liên kết (connections) PHẢI có hoạt ảnh xung ánh sáng (animated light pulses) di chuyển liên tục theo đúng hướng liên kết từ file nguồn đến file đích.

### Non-Functional & Architecture Requirements
- **NFR-001**: Tuân thủ triệt để quy định `CLAUDE.md`: Không thêm dependency npm nặng, không dùng build step phức tạp; tận dụng thư viện có sẵn hoặc script thuần gọn gàng.
- **NFR-002**: Không sử dụng emoji trên bất kỳ bề mặt giao diện nào (theo quy định của repository).
- **NFR-003**: Hiệu năng render đồ thị cho vault quy mô 200–500 file markdown phải đạt tối thiểu 60 FPS khi tương tác drag/zoom.

---

## 6. Success Criteria

- **SC-001**: Thời gian từ khi người dùng chọn thư mục có 50 file markdown đến khi đồ thị mạng lưới xuất hiện hoàn chỉnh là dưới 1.5 giây.
- **SC-002**: Tỷ lệ nhận diện và phân giải chính xác các liên kết wiki-link và markdown link hợp lệ đạt 100% trên bộ test fixture.
- **SC-003**: 100% mã nguồn chạy trực tiếp trên dashboard Tini (`localhost:9000`) mà không yêu cầu build tool bổ sung.
