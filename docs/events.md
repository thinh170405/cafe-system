# Event Giai đoạn 1–3

Menu phát `product.updated` lên exchange topic durable `cafe.events` khi giá hoặc trạng thái bán thay đổi. Routing key trùng tên event. Envelope phiên bản 1 truyền `event_id`, `occurred_at`, `correlation_id`, `producer` và payload gồm `product_id`, `is_available`, `base_price`.

Kiến trúc và danh sách sự kiện hiện có được tóm tắt trong [đặc tả theo hiện trạng](CAFE_MICROSERVICE_SPEC.md#6-sự-kiện-vận-hành-và-kiểm-thử).

## Saga đặt món

Order và Inventory lưu envelope vào outbox trong cùng transaction với dữ liệu nghiệp vụ. Relay gửi lên RabbitMQ và đánh dấu đã publish sau xác nhận từ broker. Consumer lưu `event_id` trong cùng transaction với các thay đổi để xử lý an toàn khi broker gửi lại.

- `order.items_added` mang `change_id`. Inventory phản hồi qua `inventory.reserved` hoặc `inventory.failed` với cùng `change_id`.
- `inventory.reserved` chỉ giữ lượng nguyên liệu theo công thức. `order.status_changed` sang `PREPARING` làm Inventory ghi tiêu hao định mức một lần. Kiểm kho ghi số thực đếm và chênh lệch để hiệu chỉnh tồn sổ sách.
- `order.cancelled` và `order.rejected` kết thúc reservation. Inventory lưu dấu kết thúc theo `order_id` để xử lý event đến sai thứ tự.
- Consumer xử lý lần đầu và thử lại tối đa ba lần sau 1, 2 và 4 giây khi handler lỗi. Nếu cả bốn lần đều lỗi, RabbitMQ chuyển message sang `cafe.dead_letter`. Envelope không hợp lệ được chuyển thẳng sang DLQ.

## Thanh toán

Queue `payment.order_events` nhận `order.status_changed` để cập nhật số tiền, danh sách món và trạng thái. Migration của Order đưa các event trạng thái còn lưu trong outbox vào hàng gửi lại để Payment nhận được các đơn tạo từ giai đoạn trước. Payment bỏ qua event trùng hoặc trạng thái cũ.

Payment lưu hóa đơn và `payment.completed` vào cùng transaction. Callback thất bại phát `payment.failed`. Notification nhận các event cần hiển thị qua queue `notification.events`. Redis ghi event ID, cập nhật lịch sử 50 tin và publish đến các WebSocket đã đăng ký trong cùng một Lua script.
