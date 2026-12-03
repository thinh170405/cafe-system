# Đặc tả Nếp Café theo hiện trạng triển khai

> Cập nhật 03/12/2026. Tài liệu này mô tả chức năng đã có trong mã nguồn `cafe-system`. Đường dẫn API là đường dẫn công khai qua Traefik. Các giới hạn hiện tại nằm ở mục 7.

## 1. Mục tiêu và phạm vi

Hệ thống phục vụ bán hàng tại quán: quản lý thực đơn và bàn, tạo đơn POS hoặc gọi món bằng QR bàn, giữ nguyên liệu, pha chế, thanh toán, thông báo và báo cáo. Có bảy service nghiệp vụ (`auth`, `menu`, `table`, `order`, `inventory`, `payment`, `reporting`) cùng `notification-service` hỗ trợ thời gian thực. Tiếp tục dùng FastAPI.

Không triển khai quản lý ca làm/chấm công, hoàn tiền, xuất báo cáo Excel, cổng thanh toán production hoặc ứng dụng mobile. VNPAY dùng Sandbox; QR thanh toán giả lập mặc định tắt.

## 2. Người dùng và phân quyền

| Vai trò | Chức năng chính |
|---|---|
| `admin` | Quản lý tài khoản, thực đơn, bàn, kho; xem báo cáo; thao tác thu ngân |
| `cashier` | Tạo đơn, thanh toán toàn bàn, xem giao dịch/hóa đơn và thao tác phiên bàn |
| `waiter` | Tạo đơn, duyệt yêu cầu QR, cập nhật phục vụ và thao tác phiên bàn |
| `barista` | Xem đơn, cập nhật trạng thái pha chế được cho phép |
| Khách tại bàn | Quét QR cố định để xem menu, gửi, xem, sửa hoặc hủy yêu cầu đang chờ duyệt |

Auth cung cấp đăng nhập, làm mới JWT, xem thông tin, đăng xuất (thu hồi token cũ qua `token_version`). Chỉ admin tạo, liệt kê và sửa/khóa tài khoản. Traefik ForwardAuth gọi `/auth/verify`, rồi chuyển `X-User-Id`, `X-User-Role` cho service đích. Các route khách dùng `X-Guest-Token` do Table Service cấp.

Vai trò `manager` đã được gộp vào `admin`. Migration chuyển tài khoản Manager hiện có sang Admin và thu hồi phiên đăng nhập cũ; người dùng đăng nhập lại bằng tên và mật khẩu cũ.

## 3. Kiến trúc và quyền sở hữu dữ liệu

Frontend React/Vite có POS, màn hình pha chế, quản trị và trang khách `/table/{table_id}`. Traefik định tuyến API. PostgreSQL 16 chạy các database riêng: `auth_db`, `menu_db`, `table_db`, `order_db`, `inventory_db`, `payment_db`, `reporting_db`. Redis phục vụ cache menu và thông báo. RabbitMQ truyền sự kiện qua exchange `cafe.events`. Prometheus/Grafana phục vụ giám sát. Docker Compose khai báo 15 container: tám ứng dụng FastAPI, frontend, gateway và năm thành phần hạ tầng.

| Service | Dữ liệu/trách nhiệm đang sở hữu |
|---|---|
| Auth | Người dùng, mật khẩu băm, vai trò, phiên bản token |
| Menu | Danh mục, món, giá, tùy chọn, trạng thái bán |
| Table | Phiên bàn tự mở khi quét QR, guest token băm và QR cố định |
| Order | **Bàn vật lý**, đơn, dòng món, giá chụp khi đặt, nguồn STAFF/QR, trạng thái và outbox |
| Inventory | Nguyên liệu, tồn kho, công thức, giữ/hoàn nguyên liệu, lịch sử biến động kho và outbox |
| Payment | Giao dịch gộp toàn bàn, hóa đơn gộp, bản chiếu đơn và outbox; API theo từng Order được giữ cho dữ liệu cũ |
| Reporting | Read model từ sự kiện và danh sách event đã xử lý |
| Notification | Lịch sử tin gần nhất trong Redis và kênh WebSocket |

Service không đọc trực tiếp database của service khác. Order gọi Menu để lấy giá; Table kiểm tra bàn/đơn qua HTTP. Các thay đổi liên service và bản chiếu báo cáo dùng RabbitMQ. **Bàn vật lý vẫn ở Order**, dù Table sở hữu phiên bàn.

## 4. Quy tắc nghiệp vụ đã triển khai

### 4.1 Bàn và QR

Admin tạo, sửa bàn vật lý; bàn có trạng thái `free`, `occupied`, `reserved`. QR cố định hiện trong POS cho từng bàn. Khi khách quét, Table tự mở phiên `OPEN` nếu chưa có và cấp guest token có hạn dùng, lưu dạng băm; không yêu cầu PIN. Một bàn chỉ có một phiên chưa đóng. Đóng phiên thu hồi token cũ. Vì QR có thể được chụp lại, yêu cầu món của khách luôn cần nhân viên duyệt.

