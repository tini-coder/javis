# Tích hợp JEV và đo tốc độ

## User Scenarios & Testing

### User Story 1 - Bật hoặc tắt JEV cho triage (Priority: P1)

Người dùng chọn bật JEV trong `#settings` để Tini dùng JEV phân loại tin nhắn trước khi chọn luồng xử lý. Khi tắt, Tini trở lại cách phân loại hiện tại. Cài đặt được giữ sau khi khởi động lại.

**Why this priority**: Đây là điều kiện để người dùng chủ động thử nghiệm tích hợp và quay lại hành vi cũ.

**Independent Test**: Bật rồi tắt JEV trong Settings, gửi một tin nhắn triage ở mỗi trạng thái, và xác nhận lựa chọn classifier tương ứng mà không ảnh hưởng đến việc tạo câu trả lời hoặc gọi công cụ.

**Acceptance Scenarios**:

1. **Given** JEV đang tắt, **When** người dùng bật JEV và lưu, **Then** các tin nhắn mới dùng JEV cho bước triage và trạng thái bật được giữ sau khi tải lại dashboard.
2. **Given** JEV đang bật, **When** người dùng tắt JEV và lưu, **Then** các tin nhắn mới dùng cách phân loại hiện tại và trạng thái tắt được giữ sau khi tải lại dashboard.
3. **Given** JEV được bật nhưng thiếu thông tin kết nối hoặc dịch vụ không phản hồi, **When** một tin nhắn cần triage, **Then** Tini tiếp tục bằng classifier hiện tại và ghi rõ trong trạng thái lượt chạy rằng đã dùng phương án dự phòng.

### User Story 2 - So sánh tốc độ trước và sau tích hợp (Priority: P1)

Người dùng chạy cùng một bộ tin nhắn thử nghiệm ở chế độ hiện tại và chế độ JEV, rồi xem thời gian phản hồi và kết quả phân loại cạnh nhau. Báo cáo cho thấy chênh lệch thực tế thay vì mặc định JEV nhanh hơn.

**Why this priority**: Đo trực tiếp trên tác vụ của ứng dụng giúp người dùng kiểm chứng mục tiêu tăng tốc mà không nhầm tốc độ classifier với tốc độ toàn lượt.

**Independent Test**: Chạy benchmark ghép cặp ở cả hai chế độ với cùng bộ dữ liệu thử, rồi xác nhận kết quả có số lượt hợp lệ, độ trễ đại diện, kết quả phân loại và mức chênh lệch.

**Acceptance Scenarios**:

1. **Given** có cấu hình kết nối cần thiết, **When** người dùng chạy benchmark với bộ tình huống chuẩn, **Then** dashboard hiển thị kết quả chế độ hiện tại và JEV trên cùng các tình huống.
2. **Given** benchmark hoàn tất ở cả hai chế độ, **When** người dùng xem báo cáo, **Then** báo cáo nêu số mẫu thành công, độ trễ classifier và toàn lượt quick, p50/p95, độ chính xác phân loại, cùng phần trăm chênh lệch độ trễ.
3. **Given** một phía của benchmark lỗi hoặc không hoàn tất, **When** báo cáo được hiển thị, **Then** lỗi và số mẫu bị loại được nêu rõ, không tính mẫu đó như một kết quả thành công.
4. **Given** benchmark chưa chạy được do thiếu thông tin kết nối, **When** người dùng bắt đầu benchmark, **Then** dashboard nêu rõ điều kiện còn thiếu và không hiển thị kết quả tốc độ giả định.

## Edge Cases

- Người dùng bật JEV nhưng chưa cấu hình thông tin truy cập TypeSafe.
- JEV bị chậm, không phản hồi, trả lời sai định dạng hoặc trả lời thiếu trường phân loại.
- Người dùng đổi trạng thái khi benchmark đang chạy; kết quả của một lượt benchmark phải tiếp tục đại diện cho chế độ đã chọn lúc bắt đầu.
- Không có mẫu hợp lệ ở một chế độ hoặc không có ground truth cho một tình huống.
- Người dùng tải lại dashboard sau khi đổi trạng thái; cài đặt phải phản ánh giá trị đã lưu.
- Dịch vụ JEV lỗi không được làm mất tin nhắn hoặc ngăn classifier hiện tại xử lý tiếp.

## Requirements

### Functional Requirements

