# Báo cáo kỹ thuật từng service — Nếp Café

**Phiên bản đối chiếu:** mã nguồn ngày 03/12/2026. **Phạm vi:** bản demo Docker Compose, VNPAY Sandbox. Tài liệu này bổ sung cho [báo cáo đồ án tổng thể](Bao-cao-chi-tiet-he-thong-quan-ca-phe.md), [sơ đồ kiến trúc và ERD](SO_DO_HE_THONG.md). Tên bảng, endpoint và quy tắc dưới đây phản ánh triển khai hiện có; các đề xuất ở cuối không được tính là chức năng đã hoàn thành.

## 1. Ranh giới và nguyên tắc chung

Frontend React/Vite đi qua Nginx và Traefik. Gateway định tuyến `/api/*`, dùng ForwardAuth cho route nhân viên; route khách ở bàn và callback VNPAY có cơ chế xác minh riêng. Tám ứng dụng FastAPI gồm Auth, Menu, Table, Order, Inventory, Payment, Reporting, Notification. Bảy service đầu có bảy database logic trên cùng một PostgreSQL instance. Notification dùng Redis; Menu cũng dùng Redis làm cache. RabbitMQ `cafe.events` chuyển event. Không có khóa ngoại giữa các database; UUID ở service nhận là tham chiếu logic.

Mỗi service có route FastAPI, schema Pydantic, quy tắc nghiệp vụ và tầng truy cập dữ liệu. Dữ liệu nghiệp vụ cùng outbox được ghi trong một transaction tại service phát; consumer lưu dấu event đã xử lý để chịu được giao lại. Các phép đọc cần kết quả ngay dùng HTTP nội bộ. Reporting và Notification nhận event bất đồng bộ nên có thể trễ hơn nguồn nghiệp vụ.

| Service | Database/bộ nhớ | Nguồn dữ liệu có thẩm quyền | Liên kết chính |
|---|---|---|---|
| Auth | `auth_db` | Tài khoản và quyền | Traefik ForwardAuth; các service đọc header danh tính |
| Menu | `menu_db`, Redis cache | Danh mục, món, giá, ảnh, tùy chọn | Order lấy snapshot giá; khách/POS đọc menu |
| Table | `table_db` | Phiên khách và guest token | Order sở hữu bàn vật lý; Table hỏi Order khi xử lý phiên |
| Order | `order_db` | Bàn vật lý, đơn và trạng thái | Menu, Inventory, Payment, Table, Notification |
| Inventory | `inventory_db` | Nguyên liệu, công thức, giữ hàng, kiểm kho | Nhận Order event; phát kết quả giữ hàng |
| Payment | `payment_db` | Giao dịch và hóa đơn | Đọc bill từ Order; VNPAY; phát `payment.completed` |
| Reporting | `reporting_db` | Bản chiếu để thống kê | Nhận Order/Payment event |
| Notification | Redis | Tin gần nhất và WebSocket | Nhận event; gửi tới giao diện |

## 2. Auth Service

**Trách nhiệm.** Đăng nhập nhân viên, cấp và làm mới JWT, xác thực token cho gateway, đăng xuất và quản lý tài khoản. Vai trò đang dùng: `admin`, `cashier`, `waiter`, `barista`; quyền Manager đã gộp vào Admin. Mật khẩu được lưu dạng băm. Các service khác không tự tra bảng người dùng mà nhận `X-User-Id`, `X-User-Role` sau ForwardAuth, rồi kiểm tra vai trò tại route.

**Dữ liệu.** `auth_db.users` lưu định danh, tên đăng nhập, băm mật khẩu, vai trò, trạng thái và thông tin phục vụ vòng đời token. Migration thuộc riêng Auth. **API:** `POST /auth/login`, `/auth/refresh`, `/auth/logout`; `GET /auth/me`, `/auth/verify`, `/users`; route cập nhật người dùng chỉ dành cho Admin. **Liên kết:** Traefik gọi `/auth/verify`; frontend gọi đăng nhập/refresh; service nhận danh tính từ gateway. **Kỹ thuật:** dependency FastAPI kiểm tra JWT/role, Pydantic xác thực payload, SQLAlchemy/Alembic quản lý dữ liệu. Cần giữ bí mật JWT trong `.env`, không đưa vào slide hoặc repo.

