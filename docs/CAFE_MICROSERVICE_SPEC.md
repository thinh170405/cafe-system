# Hệ thống quản lý quán Cafe: Microservice với FastAPI

> Tài liệu đặc tả và kế hoạch triển khai cho đồ án cuối kỳ môn Kiến trúc hướng dịch vụ.
> Đây là **nguồn sự thật duy nhất** (single source of truth) của dự án. Mọi thay đổi về kiến trúc, API, event phải cập nhật tại đây.

---

## 1. Tổng quan

### 1.1 Mục tiêu
Xây dựng hệ thống quản lý quán cafe theo kiến trúc microservice, hỗ trợ trọn luồng: **gọi món → pha chế → thanh toán**, kèm quản lý kho nguyên liệu và thông báo real-time.

### 1.2 Vai trò người dùng
| Vai trò | Quyền chính |
|---|---|
| `admin` | Toàn quyền: quản lý user, menu, kho, xem báo cáo |
| `cashier` (thu ngân) | Tạo/sửa đơn, thanh toán, xem bàn |
| `waiter` (phục vụ) | Chọn bàn, gọi món, xem trạng thái đơn |
| `barista` (pha chế) | Xem đơn mới, cập nhật trạng thái pha chế |

### 1.3 Điểm nhấn kỹ thuật (để bảo vệ)
1. API Gateway (Traefik) + xác thực tập trung bằng ForwardAuth/JWT
2. Giao tiếp đồng bộ (REST) và bất đồng bộ (RabbitMQ)
3. **Saga pattern** (choreography) cho luồng đặt món ↔ trừ kho
4. **Idempotency** cho thanh toán và consumer
5. **Circuit Breaker + Retry** khi gọi service khác
6. **Database per service**
7. Real-time bằng WebSocket
8. Observability: Prometheus + Grafana, structured log có correlation-id
9. Đóng gói Docker Compose: `docker compose up` là chạy toàn hệ thống

### 1.4 Phạm vi
**Bắt buộc (MVP):** auth, menu, order, inventory, payment, notification.
**Nếu còn thời gian:** report-service, loyalty/khuyến mãi, OpenTelemetry + Jaeger.
**Không làm:** chấm công, nhân sự, thanh toán thật, ứng dụng mobile.

---

## 2. Công nghệ

| Hạng mục | Lựa chọn |
|---|---|
| Ngôn ngữ / framework | Python 3.12, FastAPI, Pydantic v2 |
| ORM / migration | SQLAlchemy 2.0 (async) + asyncpg, Alembic |
| Database | PostgreSQL 16 (1 instance, mỗi service 1 database riêng) |
| Cache | Redis 7 (cache menu, lưu trạng thái WebSocket nếu cần) |
| Message broker | RabbitMQ 3 (management) + FastStream (hoặc aio-pika) |
| API Gateway | Traefik v3 |
| HTTP client | httpx (async) |
| Resilience | pybreaker (circuit breaker), tenacity (retry) |
| Auth | JWT (PyJWT), bcrypt (passlib) |
| Monitoring | prometheus-fastapi-instrumentator, Prometheus, Grafana |
| Test | pytest, pytest-asyncio, httpx AsyncClient, Locust (load test) |
| Lint / format | ruff, (tùy chọn) mypy |
| Frontend | React + Vite (hoặc HTML/JS thuần nếu thiếu thời gian) |
| Triển khai | Docker, Docker Compose |
| CI | GitHub Actions (lint + test) |

---

## 3. Kiến trúc tổng thể

```
        Client (POS web / Màn hình bar)
                    │
             Traefik (Gateway)
     ┌──────────────┴───────────────┐
     │ ForwardAuth → auth-service   │  (xác thực JWT, gắn header X-User-Id, X-User-Role)
     └──────────────┬───────────────┘
 ┌────────┬─────────┼─────────┬────────────┬─────────┬──────────────┐
 auth    menu     order   inventory     payment   notification
 :8001   :8002    :8003    :8004         :8005      :8006
  │       │        │         │             │          │
 PG     PG+Redis   PG        PG            PG      Redis/WS
                   └────────── RabbitMQ (topic exchange: cafe.events) ──────────┘
```

### 3.1 Nguyên tắc
- Mỗi service **sở hữu dữ liệu riêng**, không truy cập DB của service khác, không dùng khóa ngoại xuyên service.
- Service gọi nhau qua **tên container** (Docker DNS đóng vai trò service discovery).
- Không import code trực tiếp giữa các service. Contract chia sẻ qua tài liệu này.
- Mọi event có **envelope chuẩn** và consumer phải **idempotent**.

### 3.2 Giao tiếp
| Kiểu | Dùng cho |
|---|---|
| Đồng bộ (REST/httpx) | order → menu (lấy giá, kiểm tra món còn bán) |
| Bất đồng bộ (RabbitMQ) | Mọi luồng còn lại (kho, thông báo, thanh toán, trạng thái đơn) |
| WebSocket | notification-service → màn hình bar / POS |

