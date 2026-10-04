# Research: Tích hợp JEV và đo tốc độ

## Quyết định 1: Dùng JEV chỉ cho quyết định triage có cấu trúc

**Decision**: Gắn JEV vào classifier của triage graph. Khi JEV được bật, graph chạy cho tin nhắn mới dù cờ graph workflow hiện tại đang tắt. Khi JEV tắt, cờ graph hiện tại tiếp tục quyết định dùng graph hay vòng lặp cổ điển.

**Rationale**: JEV nhận state cùng câu hỏi kiểu Choice/Score/Noul và trả lời có cấu trúc. Tini đã có graph triage phân tuyến `quick` hoặc `full`; thay phần phân loại giữ nguyên câu trả lời nhanh và vòng lặp đầy đủ. Cách này làm công tắc mới tự hoạt động, đồng thời không đổi đường chạy mặc định khi JEV tắt.

**Alternatives considered**: Dùng JEV để viết câu trả lời tự do hoặc điều khiển công cụ. Cách đó không khớp với API quyết định có cấu trúc của TypeSafe và mở rộng phạm vi không cần thiết. Chỉ kích hoạt JEV khi graph workflows đã bật cũng khiến công tắc JEV không có tác dụng mặc định trên cài đặt thường.

## Quyết định 2: Dùng kết nối HTTP hiện có, không thêm SDK

**Decision**: Tách một helper HTTP dùng chung trong `tini/jev.py`. Helper dùng thư viện chuẩn, `TYPESAFE_API_KEY` và endpoint hiện có; JEV arena cùng triage dùng chung lời gọi và chuẩn hóa câu trả lời. Gửi khóa cấu hình thật nhưng không ghi khóa vào kết quả hoặc log.

**Rationale**: Repository đã dùng `urllib` cho lời gọi JEV và policy ưu tiên thư viện chuẩn. Một helper dùng chung tránh nhân đôi xác thực và xử lý lỗi. Quick start TypeSafe xác nhận endpoint, header xác thực và schema yêu cầu `state`, model `jev-latest`, cùng các câu hỏi có kiểu.

**Alternatives considered**: Giữ lời gọi HTTP tách biệt trong arena và graph, hoặc thêm `typesafe-sdk` làm dependency mặc định. Hai caller cần cùng xác thực và schema; một adapter nhỏ dùng chung vừa tránh trùng code vừa không tăng footprint như SDK.

## Quyết định 3: Giữ một điểm sở hữu cho trạng thái classifier đang chạy

**Decision**: Thêm cờ JEV vào `Settings`, lưu giống các cờ hiện có, rồi rebuild agent dashboard sau khi lưu setting bằng `browser_agent.rebuild()`. Giữ cơ chế swap agent để agent mới nhận cấu hình trong khi session được giữ lại.

**Rationale**: `Tini` giữ `Settings` từ lúc khởi tạo. Chỉ cập nhật `os.environ` không thay đổi agent đang chạy. `browser_agent.rebuild()` đã bảo toàn session và giữ agent cũ nếu tạo agent mới thất bại.

**Alternatives considered**: Chỉ đổi biến môi trường và đợi restart dashboard. Việc này không đáp ứng thay đổi tức thời. Đổi trực tiếp field trên singleton đang chạy sẽ bỏ qua cơ chế rebuild/khóa hiện có và làm nhiều caller sở hữu cùng trạng thái.

## Quyết định 4: Đo cùng đường chạy ứng dụng, không so riêng API

**Decision**: Thêm benchmark ứng dụng dùng các tin nhắn tổng hợp cố định cho đường `quick` an toàn. Mỗi chế độ chạy cùng graph, model trả lời và input; chỉ classifier thay đổi. Báo riêng thời gian classifier và end-to-end, cùng p50/p95 và độ chính xác. Mỗi mẫu lỗi được đánh dấu và loại khỏi thống kê thành công.

**Rationale**: JEV arena hiện có chỉ đo hai lời gọi evaluator state-only, không đo đường đi qua app hay thời gian trả lời. Benchmark cùng đường graph cho biết classifier nhanh hơn hay chậm hơn và tác động thực lên một lượt app. Tin nhắn benchmark chỉ đi vào nhánh quick, không thực hiện thao tác công cụ.

**Alternatives considered**: Tái dùng nguyên benchmark hiện có. Số đo đó không bao gồm graph hoặc câu trả lời của Tini, vì vậy không kiểm chứng được tốc độ ứng dụng mà người dùng yêu cầu. Chạy tin nhắn thật qua tool-using loop có thể gây tác dụng phụ; bộ synthetic quick-path tránh rủi ro đó.

## Quyết định 5: Tách app benchmark khỏi benchmark model hiện hành

**Decision**: Giữ `/api/jev-arena/stream` cho so sánh JEV và baseline state-only. Thêm route streaming riêng cho benchmark ứng dụng, và hiển thị tính năng benchmark ở trang JEV hiện hữu.

**Rationale**: Hai phép đo có phạm vi và ý nghĩa khác nhau. Tách chúng ngăn kết quả model-level bị nhầm thành số đo end-to-end, đồng thời giữ tương thích với các caller hiện hữu.

**Alternatives considered**: Đổi ý nghĩa route JEV stream hiện hữu. Cách đó phá hợp đồng đã được dashboard và deterministic evals ghim.

## Tài liệu đã tham khảo

- TypeSafe AI, [Introduction](https://docs.typesafe.ai/introduction): System One xử lý state và câu hỏi có kiểu, các câu hỏi được xử lý song song.
- TypeSafe AI, [Quick start](https://docs.typesafe.ai/introduction/quickstart): API request, xác thực, model mặc định và schema trả lời.
- Mã dự án: `tini/graph/workflows/triage.py`, `tini/app.py`, `tini/ops/settings_api.py`, `tini/ops/browser_agent.py`, `tini/ops/jev_arena.py`, và deterministic evals tương ứng.