## 3. Menu Service

**Trách nhiệm.** Quản lý danh mục, món, giá, mô tả, ảnh, tùy chọn và tình trạng còn bán. Menu là nguồn giá hiện hành; Order chụp tên, giá và tùy chọn lúc tạo đơn, nên thay giá về sau không làm đổi hóa đơn cũ. **Dữ liệu:** `categories`, `products`, `product_options` trong `menu_db`, có FK nội bộ từ sản phẩm tới danh mục và tùy chọn tới món. URL ảnh trỏ tới tài sản của frontend, còn bản ghi món ở Menu. Redis cache giảm đọc lặp và được làm mới/vô hiệu khi món thay đổi.

**API:** `GET /categories`, `/products`, `/products/{id}` cho màn hình POS/khách; CRUD danh mục và sản phẩm, `PATCH /products/{id}/availability` cho Admin. **Liên kết:** Order gọi Menu đồng bộ trước khi chốt dòng món; Inventory dùng `product_id` logic trong công thức; Menu phát `product.updated` để các màn hình/bản chiếu cập nhật. **Kỹ thuật:** Pydantic kiểm tra giá, trạng thái; transaction bảo toàn cập nhật; ảnh được serve qua Nginx thay vì lưu binary vào PostgreSQL.

## 4. Table Service

**Trách nhiệm.** Quản lý phiên khách theo bàn và quyền truy cập QR. QR cố định chứa liên kết tới trang bàn; khách quét QR để lấy guest token và gửi yêu cầu gọi món, không nhập PIN. Phiên chuyển trạng thái khi bàn được checkout/đóng. **Dữ liệu:** `table_sessions`, `guest_sessions` trong `table_db`; token khách được băm và gắn phiên. Một số cột PIN cũ còn trong schema để tương thích migration nhưng không tham gia luồng QR hiện tại.

**API:** `GET /table-qr/{table_id}.svg`, `/table-sessions/{table_id}/current|public|history`; `POST /open`, `/guest`, `/checkout`, `/close`; route xác minh guest token. **Liên kết:** ID bàn là từ **bàn vật lý do Order sở hữu**, không phải FK sang `order_db`; Table hỏi Order về điều kiện phiên/bàn. Guest API dùng token của Table trước khi gửi yêu cầu vào Order. **Kỹ thuật:** QR sinh từ URL cấu hình; khi trình diễn qua điện thoại cần URL HTTPS công khai trỏ vào cổng 80. Ngrok chỉ là tunnel cho demo local.

## 5. Order Service

**Trách nhiệm.** Sở hữu bàn vật lý, nhận các đợt gọi món POS/QR, lưu giá snapshot, điều phối trạng thái đơn và nghiệp vụ hóa đơn bàn. Các trạng thái chính: `PENDING`, `CONFIRMED`, `PREPARING`, `READY`, `SERVED`, `PAID`, cùng nhánh từ chối/hủy. Waiter duyệt yêu cầu từ khách, Barista cập nhật pha chế, Cashier/Admin chốt thanh toán.

**Dữ liệu.** `order_db` có `tables`, `orders`, `order_items`, `order_additions`, `outbox`, `processed_events`. FK chỉ nối các bảng nội bộ. Dòng món lưu giá tại thời điểm đặt; outbox giữ event cần phát. **API:** `/tables`, `/tables/{id}/bill`, `/orders`, `/orders/{id}`, `/decision`, `/items`, `/status`, `/cancel`; guest route cho khách xem/gửi/sửa yêu cầu trước duyệt. **Liên kết:** lấy giá/khả dụng từ Menu qua HTTP; phát `order.created`/`order.items_added` cho Inventory; nhận `inventory.reserved` hoặc `inventory.failed`; cung cấp bill toàn bàn cho Payment; nhận `payment.completed` để chuyển từng đơn sang `PAID`; phát event cho Reporting/Notification.

**Kỹ thuật.** Saga Order–Inventory có trạng thái chờ rõ ràng: HTTP tạo đơn chưa đồng nghĩa kho đã giữ thành công. Khi thanh toán, Order chỉ cho bill khi các đợt gọi món liên quan đã `SERVED` và khóa thao tác thêm món trong pha checkout. Trạng thái được thay theo điều kiện ở service, không để frontend tự suy diễn. Outbox và dấu event xử lý giúp chịu được phát/nhận lặp.