### 3.3 Xác thực qua Gateway
1. Client gửi `Authorization: Bearer <jwt>` tới gateway.
2. Traefik ForwardAuth gọi `GET auth-service:8000/auth/verify`.
3. Hợp lệ → auth-service trả 200 kèm header `X-User-Id`, `X-User-Role`; Traefik chuyển tiếp các header này xuống service đích.
4. Service đích tin tưởng header (chỉ nhận traffic từ mạng nội bộ) và tự kiểm tra role bằng dependency `require_roles(...)`.
5. Các route công khai: `/api/auth/login`, `/api/auth/register` (hoặc chỉ admin tạo user), `/health`.

JWT claims: `sub` (user id), `role`, `exp`, `iat`. Access token 30 phút, refresh token 7 ngày.

---

## 4. Đặc tả từng service

> Quy ước chung: mỗi service chạy cổng nội bộ `8000` trong container; map ra host theo bảng ở mục 9. Mọi service có `GET /health` và `GET /metrics`.

### 4.1 auth-service
**Trách nhiệm:** quản lý user, đăng nhập, cấp JWT, xác thực cho gateway.

**Bảng `users`**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | UUID PK | |
| username | varchar unique | |
| password_hash | varchar | bcrypt |
| full_name | varchar | |
| role | enum(admin, cashier, waiter, barista) | |
| is_active | bool | default true |
| created_at | timestamptz | |

**API**
| Method | Path | Quyền | Mô tả |
|---|---|---|---|
| POST | `/auth/login` | public | Trả access + refresh token |
| POST | `/auth/refresh` | public | Đổi refresh → access |
| GET | `/auth/verify` | nội bộ (ForwardAuth) | Xác thực token, trả header user |
| GET | `/auth/me` | any | Thông tin user hiện tại |
| POST | `/users` | admin | Tạo user |
| GET | `/users` | admin | Danh sách user |
| PATCH | `/users/{id}` | admin | Sửa role/trạng thái |

Seed sẵn 1 tài khoản `admin` khi khởi động lần đầu (đọc từ biến môi trường).

### 4.2 menu-service
**Trách nhiệm:** danh mục, món, giá, tùy chọn (size/topping), bật/tắt món.

**Bảng**
- `categories(id, name, sort_order)`
- `products(id, category_id, name, description, base_price, image_url, is_available, created_at)`
- `product_options(id, product_id, type enum(size, topping), name, extra_price)`

**API**
| Method | Path | Quyền | Mô tả |
|---|---|---|---|
| GET | `/menu/categories` | any | |
| GET | `/menu/products` | any | Lọc `category_id`, `available`; **cache Redis** TTL 60s |
| GET | `/menu/products/{id}` | any / nội bộ | Order-service dùng để lấy giá |
| POST/PUT/DELETE | `/menu/products...` | admin | Ghi → xóa cache |
| PATCH | `/menu/products/{id}/availability` | admin, cashier | Bật/tắt món nhanh |

**Event phát:** `product.updated` (khi đổi giá/trạng thái, để invalidate cache nếu cần).
**Event nghe:** `stock.depleted` từ inventory → tự đặt `is_available=false` cho các món phụ thuộc nguyên liệu đó (tùy chọn, nếu còn thời gian).

### 4.3 order-service
**Trách nhiệm:** bàn, đơn hàng, trạng thái đơn, điều phối saga đặt món.

**Bảng**
- `tables(id, name, zone, status enum(free, occupied, reserved))`
- `orders(id, table_id, status, subtotal, note, created_by, created_at, updated_at)`
- `order_items(id, order_id, product_id, product_name, unit_price, quantity, options_json, note)`: **snapshot tên + giá** tại thời điểm đặt
- `outbox(id, event_type, payload, created_at, published_at)`: Outbox pattern (khuyến nghị)
- `processed_events(event_id PK, processed_at)`: chống xử lý trùng

**Máy trạng thái đơn**
```
PENDING ──(inventory.reserved)──▶ CONFIRMED ──▶ PREPARING ──▶ READY ──▶ SERVED ──(payment.completed)──▶ PAID
   │                                  │
   └─(inventory.failed)─▶ REJECTED    └─(huỷ bởi cashier/admin)─▶ CANCELLED (phát inventory release)
```
- `PENDING`: vừa tạo, chờ kho xác nhận
- `CONFIRMED`: kho đã giữ nguyên liệu; bàn → `occupied`; thông báo bar
- `PREPARING` / `READY`: barista cập nhật
- `SERVED`: phục vụ đã mang ra
- `PAID`: đã thanh toán; bàn → `free`

**API**
| Method | Path | Quyền | Mô tả |
|---|---|---|---|
| GET | `/tables` | any | Danh sách bàn + trạng thái |
| POST/PATCH | `/tables...` | admin | Quản lý bàn |
| POST | `/orders` | waiter, cashier | Tạo đơn (body: table_id, items[]) |
| GET | `/orders` | any | Lọc `status`, `table_id` |
| GET | `/orders/{id}` | any | Chi tiết |
| POST | `/orders/{id}/items` | waiter, cashier | Yêu cầu thêm món khi PENDING/CONFIRMED, trả 202 cùng ID thay đổi. Chỉ áp dụng món sau khi kho xác nhận. |
| PATCH | `/orders/{id}/status` | theo vai trò | Chuyển trạng thái hợp lệ |
| POST | `/orders/{id}/cancel` | cashier, admin | Hủy đơn |

