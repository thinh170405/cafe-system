# Nếp Café · Hệ thống quản lý quán cà phê

Nếp Café là web app cho một ca bán hàng tại quán cà phê. Nhân viên phục vụ gửi đơn tại bàn, kho kiểm tra nguyên liệu theo công thức, pha chế nhận phiếu, thu ngân lập hóa đơn và quản trị viên theo dõi số tiền đã thu. Đồ án dùng sáu microservice FastAPI để giải quyết hai bài toán xuyên suốt ca bán hàng: giữ đúng lượng nguyên liệu khi nhiều bàn gọi món cùng lúc và ghi nhận mỗi lần thanh toán thành công đúng một lần.

## Thông tin đề tài

| Nội dung | Thông tin |
|---|---|
| Tên đề tài | Hệ thống quản lý quán cà phê theo kiến trúc microservice với FastAPI |
| Đơn vị | Khoa Công nghệ thông tin, Trường Đại học Tôn Đức Thắng |
| Học phần | Kiến trúc hướng dịch vụ (504070) |
| Thời gian | Học kỳ 1, năm học 2026–2027 |
| Sản phẩm | Web POS, màn hình pha chế, giao diện quản trị, API, bộ kiểm thử và báo cáo |
| Phạm vi demo | Bán tại bàn, thanh toán sau khi phục vụ. Bàn đặt trước là trạng thái giữ bàn. Đặt món hẹn giờ và nhận tiền qua cổng production nằm ngoài phạm vi phiên bản này. |

**Tài liệu đồ án** · [Báo cáo PDF](docs/Bao-cao-he-thong-quan-ca-phe.pdf) · [Bản Word](docs/Bao-cao-he-thong-quan-ca-phe.docx) · [Đặc tả kiến trúc, API và sự kiện](docs/CAFE_MICROSERVICE_SPEC.md) · [Kết quả kiểm thử tải](docs/test-results.md)

## Chức năng theo vai trò

| Vai trò | Thao tác chính | Tài khoản demo mặc định |
|---|---|---|
| Quản trị | Quản lý món, ảnh, giá, size/topping, tài khoản nhân viên, bàn, nguyên liệu và công thức. Xem lịch sử giao dịch và tổng tiền toàn quán. | `admin` |
| Phục vụ | Chọn bàn, gọi món, ghi chú pha chế, gọi thêm và xác nhận đã phục vụ. | `waiter1` |
| Pha chế | Nhận phiếu khi kho đã giữ nguyên liệu, bắt đầu pha và báo món đã sẵn sàng. | `barista1` |
| Thu ngân | Tạo đơn, thu tiền mặt hoặc QR, mở hóa đơn và đối chiếu các khoản mình đã thu. | `cashier1` |

## Kiến trúc

![Sơ đồ các dịch vụ và hạ tầng của Nếp Café](docs/architecture.png)

Web React/Vite gọi API qua Traefik. Với các API cần đăng nhập, Traefik dùng ForwardAuth để xác thực JWT. Order gọi Menu qua HTTP để chốt tên và giá món tại thời điểm gọi. Order, Inventory, Payment và Notification trao đổi sự kiện qua RabbitMQ. Notification đẩy cập nhật xuống trình duyệt bằng WebSocket.

| Service | Trách nhiệm | Dữ liệu do service quản lý |
|---|---|---|
| `auth-service` | Đăng nhập, làm mới JWT và phân quyền tài khoản | PostgreSQL `auth_db` |
| `menu-service` | Danh mục, món, giá, tùy chọn và trạng thái bán | PostgreSQL `menu_db`, Redis cache danh sách món trong 60 giây |
| `order-service` | Bàn, đơn, giá chụp tại thời điểm gọi và trạng thái phục vụ | PostgreSQL `order_db` |
| `inventory-service` | Công thức, nhập kho, giữ và hoàn nguyên liệu, cảnh báo tồn thấp | PostgreSQL `inventory_db` |
| `payment-service` | Giao dịch, hóa đơn, số tiền đã thu và tra soát VNPAY Sandbox | PostgreSQL `payment_db` |
| `notification-service` | Kênh thông báo cho quầy, pha chế và quản trị | Redis lưu lịch sử thông báo gần nhất |