## 6. Inventory Service

**Trách nhiệm.** Quản lý nguyên liệu và định mức theo món, giữ khả dụng khi đơn chờ, ghi tiêu hao định mức theo tiến độ đơn, nhập kho, xem lịch sử và kiểm kho bằng số thực đếm. Định mức là căn cứ ước lượng tiêu hao; tồn thực tế lấy từ lần kiểm kho, bao gồm hao hụt do hỏng/đổ mà công thức không diễn tả được.

**Dữ liệu.** `inventory_db`: `ingredients`, `recipes`, `reservations`, `reservation_items`, `movements`, `stock_counts`, `terminal_orders`, `processed_changes`, `deferred_changes`, `outbox`, `processed_events`. `recipes.product_id` là tham chiếu logic tới Menu. `stock_counts` giữ số trước kiểm, số thực đếm, chênh lệch, ghi chú/người kiểm. `movements` là lịch sử biến động; `reserved_quantity` tách lượng giữ khỏi tồn sổ sách. **API:** `/ingredients`, `/ingredients/{id}/import|count`, `/counts`, `/movements`, `/recipes/{product_id}`, `/low-stock`.

**Liên kết.** Nhận event tạo/thêm/hủy/đổi trạng thái từ Order; trả `inventory.reserved` hoặc `inventory.failed`. Menu ID dùng để áp công thức; Reporting không đọc trực tiếp kho. **Kỹ thuật.** Transaction và khóa hàng bảo vệ lượng khả dụng trước các đơn đồng thời. Giữ nguyên liệu không trừ ngay số tồn sổ sách; khi pha chế, hệ thống ghi tiêu hao định mức một lần. Kiểm kho lấy số thực đếm làm mốc mới và ghi chênh lệch. Retry event phải không nhân đôi lượng đã giữ hoặc trừ.

## 7. Payment Service — thiết kế chi tiết

### 7.1 Ranh giới nghiệp vụ và mô hình dữ liệu

Đơn vị thu tiền hiện tại là **toàn bàn**: một lượt thanh toán gộp tất cả các đợt gọi món đủ điều kiện, không yêu cầu bấm thu từng Order. Payment chỉ chấp nhận Cashier/Admin. Tổng tiền lấy từ bill phía Order, không tin số tiền frontend gửi. Payment không sở hữu giá món gốc hoặc trạng thái pha chế; nó sở hữu kết quả giao dịch, hóa đơn và snapshot phục vụ đối soát.

| Bảng trong `payment_db` | Mục đích |
|---|---|
| `table_payments` | Một lần thử thu tiền toàn bàn: bàn, tổng, phương thức, trạng thái, mã idempotency, URL VNPAY, người thu, snapshot các Order |
| `table_payment_orders` | Ánh xạ giao dịch tới từng Order và phần tiền của Order; `order_id` là UUID logic sang Order DB |
| `table_invoices` | Một hóa đơn gộp cho một giao dịch hoàn tất, giữ snapshot và tổng |
| `order_snapshots` | Bản chiếu status/tổng/dòng món từ event Order, dùng cho luồng cũ và đối chiếu |
| `payments`, `invoices` | Luồng thanh toán từng Order cũ còn ở API/schema để tương thích; POS hiện ưu tiên luồng toàn bàn |
| `outbox`, `processed_events` | Phát sự kiện bền vững và chống consumer xử lý lặp |

Chỉ mục duy nhất theo `idempotency_key` ngăn cùng yêu cầu tạo hai giao dịch. Chỉ mục duy nhất có điều kiện `table_id WHERE status='pending'` giới hạn một giao dịch gộp đang chờ trên một bàn. `table_payment_orders` có khóa ghép `(payment_id, order_id)`. Mọi ID sang Order/Table/Auth là tham chiếu logic, không có FK xuyên database.

### 7.2 Luồng thu tiền mặt