- **FR-001**: Dashboard MUST cung cấp tùy chọn bật hoặc tắt JEV trong `#settings`.
- **FR-002**: Tini MUST lưu trạng thái JEV và áp dụng thay đổi cho các lượt chat mới mà không yêu cầu khởi động lại ứng dụng.
- **FR-003**: Khi JEV bật, Tini MUST dùng JEV cho bước phân loại đầu vào của triage, không thay thế việc tạo câu trả lời tự do hoặc quyết định gọi công cụ.
- **FR-004**: Khi JEV tắt, Tini MUST giữ nguyên hành vi phân loại hiện tại.
- **FR-005**: Khi JEV không khả dụng hoặc câu trả lời không hợp lệ, Tini MUST tiếp tục bằng classifier hiện tại và chỉ rõ phương án dự phòng trong trạng thái lượt chạy.
- **FR-006**: Dashboard MUST cho phép chạy benchmark trên cùng một bộ tình huống ở chế độ hiện tại và chế độ JEV.
- **FR-007**: Báo cáo benchmark MUST hiển thị số mẫu hợp lệ, p50/p95 của độ trễ classifier và toàn lượt quick, độ chính xác phân loại và phần trăm chênh lệch độ trễ cho mỗi chế độ.
- **FR-008**: Báo cáo benchmark MUST hiển thị lỗi và số mẫu không hợp lệ riêng, không gộp chúng vào kết quả thành công.
- **FR-009**: Dashboard MUST thông báo rõ khi benchmark không thể chạy do thiếu cấu hình hoặc dịch vụ không khả dụng.
- **FR-010**: Benchmark MUST dùng dữ liệu thử nghiệm cố định, không gửi lịch sử chat hoặc dữ liệu cá nhân của người dùng tới dịch vụ benchmark.

### Key Entities

- **Cấu hình JEV**: trạng thái bật/tắt được người dùng lưu; áp dụng cho các lượt chat mới.
- **Tình huống benchmark**: một tin nhắn giả lập cùng kết quả triage mong đợi để so sánh hai chế độ.
- **Kết quả benchmark**: kết quả theo từng chế độ gồm thời gian xử lý, kết quả phân loại, trạng thái hợp lệ và lỗi nếu có.
- **Báo cáo so sánh**: tổng hợp kết quả của cùng bộ tình huống, gồm số mẫu, độ trễ trung vị/p95, độ chính xác và chênh lệch độ trễ.

## Success Criteria

### Measurable Outcomes

- **SC-001**: Người dùng có thể bật hoặc tắt JEV và xác nhận trạng thái mới được giữ sau khi tải lại dashboard trong một lần thử.
- **SC-002**: 100% tin nhắn mới sau khi lưu trạng thái bật dùng JEV cho triage nếu dịch vụ sẵn sàng; 100% tin nhắn mới sau khi tắt dùng classifier hiện tại.
- **SC-003**: Một lượt benchmark hoàn tất hiển thị kết quả ghép cặp cho tất cả tình huống hợp lệ, gồm p50/p95 của classifier và toàn lượt quick, độ chính xác và phần trăm chênh lệch độ trễ cho cả hai chế độ.
- **SC-004**: 100% lỗi JEV và mẫu benchmark không hợp lệ được nhận diện riêng, không được trình bày như kết quả thành công.
- **SC-005**: Benchmark xác định được JEV nhanh hơn hay chậm hơn trên bộ tình huống đã chọn mà không khẳng định trước một mức tăng tốc.

## Assumptions

- JEV đảm nhiệm quyết định triage có cấu trúc ở đầu lượt; Tini vẫn dùng luồng hiện tại để tạo câu trả lời và xử lý công cụ.
- Chế độ hiện tại là đường chuẩn để đối chiếu khi JEV bật. Benchmark giữ nguyên bộ tình huống và các phần xử lý còn lại để cô lập ảnh hưởng của classifier.
- Kết quả benchmark là phép đo thực nghiệm phụ thuộc mạng và nhà cung cấp, không phải cam kết rằng mọi lượt chat sẽ nhanh hơn.
- Bộ tình huống benchmark dùng dữ liệu giả lập và nhãn kỳ vọng có thể kiểm tra tự động.
- Benchmark đo luồng hội thoại ngắn được triage vào nhánh trả lời nhanh. Nó không đại diện cho lượt cần công cụ, bộ nhớ hoặc vòng lặp đầy đủ.

## Verbatim Constraints

- `#settings`
- `JEV`