Compose chạy **13 container** gồm sáu service nghiệp vụ, frontend, Traefik, PostgreSQL, Redis, RabbitMQ, Prometheus và Grafana. Backend dùng Python 3.12, Pydantic v2, SQLAlchemy async, asyncpg và Alembic.

**Tính nhất quán.** Saga giữ nguyên liệu trước khi xác nhận đơn. Khi đơn bị hủy, kho hoàn phần đã giữ. Order, Inventory và Payment dùng transactional outbox và nhận diện sự kiện đã xử lý để chịu được việc gửi lại. Payment dùng `Idempotency-Key` và ràng buộc trong PostgreSQL để tránh thu trùng. [Luồng Order–Inventory](docs/sequence/order-inventory.md) · [Luồng Payment–Notification](docs/sequence/payment-notification.md) · [Quy tắc xử lý sự kiện](docs/events.md)

### Bố cục repository

| Thư mục | Nội dung |
|---|---|
| [services/](services/) | Sáu ứng dụng FastAPI cùng Dockerfile, model, API và test |
| [frontend/](frontend/) | POS, quầy pha chế, trang admin và ảnh món |
| [gateway/](gateway/), [infra/](infra/), [monitoring/](monitoring/) | Traefik, khởi tạo database, cấu hình Prometheus và dashboard Grafana |
| [scripts/](scripts/) | Seed thực đơn, bàn, kho và mở demo bốn vai trò |
| [tests/](tests/), [.github/workflows/](.github/workflows/) | Kiểm thử qua gateway, kiểm thử tải Locust và CI |
| [docs/](docs/), [templates/](templates/) | Báo cáo, sơ đồ, đặc tả, kết quả đo và template FastAPI |

## Tự nhận xét

Đồ án đáp ứng mục tiêu trình diễn một ca bán hàng tại bàn qua bốn vai trò. Điểm mạnh nhất là có thể kiểm chứng cách các dịch vụ phối hợp ngay trên giao diện: gọi món thiếu nguyên liệu thì đơn bị từ chối trước khi tới quầy pha chế, còn thông báo thanh toán gửi lại vẫn chỉ tạo một hóa đơn. Hai tình huống này giải thích được vai trò của Saga và idempotency bằng nghiệp vụ của quán. [Luồng đặt món](docs/sequence/order-inventory.md) · [Kiểm thử thanh toán](services/payment-service/tests/test_vnpay.py)

Hạn chế rõ nhất là thời gian nhân viên phải chờ khi nhiều bàn cùng gọi món. Trong lượt thử 100 người dùng đồng thời, 205/205 đơn cuối cùng được kho xác nhận, nhưng p95 của yêu cầu tạo đơn là 11 giây và có 38 lượt phía khách chờ xác nhận quá 45 giây. Lượt thử 50 người dùng còn ghi nhận một phản hồi HTTP 502 chưa xác định được nguyên nhân. Mỗi mức tải mới được đo một lần trong 75 giây trên Docker Desktop. [Số liệu và điều kiện đo](docs/test-results.md)

Ưu tiên cải tiến là đo riêng thời gian từ khi Order ghi đơn đến khi RabbitMQ nhận sự kiện, rồi đến khi Inventory xác nhận giữ kho. Chạy lại cùng kịch bản sau mỗi thay đổi sẽ cho biết bước nào khiến nhân viên phải chờ và việc sửa có thực sự rút ngắn thời gian đó hay không. Với thanh toán, bước nghiệm thu còn lại là hoàn tất một giao dịch đầu cuối bằng tài khoản VNPAY Sandbox của quán.

## Chạy thử từ bản clone mới

Cần Git, Docker cùng Compose v2.24.4 trở lên và Python 3.12 để chạy script seed trên máy. Node.js chỉ cần khi phát triển frontend hoặc mở trình chiếu bốn cửa sổ. Các lệnh sau chạy từ thư mục chứa `docker-compose.yml`.

```sh
git clone https://github.com/thinh170405/cafe-system.git
cd cafe-system
```