Khách gửi đơn với `Idempotency-Key` khi phiên còn `OPEN`; đơn ở `AWAITING_APPROVAL`. Khách sửa số lượng (0 để bỏ món) hoặc hủy trước khi nhân viên quyết định. Nhân viên chấp nhận thì Order mới yêu cầu Inventory giữ nguyên liệu; từ chối chuyển `REJECTED`. Chuyển phiên sang `CHECKOUT` chặn yêu cầu QR mới. Đóng phiên chỉ được khi tất cả đơn của phiên đã `PAID`, `CANCELLED` hoặc `REJECTED`, sau đó thu hồi guest token.

### 4.2 Order, kho và pha chế

Nhân viên tạo đơn POS theo bàn. Order xác nhận món đang bán với Menu và lưu tên, giá, tùy chọn tại thời điểm đặt. Đơn `PENDING` chờ Inventory giữ nguyên liệu theo công thức. Inventory phản hồi `inventory.reserved` hoặc `inventory.failed`; Order xác nhận hoặc từ chối. Lượng đã giữ làm giảm tồn khả dụng nhưng chưa giảm tồn sổ sách. Có thể gọi thêm món khi đơn `PENDING`/`CONFIRMED`, theo dõi yêu cầu thêm bằng `change_id`. Khi đơn chuyển sang `PREPARING`, Inventory ghi xuất theo định mức công thức và giảm tồn sổ sách dự kiến. Hủy toàn đơn chỉ được khi `CONFIRMED`; Inventory bỏ lượng đã giữ. Quản lý kiểm kho bằng cách nhập số lượng thực đếm; hệ thống lưu số dự kiến trước kiểm, số thực đếm, chênh lệch và ghi chú, rồi điều chỉnh sổ sách về số thực đếm. Kho hỗ trợ nhập hàng, xem tồn thấp theo lượng khả dụng và công thức.

Các trạng thái Order trong mã nguồn: `AWAITING_APPROVAL`, `PENDING`, `CONFIRMED`, `PREPARING`, `READY`, `SERVED`, `PAID`, `CANCELLED`, `REJECTED`. API chặn bước chuyển không hợp lệ/sai quyền. `PREPARING` → `READY` → `SERVED` là luồng pha chế và giao món. Chưa có hủy từng dòng món sau khi duyệt. Kho lưu lịch sử nhập hàng, tiêu hao định mức khi bắt đầu pha chế và điều chỉnh sổ sách khi kiểm kho; có lọc nguyên liệu, loại, ngày và phân trang. Lịch sử kiểm kho riêng lưu số dự kiến, số thực đếm, chênh lệch, ghi chú và người thực hiện. Những lần điều chỉnh cũ không có dấu tăng/giảm vì dữ liệu ban đầu chỉ lưu trị tuyệt đối.

### 4.3 Payment và hóa đơn

Thu ngân/admin mở chi tiết bàn và chốt toàn bộ các Order chưa thanh toán. Chỉ chốt khi mọi Order trong tập đều `SERVED`; Order khóa bàn để không nhận lượt gọi thêm. Payment lấy số tiền từ Order, lưu danh sách Order cùng số tiền từng đơn và yêu cầu `Idempotency-Key`. Giao diện chỉ có **tiền mặt** và **VNPAY Sandbox**. Tiền mặt hoàn tất ngay. Mỗi lần bấm tạo QR VNPAY dùng key và mã giao dịch mới; lượt QR trước được đánh dấu hết hiệu lực trong hệ thống. Chỉ IPN hợp lệ ghi nhận tiền; trang return không ghi tiền. Có API QueryDr đối soát khi thông báo chậm. Giao dịch thành công tạo **một hóa đơn toàn bàn** và phát `payment.completed` cho từng Order để Order chuyển `PAID`, Reporting ghi đúng phần doanh thu của từng đơn. Lịch sử Payment chỉ tính giao dịch gộp một lần. API thanh toán theo Order và QR giả lập vẫn tồn tại cho tương thích dữ liệu cũ, nhưng giao diện POS không dùng. Chưa thanh toán từng phần, hoàn tiền hay tích hợp VNPAY production.

### 4.4 Notification và Reporting

Notification nhận sự kiện, lưu tối đa 50 tin gần nhất trong Redis và đẩy qua WebSocket theo kênh/quyền. Reporting nhận `order.status_changed` và `payment.completed` vào `reporting_db`, đánh dấu `event_id` để tránh tính trùng. API tổng quan theo ngày giờ Việt Nam trả số đơn đã trả, doanh thu thực thu, giá trị đơn trung bình, doanh thu theo ngày/phương thức/nguồn QR-POS, số đơn hủy/từ chối và 10 món bán chạy. Chỉ admin xem báo cáo. Báo cáo có thể trễ ngắn vì xử lý bất đồng bộ.

