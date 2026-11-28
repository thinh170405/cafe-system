# Thanh toán và thông báo

```mermaid
sequenceDiagram
    participant C as Thu ngân
    participant O as Order
    participant Q as RabbitMQ
    participant P as Payment
    participant N as Notification
    O->>Q: order.status_changed (SERVED, total, items)
    Q->>P: Cập nhật order_snapshots
    C->>P: POST /api/payments + Idempotency-Key
    alt Tiền mặt
        P->>P: Hoàn tất + lưu hóa đơn + outbox
    else QR giả lập
        P-->>C: pending và payment_id
        C->>P: POST /api/payments/{id}/qr-callback
        alt completed
            P->>P: Hoàn tất + lưu hóa đơn + outbox
        else failed
            P->>Q: payment.failed
            Q->>O: Đơn vẫn ở SERVED để thử lại
        end
    end
    opt Thanh toán thành công
        P->>Q: payment.completed
        Q->>O: PAID, nhả bàn nếu hết đơn đang hoạt động
        Q->>N: Ghi lịch sử Redis và phát tới kênh floor
        N-->>C: WebSocket thông báo thanh toán
    end
```