Sao chép cấu hình mẫu bằng `Copy-Item .env.example .env` trên PowerShell hoặc `cp .env.example .env` trên macOS/Linux. Đặt `JWT_SECRET` ngẫu nhiên và cập nhật mật khẩu trong `.env`. Nếu đổi tài khoản RabbitMQ, cập nhật cả `RABBITMQ_URL`. Tài khoản quản trị được tạo khi Auth khởi động lần đầu. Ba tài khoản nhân viên được tạo ở bước seed.

```sh
docker compose up --build -d --wait
docker compose ps
python -m pip install -r tests/e2e/requirements.txt
python scripts/seed_demo.py
```

Mở [Nếp Café trên máy đang chạy Docker](http://localhost/). Seed ban đầu tạo 8 món, 10 bàn ở hai khu, nguyên liệu và công thức. Đăng nhập quản trị bằng `ADMIN_USERNAME` / `ADMIN_PASSWORD`, hoặc chọn một tài khoản nhân viên trong bảng trên và dùng `DEMO_USER_PASSWORD` đã đặt trong `.env`. Muốn dừng và giữ dữ liệu, chạy `docker compose stop`. Lần sau chạy `docker compose up -d --wait`.

**Công cụ local.** [Traefik](http://localhost:8080/dashboard/) · [RabbitMQ](http://localhost:15672/) · [Prometheus](http://localhost:9090/) · [Grafana](http://localhost:3000/). Swagger theo từng service dùng [Auth](http://localhost:8001/docs), [Menu](http://localhost:8002/docs), [Order](http://localhost:8003/docs), [Inventory](http://localhost:8004/docs), [Payment](http://localhost:8005/docs) và [Notification](http://localhost:8006/docs) qua Compose override cho môi trường phát triển. Client nghiệp vụ gọi `/api` qua gateway ở cổng 80. [Sequence đăng nhập và truy cập thực đơn](docs/sequence/auth-menu.md)

## Web app POS và quầy pha chế

Mở [Nếp Café](http://localhost/) sau khi Compose chạy và đã seed dữ liệu. Frontend React + Vite được đóng gói vào container `frontend`. Traefik phục vụ web, API và WebSocket trên cùng một địa chỉ. Tại trang đăng nhập, các nút vai trò điền tên tài khoản demo. Mật khẩu của các tài khoản này lấy từ `DEMO_USER_PASSWORD` trong `.env` khi seed.

1. Đăng nhập `waiter1`, chọn bàn trống và **Gọi món**. Chọn món, số lượng, tùy chọn hoặc ghi chú rồi **Gửi đơn**. Quầy POS hiển thị trạng thái chờ kho. Khi kho từ chối, kiểm tra chi tiết đơn và thông báo.
2. Đăng nhập `barista1` ở một phiên riêng. Trong **Quầy pha chế**, bấm **Bắt đầu pha**, sau đó **Xong** trên phiếu của bàn.
3. Quay lại phiên phục vụ và bấm **Đã phục vụ**. Đăng nhập `cashier1`, chọn đơn tại bàn, bấm **Thu tiền** và chọn tiền mặt hoặc QR giả lập. Với QR, chọn kết quả mô phỏng, sau đó mở **Xem hóa đơn**. Đơn đã kết thúc nằm trong lịch sử của bàn.
4. Mở **Giao dịch** để đối chiếu tổng đã thu, tiền mặt và QR theo ngày hoặc toàn bộ thời gian. Thu ngân xem các giao dịch mình thực hiện, admin xem toàn quán. Giao dịch thành công tính vào ngày lập hóa đơn theo giờ Việt Nam. Các lượt đang chờ hoặc thất bại vẫn xuất hiện trong danh sách. Có thể mở lại hóa đơn từ mỗi dòng thành công.

Mỗi tab giữ phiên đăng nhập riêng. Nếu mất WebSocket, màn hình thử kết nối lại và định kỳ đọc trạng thái đơn. Bản phát triển chạy từ `frontend/` bằng `npm ci` và `npm run dev`; Vite chuyển tiếp `/api` về gateway ở cổng 80. Để kiểm tra bản đóng gói, chạy `npm run build`. Ảnh quán ở màn hình đăng nhập được lưu trong ứng dụng để sử dụng khi demo. [Nguồn ảnh](https://images.unsplash.com/photo-1445116572660-236099ec97a0).

Thực đơn demo có ảnh minh họa WebP lưu tại `frontend/public/assets/menu/`. Ảnh do quán cấu hình qua `image_url` được ưu tiên. POS có ảnh mặc định cho cả tám món đã seed từ các bản trước; có thể tìm tên món bằng tiếng Việt có dấu hoặc không dấu.

### Thanh toán qua VNPAY Sandbox

1. Đăng ký merchant thử nghiệm để lấy `vnp_TmnCode` và `vnp_HashSecret`. [Trang đăng ký Sandbox](https://sandbox.vnpayment.vn/devreg/)
2. Tại thư mục `cafe-system`, sao chép `.env.vnpay.example` thành `.env.vnpay`. Điền mã website và khóa ký. Bỏ dấu `#` trước `VNPAY_RETURN_URL` và thay giá trị bằng địa chỉ HTTPS của quán với đường dẫn `/api/payments/vnpay/return`. File riêng này chỉ được Compose nạp cho payment-service. Nếu cần khai báo IP máy chủ cho QueryDr, thêm `VNPAY_SERVER_IP`.
3. Đăng ký với VNPAY địa chỉ IPN `https://<tên-miền-quán>/api/payments/vnpay/ipn`. Khi demo bằng máy cá nhân, dùng tên miền HTTPS hoặc tunnel dẫn về gateway cổng 80. VNPAY cần gọi được IPN từ Internet. [Hướng dẫn tích hợp PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html)
4. Chạy `docker compose up -d --build --wait payment-service frontend`. Tại quầy thu ngân, chọn đơn **Đã phục vụ** → **Thu tiền** → **VNPAY Sandbox** → **Xác nhận thanh toán** → **Mở mã QR trên VNPAY**. Màn hình quầy chờ kết quả trong khi trang QR mở ở tab riêng.
5. Sau khi nhận xác nhận hợp lệ, POS hiển thị số tiền đã thu. Mở chi tiết đơn để xem hóa đơn. Nếu thông báo đến chậm, bấm **Kiểm tra với VNPAY** để tra soát. Chỉ tạo lượt thanh toán mới sau khi lượt trước đã thất bại. Mã checkout có hiệu lực 15 phút. Khi VNPAY chưa trả kết quả cuối cùng, giữ lại mã giao dịch để đối chiếu trên cổng merchant.

Để trình bày offline, chọn **QR giả lập** ngay khi bắt đầu thu tiền. Khi thử trên sandbox, dùng phương thức thử nghiệm được VNPAY hỗ trợ cho tài khoản merchant của bạn. [Hướng dẫn và dữ liệu demo của VNPAY](https://sandbox.vnpayment.vn/apis/vnpay-demo/)

### Quản trị quán

Với tài khoản quản trị, web mở ở **Quản lý món**. Admin thêm/sửa/xóa danh mục và món, chỉnh giá, ảnh, size/topping hoặc tạm ngừng bán. Ở **Nhân viên**, admin tạo tài khoản, đổi vai trò và khóa/mở lại. Trong **Kho**, admin quản lý nguyên liệu, nhập bổ sung, đối chiếu ngưỡng tồn và sửa định lượng cho một phần món. Tên đăng nhập và mật khẩu quản trị nằm trong `ADMIN_USERNAME` và `ADMIN_PASSWORD` của `.env`.

Trong **Sơ đồ bàn**, chọn **Thêm bàn** để khai báo tên và khu vực. Chọn một bàn rồi bấm **Chỉnh sửa bàn** để cập nhật thông tin hoặc trạng thái.

### Trình chiếu bốn vai trò trên Windows

Khởi động Compose, chạy seed ở lần đầu, rồi mở PowerShell tại thư mục `cafe-system`. Máy cần Microsoft Edge và Node.js 22 trở lên.

```powershell
npm --prefix scripts/demo ci
npm --prefix scripts/demo start
```

Chỉ cần chạy lệnh `ci` lần đầu. Giữ cửa sổ lệnh mở trong lúc trình chiếu. Trình khởi chạy đọc tài khoản từ `.env` và mở bốn cửa sổ Edge độc lập theo lưới 2×2. Hàng trên gồm **Phục vụ** và **Pha chế**, hàng dưới gồm **Thu ngân** và **Quản trị**. Gửi đơn ở ô phục vụ, xử lý phiếu ở ô pha chế, xác nhận đã phục vụ rồi thu tiền ở ô thu ngân. Ô quản trị mở ở **Quản lý món**; chọn **Giao dịch** để xem tổng tiền đã thu của quán.

## Kiểm thử

Chạy pytest bên trong từng container sau khi Compose báo healthy. Các bài end-to-end gọi gateway và tạo dữ liệu thử, nên dùng một bộ dữ liệu demo riêng. Workflow chạy Ruff, build Compose, chạy pytest từng service và bộ end-to-end trên GitHub. [Cấu hình CI](.github/workflows/ci.yml)

```sh
docker compose exec auth-service python -m pytest -q
docker compose exec menu-service python -m pytest -q
docker compose exec order-service python -m pytest -q
docker compose exec inventory-service python -m pytest -q
docker compose exec payment-service python -m pytest -q
docker compose exec notification-service python -m pytest -q
python -m pip install -r tests/e2e/requirements.txt
python -m pytest -q tests/e2e
python -m pip install ruff==0.15.12
ruff check .
ruff format --check .
```

Seed đọc thông tin admin và mật khẩu demo từ `.env`. Script có thể chạy lại để bổ sung bản ghi còn thiếu. `POST /api/auth/login` nhận `username` và `password` dạng JSON. Gửi `Authorization: Bearer <access_token>` khi gọi API menu, `/api/auth/me` và API users. Prometheus ở cổng 9090, Grafana ở cổng 3000.

## Demo đặt món và giữ kho

1. Chạy `python scripts/seed_demo.py` để tạo tài khoản, menu, 10 bàn, nguyên liệu và công thức. Seed giữ nguyên số tồn và công thức đã có khi chạy lại.
2. Đăng nhập bằng `cashier1` hoặc `waiter1`. Gọi `GET /api/tables` và `GET /api/menu/products` để lấy ID.
3. Gửi `POST /api/orders` với `table_id` và `items`, mỗi món có `product_id`, `quantity` và `option_ids` nếu có. API trả `201 PENDING`. Dùng `GET /api/orders/{id}` để xem kết quả.
4. Cà phê sữa dùng 20 g cà phê, 30 ml sữa đặc và 1 ly. Sinh tố bơ cần 100 g bơ trong khi seed ban đầu chỉ có 50 g. Hai món minh họa nhánh `CONFIRMED` và `REJECTED`.
5. Với đơn `CONFIRMED`, cashier có thể gọi `POST /api/orders/{id}/cancel`. Kiểm tra bàn được nhả nếu hết đơn đang hoạt động và tồn kho được hoàn sau khi consumer xử lý event.

API thêm món trả `202` với ID thay đổi. Trường `item_changes` trong chi tiết đơn cho biết yêu cầu đang chờ, đã áp dụng hay đã bị từ chối. Order tự từ chối đơn còn `PENDING` sau 120 giây. Có thể điều chỉnh thời gian qua `SAGA_TIMEOUT_SECONDS` trong môi trường phát triển.

## Demo thanh toán và thông báo

Mở [Swagger Payment](http://localhost:8005/docs) và [Swagger Notification](http://localhost:8006/docs). Các bước dưới đây dùng gateway tại `http://localhost`.

1. Khi đơn chuyển sang `SERVED`, thu ngân gửi `POST /api/payments` với Bearer token, header `Idempotency-Key` và body `{"order_id":"<uuid>","method":"cash"}` hoặc `{"order_id":"<uuid>","method":"qr"}`. Nếu Payment đang chờ event SERVED, API trả `409 ORDER_NOT_PAYABLE` và cho phép thử lại cùng key.
2. Tiền mặt trả `completed`. Với QR giả lập, lấy `id` từ giao dịch `pending`, gửi `POST /api/payments/{id}/qr-callback` với body `{"status":"completed"}` hoặc `{"status":"failed"}`. Callback công khai phục vụ demo. Khi thất bại, thử thu lại bằng một key mới.
3. Tra giao dịch bằng `GET /api/payments/{id}`, tra hóa đơn bằng `GET /api/invoices/{order_id}`. Hóa đơn lưu giá và danh sách món tại thời điểm thanh toán. Sau event hoàn tất, Order chuyển đơn sang PAID và nhả bàn khi hết đơn đang hoạt động.
4. Kết nối `ws://localhost/api/notifications/ws?token=<access_token>&channel=floor` bằng token thu ngân. Dùng `GET /api/notifications/recent?channel=floor` với Bearer token để xem tối đa 50 tin mới nhất. Barista dùng kênh `bar`, admin đọc được cả `bar`, `floor` và `admin`.

Kiểm tra luồng gửi đồng thời, QR thất bại và thử lại, hóa đơn, phân quyền kênh và thông báo trực tiếp bằng `python -m pytest -q tests/e2e/test_payment_notification.py`.

## Giám sát và kiểm thử chất lượng

Mở [Cafe Overview](http://localhost:3000/d/cafe-overview/cafe-overview) trong Grafana. Dashboard tự được provision khi Compose khởi động. Ba biểu đồ HTTP dùng cửa sổ 5 phút theo từng service và tính cả các request health/metrics. Biểu đồ trạng thái đơn lấy số đơn hiện tại từ PostgreSQL mỗi lần Prometheus scrape Order.

Chạy `python -m pytest -q tests/e2e/test_retry_dlq.py` để kiểm tra backoff, rollback, deduplication và DLQ. Test dùng vhost RabbitMQ tạm riêng. Chạy `python -m pytest -q tests/e2e/test_observability.py` để xác nhận dashboard, các truy vấn và số đơn theo trạng thái. Nếu Grafana đã đổi tài khoản đăng nhập, đặt `GRAFANA_USER` và `GRAFANA_PASSWORD` trước khi chạy.

### Chạy lại benchmark 50 và 100 người dùng

Các lệnh dưới đây chạy từ thư mục repo sau khi đã build stack chính và có `.env`. Máy cần Docker Compose hỗ trợ `!override` (2.24.4 trở lên). Project `cafe-load` có network và dữ liệu riêng, dùng lại các image `cafe-system-*-service`. Traefik của project test chạy tại cổng 18080 với ForwardAuth và strip prefix. Cấu hình này chỉ route các API dùng cho benchmark.

```powershell
docker compose -p cafe-load -f docker-compose.yml -f tests/load/compose.yml up --no-build -d --wait gateway auth-service menu-service order-service inventory-service payment-service notification-service
python -m venv tests/load/.venv
tests/load/.venv/Scripts/python.exe -m pip install -r tests/load/requirements.txt -r tests/e2e/requirements.txt
tests/load/.venv/Scripts/python.exe tests/load/prepare.py
tests/load/.venv/Scripts/python.exe -m locust -f tests/load/locustfile.py --headless -u 50 -r 10 -t 75s --only-summary --csv "$env:TEMP/cafe50" --host http://127.0.0.1:18080
tests/load/.venv/Scripts/python.exe -m locust -f tests/load/locustfile.py --headless -u 100 -r 10 -t 75s --only-summary --csv "$env:TEMP/cafe100" --host http://127.0.0.1:18080
docker compose -p cafe-load -f docker-compose.yml -f tests/load/compose.yml stop
```

Mỗi người dùng đặt một Cà phê sữa vào một trong 10 bàn, kiểm tra trạng thái đơn mỗi giây, sau đó nghỉ 1–2 giây trước lượt mới. Tài khoản thu ngân đăng nhập trước thời gian đo. Stock đầu lượt đủ cho ít nhất 10.000 đơn sau khi chạy script chuẩn bị. Chờ các đơn PENDING của lượt trước xử lý xong trước khi chạy mức tiếp theo.

Locust ghi thống kê HTTP vào CSV và ghi mốc kết thúc, mã lượt đo cùng số đơn client đã quan sát được vào `*_saga.json`. Xem [kết quả chạy thực tế](docs/test-results.md) để đối chiếu với số saga hoàn tất trong DB.