**Luồng tạo đơn:**
1. Validate bàn tồn tại và không bị khóa.
2. Gọi menu-service (httpx + circuit breaker + retry) để lấy giá và kiểm tra `is_available`. Nếu menu-service chết → trả 503 kèm thông báo rõ ràng (hoặc dùng giá cache cục bộ nếu muốn degrade).
3. Lưu `orders` (PENDING) + `order_items` + `outbox(order.created)` trong **một transaction**.
4. Worker outbox publish event lên RabbitMQ.

**Event phát:** `order.created`, `order.items_added`, `order.confirmed`, `order.rejected`, `order.status_changed`, `order.cancelled`, `order.ready`
**Event nghe:** `inventory.reserved`, `inventory.failed`, `payment.completed`, `payment.failed`

### 4.4 inventory-service
**Trách nhiệm:** nguyên liệu, công thức món, giữ/trừ/hoàn kho, cảnh báo sắp hết.

**Bảng**
- `ingredients(id, name, unit, stock_quantity, min_stock)`
- `recipes(id, product_id, ingredient_id, quantity)`: lượng nguyên liệu cho 1 đơn vị món
- `stock_reservations(id, order_id, status enum(reserved, committed, released), created_at)`
- `stock_reservation_items(reservation_id, ingredient_id, quantity)`
- `stock_movements(id, ingredient_id, type enum(import, consume, release, adjust), quantity, ref, created_at)`
- `processed_events(event_id PK, processed_at)`

**API**
| Method | Path | Quyền | Mô tả |
|---|---|---|---|
| GET/POST/PUT | `/inventory/ingredients` | admin | Quản lý nguyên liệu |
| POST | `/inventory/ingredients/{id}/import` | admin | Nhập kho |
| GET/PUT | `/inventory/recipes/{product_id}` | admin | Xem/sửa công thức |
| GET | `/inventory/low-stock` | admin, cashier | Danh sách sắp hết |

**Xử lý `order.created` (consumer):**
1. Kiểm tra `processed_events` (bỏ qua nếu đã xử lý).
2. Tính tổng nguyên liệu cần = Σ (recipe × quantity) cho từng món.
3. Trong 1 transaction, khóa dòng (`SELECT ... FOR UPDATE`) các ingredient liên quan: đủ → trừ kho, tạo reservation `reserved`, phát `inventory.reserved`; thiếu → phát `inventory.failed` (kèm danh sách nguyên liệu thiếu).
4. Nếu sau khi trừ có nguyên liệu ≤ `min_stock` → phát `stock.low`.

**Event nghe:** `order.created`, `order.cancelled` (hoàn kho: reservation → `released`), `order.rejected` (đánh dấu kết thúc, hoàn giữ kho nếu đã trừ và bỏ qua yêu cầu giữ kho đến muộn), `order.items_added` (giữ thêm nguyên liệu).
**Event phát:** `inventory.reserved`, `inventory.failed`, `stock.low`

### 4.5 payment-service
**Trách nhiệm:** hóa đơn, thanh toán tiền mặt, QR giả lập và QR qua VNPAY Sandbox, idempotency.

**Bảng**
- `payments(id, order_id, amount, method enum(cash, qr), status enum(pending, completed, failed), idempotency_key unique, paid_by, created_at)`
- `invoices(id, order_id, payment_id, total, issued_at)`: snapshot nội dung hóa đơn (items dạng JSON)
- `order_snapshots(order_id, total, items_json, status)`: bản sao tối thiểu từ event `order.status_changed` để biết số tiền cần thu (tránh gọi sync sang order-service)

**API**
| Method | Path | Quyền | Mô tả |
|---|---|---|---|
| POST | `/payments` | cashier, admin | **Bắt buộc header `Idempotency-Key`**. Body: order_id, method |
| GET | `/payments` | cashier, admin | Lịch sử giao dịch của thu ngân đang đăng nhập; admin xem toàn quán. Tham số tùy chọn `day` (YYYY-MM-DD, giờ Việt Nam), `page` (từ 1), `page_size` (1–100, mặc định 20). |
| GET | `/payments/{id}` | cashier, admin | |
| GET | `/invoices/{order_id}` | cashier, admin | |
| POST | `/payments/{id}/qr-callback` | public (giả lập) | Mô phỏng ngân hàng xác nhận QR |

**Idempotency:** cùng `Idempotency-Key` → trả lại kết quả cũ, không tạo thanh toán mới. Ràng buộc unique trên DB là lớp bảo vệ cuối.

Lịch sử trả `items` (các trường của giao dịch cùng `recorded_at`), `total_count`, `cash_received`, `qr_received`, `total_received`. Tổng tiền tính trên mọi trang của kỳ đã chọn và chỉ cộng giao dịch `completed`. Giao dịch có hóa đơn dùng thời điểm lập hóa đơn, các lượt đang chờ hoặc thất bại dùng thời điểm tạo giao dịch. Bỏ `day` để lấy toàn bộ thời gian.
**Event phát:** `payment.completed`, `payment.failed`
**Event nghe:** `order.status_changed` (cập nhật snapshot)