1. Thu ngân mở bill: `GET /table-payments/tables/{table_id}/bill`; Payment hỏi Order và hiển thị toàn bộ Order của bàn.
2. POS gửi `POST /table-payments` với `table_id`, `method="cash"` và `Idempotency-Key` duy nhất. Payment gọi `POST /tables/{id}/bill` ở Order để chốt bill/khóa bàn, rồi khóa theo key và bàn ở database của mình.
3. Payment từ chối nếu một Order đã thanh toán; dọn giao dịch pending của luồng cũ và đánh dấu giao dịch gộp pending cũ là `superseded`. Tạo `table_payments`, snapshot Order và ánh xạ `table_payment_orders`.
4. Với tiền mặt, Payment hoàn tất ngay: `completed`, tạo `table_invoices`, ghi một `payment.completed` **cho mỗi Order** vào outbox. Các thao tác thuộc transaction của request.
5. Order nhận event, chuyển Order sang `PAID`; bàn trống lại khi không còn đơn hoạt động. Reporting cộng từng phần tiền Order, Payment history chỉ tính giao dịch gộp một lần.

### 7.3 Luồng VNPAY Sandbox và QR trong giao diện

Thu ngân chọn VNPAY mới tạo giao dịch. `POST /table-payments` với `method="vnpay"` và key mới tạo UUID giao dịch và URL thanh toán mới. Client hiển thị QR chứa **URL VNPAY đã ký**, không phải mã QR cố định của bàn. Code tạo yêu cầu `vnp_Version=2.1.0`, `vnp_Command=pay`, `vnp_Amount=total×100`, `vnp_TxnRef=payment_id.hex`, thời hạn 15 phút, `vnp_ReturnUrl`, sau đó ký HMAC-SHA512 với secret trong cấu hình. Không lưu secret vào frontend.

Lúc khách quét mã, VNPAY xử lý trên Sandbox. IPN đến `GET /payments/vnpay/ipn`: Payment xác minh chữ ký bằng so sánh hằng thời gian, `TmnCode`, mã giao dịch, số tiền và trạng thái. Chỉ cặp `ResponseCode=00` và `TransactionStatus=00` làm `completed`. Một số mã từ chối cuối cùng làm `failed`; trạng thái chưa rõ trả phản hồi chờ. Callback lặp của giao dịch đã kết thúc được nhận diện và không phát lại hóa đơn/event. Return URL chỉ hiển thị trang thông báo; **không** xác nhận doanh thu từ trình duyệt. Khi IPN chậm, Cashier gọi `/table-payments/{id}/reconcile`; Payment dùng QueryDr, xác minh chữ ký và chi tiết phản hồi rồi cập nhật nếu có kết quả cuối.

Mỗi lần bấm **tạo QR mới** phải dùng key mới và giao dịch mới. Giao dịch pending cũ chuyển `superseded` trong hệ thống. Đây không phải lệnh hủy giao dịch ở VNPAY: một mã cũ đã gửi ra ngoài vẫn có thể được thanh toán. Nếu IPN của mã cũ đến sau, trạng thái không tự hoàn tất đơn; cần đối soát tại cổng VNPAY trước khi thu lại để tránh khách bị thu hai lần. Đây là giới hạn quan trọng khi trình bày đồ án.

### 7.4 Trạng thái, khóa và xử lý lỗi

`pending` là đang chờ cổng thanh toán, **không** phải đã trả tiền. `completed` mới tạo hóa đơn và event hoàn tất; `failed` cho phép thử lại; `superseded` là lượt đã bị thay bởi yêu cầu mới. Idempotency key cũ với cùng bàn/phương thức trả cùng giao dịch; key cũ gắn yêu cầu khác trả `409 IDEMPOTENCY_CONFLICT`. Hệ thống khóa theo key/bàn khi tạo và khóa hàng khi cập nhật để giảm race giữa IPN, QueryDr và thao tác thu ngân. Nếu Order không cung cấp bill, Payment trả lỗi khả dụng thay vì tự tính tổng từ dữ liệu cũ. Nếu VNPAY chưa cấu hình, lựa chọn này trả `503 VNPAY_UNCONFIGURED`; tiền mặt vẫn là luồng riêng.

**API hiện hành:** `GET /table-payments/tables/{id}/bill|active|latest`; `POST /table-payments`; `GET /table-payments/{id}`; `POST /table-payments/{id}/reconcile`; `GET /table-invoices/{payment_id}`; `GET /payments/vnpay/ipn|return`. Nhóm `/payments` và `/invoices/{order_id}` là API từng Order cũ. Các đường dẫn công khai đi qua prefix `/api` ở gateway.

