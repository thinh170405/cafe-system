# Saga Order và Inventory

```mermaid
sequenceDiagram
    participant C as Waiter/Cashier
    participant O as Order
    participant M as Menu
    participant Q as RabbitMQ
    participant I as Inventory
    C->>O: POST /api/orders
    O->>M: GET /menu/products/{id}
    M-->>O: Tên, giá, tùy chọn, trạng thái bán
    O->>O: Lưu đơn PENDING, snapshot, outbox
    O-->>C: 201 PENDING
    O->>Q: order.created
    Q->>I: Kiểm tra và khóa nguyên liệu
    alt Đủ kho
        I->>Q: inventory.reserved
        Q->>O: CONFIRMED, bàn occupied
    else Thiếu kho
        I->>Q: inventory.failed
        Q->>O: REJECTED, phát order.rejected
    end
```

Khi thêm món, Order trả `202` cùng ID thay đổi. Inventory giữ thêm nguyên liệu trước khi Order cập nhật subtotal và snapshot món. Nếu thiếu kho, thay đổi bị từ chối và đơn vẫn giữ các món đã đặt.

Khi nhận `order.cancelled` hoặc `order.rejected`, Inventory ghi dấu kết thúc theo `order_id` trong cùng transaction với thao tác hoàn kho. Nếu yêu cầu giữ kho đến sau dấu kết thúc, Inventory bỏ qua yêu cầu đó.