**Quyết định triển khai Giai đoạn 3**
- Khi đơn `SERVED`, tiền mặt hoàn tất ngay. QR giả lập tạo giao dịch `pending`; callback công khai nhận JSON `{"status":"completed"}` hoặc `{"status":"failed"}`. Callback lặp lại trả kết quả đã ghi nhận. Chỉ giao dịch hoàn tất mới tạo hóa đơn.
- Một đơn có tối đa một giao dịch `pending` hoặc `completed`. Cùng key và cùng nội dung trả giao dịch đã tạo. Dùng lại key với nội dung khác trả 409. Sau `failed`, đơn vẫn `SERVED` và cho phép thử bằng key mới.

**Mở rộng VNPAY Sandbox**

- Thu ngân hoặc admin gọi `POST /payments` với `{"order_id":"<uuid>","method":"qr","provider":"vnpay"}`. Số tiền lấy từ snapshot của đơn đã phục vụ. Service lưu `payments.provider` và `payments.checkout_url`. Kết quả tạo và xem chi tiết trả hai trường này. Giao dịch cũ có provider null. Lịch sử trả provider để phân biệt hai phương thức QR.
- Checkout sử dụng PAY 2.1.0, `VNPAYQR`, HMAC-SHA512, thời gian GMT+7, thời hạn 15 phút và mã tham chiếu là ID giao dịch bỏ dấu gạch ngang. Mã QR xuất hiện trên trang VNPAY. Gửi lại cùng key, đơn, method và provider trả cùng giao dịch.
- `GET /payments/vnpay/config` trả `{"enabled":true|false}`. `GET /payments/orders/{order_id}/active` cho phép mở lại giao dịch từ quầy khác. Cả hai yêu cầu vai trò cashier hoặc admin.
- Hai route công khai mới là `GET /payments/vnpay/ipn` và `GET /payments/vnpay/return`. IPN xác minh chữ ký, mã website, tham chiếu, số tiền và trạng thái giao dịch. Return hiển thị hướng dẫn quay lại quầy. Callback giả lập chỉ xử lý QR có provider null.
- Khi IPN đến muộn, cashier hoặc admin có thể gọi `POST /payments/{id}/reconcile` để truy vấn QueryDr. POS đọc trạng thái tại quán mỗi 3 giây trong khi hộp thanh toán VNPAY đang mở. Chỉ phản hồi đã xác minh, đúng số tiền và có kết quả cuối cùng mới kết thúc lượt thu. Giao dịch đang xử lý hoặc chưa có kết quả vẫn ở trạng thái pending.
- IPN trùng và tra soát đồng thời dùng khóa trên cùng bản ghi. Giao dịch thành công ghi một hóa đơn và một sự kiện outbox trong cùng transaction, giữ `method=qr` trong sự kiện. Tiền VNPAY Sandbox xuất hiện trong tổng QR của dữ liệu demo.

### 4.6 notification-service
**Trách nhiệm:** đẩy thông báo real-time qua WebSocket.

**API**
| Giao thức | Path | Mô tả |
|---|---|---|
| WS | `/notifications/ws?token=<jwt>&channel=bar` | Kênh `bar` (barista), `floor` (phục vụ/thu ngân), `admin` |
| GET | `/notifications/recent?channel=` | Lấy 50 thông báo gần nhất (Redis list) để màn hình mới mở không bị trống |

**Event nghe → hành động:**
| Event | Gửi tới kênh | Nội dung |
|---|---|---|
| `order.confirmed` | `bar` | Đơn mới cần pha chế |
| `order.ready` | `floor` | Đơn bàn X đã xong, mang ra |
| `order.rejected` | `floor` | Đơn bị từ chối: hết nguyên liệu |
| `stock.low` | `admin`, `floor` | Cảnh báo sắp hết nguyên liệu |
| `payment.completed` | `floor` | Đã thanh toán đơn {order_id} |

Quyền kênh: barista đọc `bar`; cashier và waiter đọc `floor`; admin đọc cả ba kênh. Quyền áp dụng cho cả WebSocket và lịch sử.

Lưu ý: WebSocket không đi qua ForwardAuth theo cách thông thường nên xác thực bằng query param `token` và tự verify JWT (chung secret hoặc gọi `/auth/verify`).

---

## 5. Event contract

### 5.1 Hạ tầng
- Exchange: `cafe.events` (type `topic`, durable)
- Routing key = tên event (ví dụ `order.created`)
- Mỗi service consumer có **queue riêng** (ví dụ `inventory.order_events`), bind theo routing key cần nghe
- Dead-letter exchange `cafe.dlx` + queue `cafe.dead_letter` cho message lỗi quá số lần retry (3 lần)