## 5. API chính qua Gateway

Các API nhân viên cần JWT, trừ khi ghi rõ công khai/guest. Gateway bỏ tiền tố `/api` trước khi chuyển vào service.

| Nhóm | Route hiện có |
|---|---|
| Auth | `POST /api/auth/login`, `POST /api/auth/refresh`, `GET /api/auth/me`, `POST /api/auth/logout`, `POST/GET /api/users`, `PATCH /api/users/{id}` |
| Menu | `GET/POST /api/menu/categories`, `GET/PUT/DELETE /api/menu/categories/{id}`; tương tự `/api/menu/products`; `PATCH /api/menu/products/{id}/availability` |
| Guest menu | `GET /api/guest/menu/categories`, `GET /api/guest/menu/products` (công khai) |
| Bàn vật lý | `GET/POST /api/tables`, `PATCH /api/tables/{id}`, `GET/POST /api/tables/{id}/bill` |
| Phiên bàn | `GET /api/table-qr/{id}.svg`; `GET /api/table-sessions/{id}/current`, `/public`, `/history`; `POST /api/table-sessions/{id}/guest` (tự mở phiên), `/checkout`, `/close` |
| Order nhân viên | `GET/POST /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/decision`, `/items`, `/cancel`; `PATCH /api/orders/{id}/status` |
| Order khách | `POST /api/guest/orders`, `GET /api/guest/orders/{id}`, `PATCH /api/guest/orders/{id}/items/{item_id}`, `POST /api/guest/orders/{id}/cancel` (`X-Guest-Token`) |
| Inventory | `GET/POST/PUT /api/inventory/ingredients`, `POST /api/inventory/ingredients/{id}/import`, `POST /api/inventory/ingredients/{id}/count`, `GET /api/inventory/counts`, `GET /api/inventory/movements`, `GET/PUT /api/inventory/recipes/{product_id}`, `GET /api/inventory/low-stock` |
| Payment | `GET /api/table-payments/tables/{id}/bill`, `/active`, `/latest`; `POST /api/table-payments`, `GET /api/table-payments/{id}`, `POST /api/table-payments/{id}/reconcile`, `GET /api/table-invoices/{payment_id}`; API `/api/payments` và `/api/invoices` cho giao dịch cũ; `/api/payments/vnpay/config`, `/ipn`, `/return` |
| Notification | `GET /api/notifications/recent`, WebSocket `/api/notifications/ws` |
| Reporting | `GET /api/reports/overview?start=YYYY-MM-DD&end=YYYY-MM-DD` |

`/api/table-qr/{id}.svg`, `/api/table-sessions/{id}/public` và `/guest` là route công khai; `/api/table-sessions/guest/verify` phục vụ xác thực token nội bộ. `/api/payments/vnpay/ipn` và `/return` công khai cho VNPAY; `/api/payments/{id}/qr-callback` chỉ dùng demo. Mỗi service có `/health` và `/health/ready` nội bộ; Gateway xuất `/health`.

## 6. Sự kiện, vận hành và kiểm thử

Exchange topic durable `cafe.events` dùng routing key trùng tên sự kiện. Các event chính: `product.updated`, `order.status_changed`, `order.items_added`, `order.confirmed`, `order.ready`, `order.cancelled`, `order.rejected`, `inventory.reserved`, `inventory.failed`, `payment.completed`, `payment.failed`. Envelope chứa `event_id`, thời điểm, `correlation_id`, producer và payload. Order, Inventory, Payment dùng transactional outbox; consumer ghi dấu event đã xử lý và queue lỗi có dead letter. Xem [quy tắc sự kiện](events.md).

Chạy bằng `docker compose up -d --build`; cấu hình mẫu tại `.env.example`, web tại `http://localhost/`. Dự án có test service và end-to-end cho Gateway, Order–Inventory, Payment–Notification, QR guest, monitoring và retry/DLQ; CI cấu hình trong `.github/workflows/ci.yml`.

## 7. Giới hạn hiện tại

1. Table sở hữu phiên nhưng bàn vật lý vẫn thuộc Order; chưa migration ranh giới dữ liệu.
2. QR VNPAY cũ có thể vẫn được cổng Sandbox xử lý sau khi tạo QR mới; thu ngân cần kiểm tra giao dịch cũ trước khi đưa mã mới cho khách. Chưa có hoàn tiền tự động.
3. Reporting chưa replay sự kiện trước khi queue được tạo; chưa thống kê sử dụng bàn hoặc chi phí kho.
4. Chưa có hủy một dòng món sau duyệt; khách chỉ sửa khi yêu cầu QR đang chờ duyệt.

Xem [bảng đối chiếu đặc tả 7 service](doi-chieu-dac-ta-7-service.md) để phân biệt hiện trạng và công việc còn lại.