### 7.5 Kiểm thử cần trình diễn

- Bàn gọi hai đợt món, cả hai `SERVED`: một giao dịch, một hóa đơn toàn bàn; cả hai thành `PAID`.
- Gửi lại cùng key: trả cùng ID, không tạo hóa đơn/event thứ hai. Key trùng nhưng khác bàn/phương thức: `409`.
- VNPAY chưa trả tiền: `pending`, không có hóa đơn. IPN sai chữ ký/sai số tiền: không ghi nhận tiền.
- IPN thành công đến hai lần, hoặc IPN chạy đồng thời với QueryDr: chỉ một lần hoàn tất.
- Bấm tạo QR mới: ID/QR thay đổi, lượt trước `superseded`; minh họa rủi ro QR cũ ở cổng thanh toán.
- Order chưa `SERVED`, bàn không có bill, hoặc đã trả tiền: không tạo khoản thu hợp lệ.

## 8. Reporting Service

**Trách nhiệm.** Tạo bản chiếu phục vụ dashboard doanh thu, số đơn, phương thức/nguồn bán và món bán chạy. **Dữ liệu:** `reporting_db.sales`, `processed_events`. Sales lấy từ event Order/Payment; không đọc bảng giao dịch của Payment trực tiếp. **API:** `GET /reports/overview` dành cho Admin. **Liên kết:** tiêu thụ `order.status_changed` và `payment.completed` từ RabbitMQ. **Kỹ thuật:** dấu event ngăn cộng trùng khi broker gửi lại; ngày báo cáo theo giờ Việt Nam. Vì bản chiếu bất đồng bộ, dashboard có thể trễ; dữ liệu trước lúc service bắt đầu nhận event chưa được replay tự động.

## 9. Notification Service

**Trách nhiệm.** Đưa thay đổi đơn/thanh toán tới quầy pha chế, phục vụ và quản trị. **Dữ liệu:** Redis chứa tối đa 50 tin gần nhất theo kênh; không sở hữu đơn hoặc tiền. **API:** `GET /notifications/recent`, WebSocket `/notifications/ws`. **Liên kết:** nhận event RabbitMQ; frontend kết nối WebSocket và đọc lại recent khi mới mở. **Kỹ thuật:** xác thực danh tính/kênh ở kết nối; sự kiện lỗi hoặc mất WebSocket không làm mất trạng thái bền vững ở Order/Payment. POS phải đọc lại API sau khi nối lại.

## 10. Cấu hình, vận hành và giới hạn

Docker Compose chạy 8 ứng dụng FastAPI, frontend Nginx, Traefik và PostgreSQL, RabbitMQ, Redis, Prometheus, Grafana (15 container). Mỗi database có migration riêng; cấu hình qua `.env`. Cần kiểm tra `/health/ready`, log service, hàng đợi và outbox khi trạng thái chờ quá lâu. Prometheus/Grafana hỗ trợ quan sát, không làm nguồn dữ liệu tài chính. Test service và e2e ở `services/*/tests`, `tests/e2e`; kết quả đo tải lịch sử ở `docs/test-results.md` không phải SLA của bản hiện tại.

Giới hạn đã biết: Table chưa sở hữu bàn vật lý; luồng thanh toán từng Order cũ còn tồn tại để tương thích; QR VNPAY bị thay trong hệ thống không bị vô hiệu hóa ở cổng; Reporting chưa replay tự động; hệ thống chưa có hoàn tiền, thanh toán từng phần, xuất Excel, ca làm, VNPAY production hoặc HA cho các thành phần hạ tầng local. Trước khi triển khai thật cần nghiệm thu VNPAY, quy trình đối soát giao dịch cũ, backup/migration, bảo mật bí mật và đo tải lại.

## 11. Nguồn kiểm chứng trong repository

`docker-compose.yml`; `gateway/`; `services/*/app/api/`; `services/*/app/models/`; `services/*/alembic/`; `services/payment-service/app/services/payments.py`; `services/payment-service/app/clients/vnpay.py`; `services/payment-service/app/repositories/payments.py`; `docs/erd-toan-he-thong.drawio`; `docs/sequence/`; `tests/e2e/`.