### 5.2 Envelope chuẩn
```json
{
  "event_id": "uuid",
  "event_type": "order.created",
  "occurred_at": "2026-01-01T10:00:00Z",
  "correlation_id": "uuid",
  "producer": "order-service",
  "version": 1,
  "payload": { }
}
```
`correlation_id` được sinh ở gateway/request đầu tiên (header `X-Correlation-Id`) và truyền xuyên suốt log + event.

### 5.3 Danh mục event
| Event | Producer | Consumer | Payload |
|---|---|---|---|
| `order.created` | order | inventory | `order_id, table_id, items[{product_id, quantity}]` |
| `order.items_added` | order | inventory | `order_id, change_id, items[{product_id, quantity}]` |
| `inventory.reserved` | inventory | order | `order_id`, thêm `change_id` khi phản hồi `order.items_added` |
| `inventory.failed` | inventory | order | `order_id, reason, missing[{ingredient_id, name, required, available}]`, thêm `change_id` khi phản hồi `order.items_added` |
| `order.confirmed` | order | notification | `order_id, table_id, table_name, items[{name, quantity, options}]` |
| `order.rejected` | order | inventory, notification | `order_id, table_name, reason` |
| `order.status_changed` | order | payment, notification | `order_id, old_status, new_status, total, items[]` |
| `order.ready` | order | notification | `order_id, table_name` |
| `order.cancelled` | order | inventory, notification | `order_id` |
| `payment.completed` | payment | order, notification | `order_id, payment_id, amount, method` |
| `payment.failed` | payment | order, notification | `order_id, reason` |
| `stock.low` | inventory | notification | `ingredient_id, name, stock_quantity, min_stock` |
| `product.updated` | menu | (tùy chọn) | `product_id, is_available, base_price` |

### 5.4 Quy tắc consumer
- Kiểm tra `event_id` trong `processed_events` trước khi xử lý → **idempotent**.
- Chỉ `ack` sau khi xử lý thành công. Khi handler lỗi tạm thời, thử lại tối đa 3 lần sau 1, 2 và 4 giây. Nếu lần xử lý đầu tiên và cả 3 lần thử lại đều lỗi, chuyển sang dead letter.
- Thứ tự không được đảm bảo tuyệt đối: handler phải kiểm tra trạng thái hiện tại hợp lệ trước khi chuyển.

---

## 6. Các luồng chính (sequence)

### 6.1 Đặt món thành công
```
Waiter → Gateway → Order: POST /orders
Order → Menu: GET /menu/products/{id}   (lấy giá, kiểm tra còn bán)
Order: lưu PENDING + outbox(order.created)
Order ──order.created──▶ Inventory
Inventory: kiểm tra + trừ kho
Inventory ──inventory.reserved──▶ Order
Order: PENDING → CONFIRMED, bàn → occupied, outbox(order.confirmed)
Order ──order.confirmed──▶ Notification ──WS──▶ Màn hình bar
```

### 6.2 Đặt món thất bại (hết nguyên liệu): Saga bù trừ
```
Inventory: không đủ nguyên liệu → không trừ gì
Inventory ──inventory.failed──▶ Order
Order: PENDING → REJECTED (bàn giữ nguyên trạng thái)
Order ──order.rejected──▶ Notification ──WS──▶ Phục vụ
```

### 6.3 Pha chế
```
Barista: PATCH /orders/{id}/status → PREPARING → READY
Order ──order.ready──▶ Notification ──WS──▶ Phục vụ ("Bàn 3 xong rồi")
Waiter: PATCH → SERVED
```

### 6.4 Thanh toán
```
Cashier: POST /payments (Idempotency-Key)
Payment: kiểm tra order SERVED (theo snapshot), tạo payment completed + invoice
Payment ──payment.completed──▶ Order: SERVED → PAID, bàn → free
Payment ──payment.completed──▶ Notification
```

### 6.5 Hủy đơn
```
Cashier: POST /orders/{id}/cancel
Order: → CANCELLED, bàn → free (nếu không còn đơn khác)
Order ──order.cancelled──▶ Inventory: hoàn kho (reservation → released)
```

### 6.6 Kịch bản chịu lỗi (dùng để demo)
- **menu-service down:** circuit breaker mở sau 5 lần lỗi liên tiếp → order trả 503 nhanh, không treo; khi menu sống lại breaker tự đóng (half-open).
- **inventory-service down:** event `order.created` nằm trong queue; khi service lên lại sẽ xử lý, đơn vẫn `PENDING` trong thời gian đó. Có job quét đơn PENDING quá 2 phút → chuyển `REJECTED` (timeout saga).
- **RabbitMQ down tạm thời:** nhờ outbox, event không mất, được gửi lại khi broker sống.

---

## 7. Cấu trúc thư mục

```
cafe-system/
├── README.md
├── docs/
│   ├── CAFE_MICROSERVICE_SPEC.md     # file này
│   ├── architecture.png
│   ├── events.md
│   └── sequence/
├── docker-compose.yml
├── docker-compose.override.yml       # cấu hình dev (mount code, reload)
├── .env.example
├── gateway/
│   └── traefik/
│       ├── traefik.yml
│       └── dynamic.yml
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/
│       ├── provisioning/
│       └── dashboards/
├── infra/
│   └── postgres/
│       └── init-databases.sql        # tạo DB: auth_db, menu_db, order_db, inventory_db, payment_db
├── services/
│   ├── auth-service/
│   ├── menu-service/
│   ├── order-service/
│   ├── inventory-service/
│   ├── payment-service/
│   └── notification-service/
│       ├── app/
│       │   ├── main.py
│       │   ├── core/              # config, security, logging, database
│       │   ├── api/               # routers (v1)
│       │   ├── models/            # SQLAlchemy models
│       │   ├── schemas/           # Pydantic schemas
│       │   ├── services/          # business logic
│       │   ├── repositories/      # truy cập DB
│       │   ├── events/            # publisher, consumers, schemas event
│       │   └── clients/           # httpx client tới service khác (kèm breaker)
│       ├── alembic/
│       ├── alembic.ini
│       ├── tests/
│       ├── Dockerfile
│       └── requirements.txt
├── frontend/
│   ├── pos/                       # màn hình thu ngân / phục vụ
│   └── bar/                       # màn hình pha chế
├── tests/
│   ├── e2e/                       # kịch bản end-to-end chạy trên compose
│   └── load/locustfile.py
└── .github/workflows/ci.yml
```

---

## 8. Quy ước lập trình

- **Đặt tên:** snake_case (Python), kebab-case (tên service/thư mục), event `domain.action_past_tense`.
- **Phân tầng:** router (mỏng) → service (nghiệp vụ) → repository (DB). Router không chứa logic.
- **Config:** `pydantic-settings`, đọc từ biến môi trường; không hard-code secret.
- **Response lỗi chuẩn:**
  ```json
  { "error": { "code": "ORDER_NOT_FOUND", "message": "Order not found", "correlation_id": "..." } }
  ```
- **Log:** JSON, mỗi dòng có `service`, `level`, `correlation_id`, `message`.
- **Health:** `/health` (liveness) và `/health/ready` (kiểm tra kết nối DB/broker).
- **Migration:** mỗi service có Alembic riêng, chạy tự động khi container khởi động (`alembic upgrade head` trong entrypoint).
- **Git:** nhánh `main` (ổn định), `develop`, `feature/<service>-<mô-tả>`; commit theo Conventional Commits (`feat:`, `fix:`, `docs:`...); PR phải có 1 review.
- **Test:** mỗi service tối thiểu unit test cho logic nghiệp vụ + 1 integration test cho API chính.

---

## 9. Hạ tầng và cổng

| Thành phần | Container | Cổng host |
|---|---|---|
| Traefik (gateway) | `gateway` | 80 (API), 8080 (dashboard) |
| auth-service | `auth-service` | 8001 (debug) |
| menu-service | `menu-service` | 8002 (debug) |
| order-service | `order-service` | 8003 (debug) |
| inventory-service | `inventory-service` | 8004 (debug) |
| payment-service | `payment-service` | 8005 (debug) |
| notification-service | `notification-service` | 8006 (debug) |
| PostgreSQL | `postgres` | 5432 |
| Redis | `redis` | 6379 |
| RabbitMQ | `rabbitmq` | 5672, 15672 (UI) |
| Prometheus | `prometheus` | 9090 |
| Grafana | `grafana` | 3000 |

**Route qua gateway** (tiền tố `/api`, Traefik strip prefix):
```
/api/auth/*          → auth-service
/api/users/*         → auth-service
/api/menu/*          → menu-service
/api/orders/*        → order-service
/api/tables/*        → order-service
/api/inventory/*     → inventory-service
/api/payments/*      → payment-service
/api/invoices/*      → payment-service
/api/notifications/* → notification-service  (gồm WebSocket)
```

### 9.1 docker-compose.yml (khung)
```yaml
name: cafe-system

x-service-common: &service-common
  restart: unless-stopped
  env_file: .env
  depends_on:
    postgres: { condition: service_healthy }
    rabbitmq: { condition: service_healthy }
    redis:    { condition: service_healthy }
  networks: [cafe-net]

services:
  gateway:
    image: traefik:v3.1
    command:
      - --api.insecure=true
      - --providers.docker=true
      - --providers.docker.exposedbydefault=false
      - --entrypoints.web.address=:80
    ports: ["80:80", "8080:8080"]
    volumes: ["/var/run/docker.sock:/var/run/docker.sock:ro"]
    networks: [cafe-net]

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./infra/postgres/init-databases.sql:/docker-entrypoint-initdb.d/init.sql
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER}"]
      interval: 5s
      retries: 10
    networks: [cafe-net]

  redis:
    image: redis:7-alpine
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      retries: 10
    networks: [cafe-net]

  rabbitmq:
    image: rabbitmq:3-management-alpine
    environment:
      RABBITMQ_DEFAULT_USER: ${RABBITMQ_USER}
      RABBITMQ_DEFAULT_PASS: ${RABBITMQ_PASS}
    ports: ["15672:15672"]
    healthcheck:
      test: ["CMD", "rabbitmq-diagnostics", "-q", "ping"]
      interval: 10s
      retries: 10
    networks: [cafe-net]

  auth-service:
    <<: *service-common
    build: ./services/auth-service
    environment:
      DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/auth_db
    labels:
      - traefik.enable=true
      - traefik.http.routers.auth.rule=PathPrefix(`/api/auth`) || PathPrefix(`/api/users`)
      - traefik.http.routers.auth.middlewares=strip-api
      - traefik.http.middlewares.strip-api.stripprefix.prefixes=/api
      - traefik.http.services.auth.loadbalancer.server.port=8000
      # ForwardAuth middleware dùng chung cho các service khác
      - traefik.http.middlewares.jwt-auth.forwardauth.address=http://auth-service:8000/auth/verify
      - traefik.http.middlewares.jwt-auth.forwardauth.authResponseHeaders=X-User-Id,X-User-Role

  menu-service:
    <<: *service-common
    build: ./services/menu-service
    environment:
      DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/menu_db
    labels:
      - traefik.enable=true
      - traefik.http.routers.menu.rule=PathPrefix(`/api/menu`)
      - traefik.http.routers.menu.middlewares=jwt-auth,strip-api
      - traefik.http.services.menu.loadbalancer.server.port=8000

  # order / inventory / payment / notification: cấu hình tương tự menu-service

  prometheus:
    image: prom/prometheus
    volumes: ["./monitoring/prometheus.yml:/etc/prometheus/prometheus.yml"]
    ports: ["9090:9090"]
    networks: [cafe-net]

  grafana:
    image: grafana/grafana
    ports: ["3000:3000"]
    volumes:
      - ./monitoring/grafana/provisioning:/etc/grafana/provisioning
    networks: [cafe-net]

volumes:
  pgdata:

networks:
  cafe-net:
```

### 9.2 .env.example
```env
POSTGRES_USER=cafe
POSTGRES_PASSWORD=change_me
RABBITMQ_USER=cafe
RABBITMQ_PASS=change_me
RABBITMQ_URL=amqp://cafe:change_me@rabbitmq:5672/
REDIS_URL=redis://redis:6379/0
JWT_SECRET=change_me_long_random
JWT_ALGORITHM=HS256
ACCESS_TOKEN_MINUTES=30
REFRESH_TOKEN_DAYS=7
ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123
MENU_SERVICE_URL=http://menu-service:8000
```

### 9.3 infra/postgres/init-databases.sql
```sql
CREATE DATABASE auth_db;
CREATE DATABASE menu_db;
CREATE DATABASE order_db;
CREATE DATABASE inventory_db;
CREATE DATABASE payment_db;
```

---

## 10. Kế hoạch 6 tuần

| Tuần | Mục tiêu | Kết quả bàn giao |
|---|---|---|
| **1** | Phân tích, thiết kế, dựng skeleton | Spec chốt, sơ đồ kiến trúc + sequence, repo, template service, compose chạy Postgres/Redis/RabbitMQ/Traefik |
| **2** | Hạ tầng + service nền | auth-service (JWT, role, ForwardAuth), menu-service (CRUD + cache), migration; đăng nhập và xem menu qua gateway |
| **3** | Luồng đặt món + saga | order-service (bàn, đơn, outbox), inventory-service (công thức, consumer), saga reserved/failed |
| **4** | Thanh toán + real-time | payment-service (idempotency, invoice), notification-service (WebSocket), luồng end-to-end |
| **5** | Độ bền, giám sát, giao diện | Circuit breaker/retry, DLQ, Prometheus + Grafana, frontend POS + bar, test + Locust |
| **6** | Hoàn thiện, bảo vệ | Feature freeze đầu tuần, báo cáo, slide, video demo dự phòng, test trên máy sạch |

### Phân công gợi ý (3 người)
| Thành viên | Phụ trách |
|---|---|
| **A** | order-service, saga/outbox, RabbitMQ, docker-compose, tích hợp |
| **B** | auth-service, menu-service, gateway, Redis, monitoring |
| **C** | inventory-service, payment-service, notification-service, frontend |

---

## 11. Thứ tự triển khai (backlog chi tiết)

**Giai đoạn 0: Nền tảng**
- [ ] Khởi tạo repo, `.gitignore`, `.env.example`, README
- [ ] `infra/postgres/init-databases.sql`
- [ ] Template service FastAPI (config, logging JSON, health, metrics, database, Alembic, Dockerfile)
- [ ] Thư viện nội bộ nhỏ (copy vào từng service, không import chéo): middleware correlation-id, error handler, publisher/consumer helper

**Giai đoạn 1: Auth + Menu + Gateway**
- [ ] auth: model, login, refresh, verify, CRUD user, seed admin
- [ ] Traefik + ForwardAuth hoạt động
- [ ] menu: CRUD, options, cache Redis, phân quyền

**Giai đoạn 2: Order + Inventory + Saga**
- [ ] order: bàn, tạo đơn, gọi menu (breaker + retry), outbox + relay worker
- [ ] inventory: nguyên liệu, công thức, consumer `order.created`, reservation, `stock.low`
- [ ] order consumer `inventory.reserved/failed`
- [ ] Job timeout đơn PENDING

**Giai đoạn 3: Payment + Notification**
- [ ] payment: snapshot, thanh toán, idempotency, invoice, QR giả lập
- [ ] order consumer `payment.completed` (PAID, nhả bàn)
- [ ] notification: WebSocket channels, consumer các event, `/recent`

**Giai đoạn 4: Chất lượng**
- [x] Dead-letter queue + retry backoff
- [x] Prometheus scrape tất cả service, dashboard Grafana (request rate, p95 latency, error rate, số đơn theo trạng thái)
- [x] Unit + integration test, e2e test, Locust
- [x] GitHub Actions: ruff + pytest

**Giai đoạn 5: Giao diện + Demo**
- [ ] POS: login, chọn bàn, gọi món, thanh toán
- [ ] Bar: danh sách đơn real-time, nút Đang làm / Xong
- [ ] Seed dữ liệu demo (menu, nguyên liệu, công thức, bàn)
- [ ] Kịch bản demo + video dự phòng

---

## 12. Kiểm thử

| Loại | Phạm vi | Công cụ |
|---|---|---|
| Unit | Logic nghiệp vụ (tính nguyên liệu, máy trạng thái, idempotency) | pytest |
| Integration | API + DB thật (Postgres container) | pytest + httpx AsyncClient |
| Contract | Payload event đúng schema trong mục 5 | pytest + Pydantic |
| E2E | Đặt món → pha chế → thanh toán trên compose | pytest chạy script |
| Chịu lỗi | Tắt menu/inventory/rabbitmq rồi quan sát | thủ công + script |
| Tải | 50-100 user đồng thời đặt món | Locust |

---

## 13. Tiêu chí hoàn thành (Definition of Done)

- [ ] `docker compose up --build` chạy toàn hệ thống trên máy sạch, không cài thêm gì
- [ ] Mỗi service có Swagger (`/docs`), `/health`, `/metrics`, Dockerfile, migration
- [ ] Luồng đặt món → pha chế → thanh toán chạy end-to-end, có giao diện
- [ ] Demo được: hết nguyên liệu → saga từ chối đơn; tắt menu-service → circuit breaker; gửi trùng thanh toán → idempotent
- [ ] Dashboard Grafana có request rate, latency, error rate
- [ ] Test chính qua CI
- [ ] Báo cáo + slide + video demo dự phòng

---

## 14. Báo cáo và demo

### 14.1 Mục lục báo cáo gợi ý
1. Giới thiệu đề tài, mục tiêu, phạm vi
2. Phân tích yêu cầu (chức năng, phi chức năng, use case)
3. Kiến trúc: lý do tách service, pattern áp dụng (Gateway, Database per service, Saga, Outbox, Circuit Breaker, Idempotency), so sánh với monolith
4. Thiết kế chi tiết: DB từng service, API, event, sequence diagram
5. Triển khai: công nghệ, cấu trúc, Docker Compose, CI
6. Kiểm thử và đánh giá (kết quả Locust, kịch bản lỗi)
7. Hạn chế và hướng phát triển (Kubernetes, tracing, report, loyalty, thanh toán thật)

### 14.2 Kịch bản demo (8-10 phút)
1. Giới thiệu kiến trúc (1 phút)
2. Đăng nhập thu ngân, gọi món cho bàn 3 (2 phút)
3. Màn hình bar nhận đơn real-time, bấm Đang làm → Xong (1 phút)
4. Phục vụ báo đã mang ra, thanh toán, bàn được nhả (1 phút)
5. Demo lỗi: hết nguyên liệu → đơn bị từ chối; tắt menu-service → hệ thống phản hồi nhanh (2 phút)
6. Grafana + Swagger + RabbitMQ UI (1 phút)

---

## 15. Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| Saga/event phức tạp, sa lầy | Làm luồng `order.created → inventory → order` thật chắc trước |
| Lệch contract giữa các service | Chốt schema event ở tuần 1, mọi thay đổi sửa file này |
| Merge conflict | Mỗi người một thư mục service, PR có review |
| Demo lỗi trên máy khác | Video dự phòng, test máy sạch tuần 6 |
| Trễ tiến độ | Cắt report/loyalty/tracing trước, **không cắt** saga và gateway |
| WebSocket qua gateway lỗi | Test sớm ở tuần 4, có phương án kết nối trực tiếp cổng 8006 khi demo |

---

## 16. Phụ lục: seed dữ liệu demo

- **User:** admin/admin123, cashier1, waiter1, barista1 (mật khẩu `123456`)
- **Bàn:** 10 bàn (khu A: 1-5, khu B: 6-10)
- **Menu:** Cà phê đen, Cà phê sữa, Bạc xỉu, Cappuccino, Trà đào, Trà vải, Sinh tố bơ, Bánh tiramisu
- **Nguyên liệu:** Cà phê hạt (g), Sữa đặc (ml), Sữa tươi (ml), Đường (g), Trà (g), Đào (miếng), Vải (quả), Bơ (g), Ly (cái)
- **Công thức ví dụ:** Cà phê sữa = 20g cà phê + 30ml sữa đặc + 1 ly
- Đặt một nguyên liệu có tồn rất thấp để demo kịch bản **hết hàng**.
