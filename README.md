# Nếp Café · Hệ thống quản lý quán cà phê

Nếp Café là web app cho một ca bán hàng tại quán cà phê. Nhân viên phục vụ gửi đơn tại bàn, kho kiểm tra nguyên liệu theo công thức, pha chế nhận phiếu, thu ngân lập hóa đơn và quản trị viên theo dõi số tiền đã thu. Hệ thống có bảy nhóm service nghiệp vụ theo đặc tả và một Notification Service hỗ trợ thông báo. [Đối chiếu đặc tả và phần còn thiếu](docs/doi-chieu-dac-ta-7-service.md).

## Thông tin đề tài

| Nội dung | Thông tin |
|---|---|
| Tên đề tài | Hệ thống quản lý quán cà phê theo kiến trúc microservice với FastAPI |
| Đơn vị | Khoa Công nghệ thông tin, Trường Đại học Tôn Đức Thắng |
| Học phần | Kiến trúc hướng dịch vụ (504070) |
| Thời gian | Học kỳ 1, năm học 2026–2027 |
| Sản phẩm | Web POS, màn hình pha chế, giao diện quản trị, API, bộ kiểm thử và báo cáo |
| Phạm vi demo | Bán tại bàn, thanh toán sau khi phục vụ. Bàn đặt trước là trạng thái giữ bàn. Đặt món hẹn giờ và nhận tiền qua cổng production nằm ngoài phạm vi phiên bản này. |

Phạm vi đã chốt loại quản lý ca làm/chấm công, hoàn tiền và xuất báo cáo Excel. Các yêu cầu này trong đặc tả ban đầu không dùng để đánh giá mức hoàn thành của phiên bản đồ án này; xem [bảng đối chiếu phạm vi](docs/doi-chieu-dac-ta-7-service.md).

**Tài liệu đồ án** · [Báo cáo PDF](docs/Bao-cao-he-thong-quan-ca-phe.pdf) · [Bản Word](docs/Bao-cao-he-thong-quan-ca-phe.docx) · [Nguồn báo cáo chi tiết](docs/Bao-cao-chi-tiet-he-thong-quan-ca-phe.md) · [Đặc tả kiến trúc, API và sự kiện](docs/CAFE_MICROSERVICE_SPEC.md) · [Kết quả kiểm thử tải](docs/test-results.md)

## Chức năng theo vai trò

| Vai trò | Thao tác chính | Tài khoản demo mặc định |
|---|---|---|
| Quản trị | Quản lý món, ảnh, giá, size/topping, tài khoản nhân viên, bàn, nguyên liệu và công thức. Xem lịch sử giao dịch và tổng tiền toàn quán. | `admin` |
| Phục vụ | Chọn bàn, gọi món, ghi chú pha chế, gọi thêm và xác nhận đã phục vụ. | `waiter1` |
| Pha chế | Nhận phiếu khi kho đã giữ nguyên liệu, bắt đầu pha và báo món đã sẵn sàng. | `barista1` |
| Thu ngân | Tạo đơn, thu tiền mặt hoặc QR, mở hóa đơn và đối chiếu các khoản mình đã thu. | `cashier1` |

## Kiến trúc

![Sơ đồ các dịch vụ và hạ tầng của Nếp Café](docs/kien-truc-microservice.png)

Web React/Vite gọi API qua Traefik. Với các API cần đăng nhập, Traefik dùng ForwardAuth để xác thực JWT. Order gọi Menu qua HTTP để chốt tên và giá món tại thời điểm gọi. Order, Inventory, Payment và Notification trao đổi sự kiện qua RabbitMQ. Notification đẩy cập nhật xuống trình duyệt bằng WebSocket.

| Service | Trách nhiệm | Dữ liệu do service quản lý |
|---|---|---|
| `auth-service` | Đăng nhập, làm mới JWT và phân quyền tài khoản | PostgreSQL `auth_db` |
| `menu-service` | Danh mục, món, giá, tùy chọn và trạng thái bán | PostgreSQL `menu_db`, Redis cache danh sách món trong 60 giây |
| `order-service` | Bàn, đơn, giá chụp tại thời điểm gọi và trạng thái phục vụ | PostgreSQL `order_db` |
| `inventory-service` | Công thức, nhập kho, giữ và hoàn nguyên liệu, cảnh báo tồn thấp | PostgreSQL `inventory_db` |
| `payment-service` | Giao dịch, hóa đơn, số tiền đã thu và tra soát VNPAY Sandbox | PostgreSQL `payment_db` |
| `notification-service` | Kênh thông báo cho quầy, pha chế và quản trị | Redis lưu lịch sử thông báo gần nhất |
| `reporting-service` | Báo cáo doanh thu, đơn đã thanh toán và món bán chạy từ sự kiện | PostgreSQL `reporting_db` |
| `table-service` | Phiên bàn, guest token và QR cố định, không cần PIN | PostgreSQL `table_db`; dữ liệu bàn vật lý còn ở Order trong giai đoạn chuyển đổi |

Compose chạy **15 container** gồm tám ứng dụng FastAPI, frontend, Traefik, PostgreSQL, Redis, RabbitMQ, Prometheus và Grafana. Backend dùng Python 3.12 và PostgreSQL; các service hiện hữu dùng Pydantic v2, SQLAlchemy async, asyncpg và Alembic.

### Gọi món bằng QR

Hướng dẫn cấu hình và chạy đồng thời ngrok với VNPAY Sandbox: [docs/HUONG_DAN_NGROK_VNPAY.md](docs/HUONG_DAN_NGROK_VNPAY.md).

Khi dùng ngrok để khách quét bằng điện thoại, đặt `TABLE_PUBLIC_BASE_URL=https://<ten-tunnel>.ngrok-free.dev` trong `.env`, rồi chạy `docker compose up --build -d --no-deps --force-recreate table-service`. QR hiển thị trong POS sẽ chứa URL công khai này ngay cả khi nhân viên mở POS bằng `localhost`. Nếu ngrok cấp URL mới, cập nhật biến và tạo/tải lại QR; QR đã in với URL cũ không tự đổi. Ở lần mở đầu, ngrok miễn phí có thể hiện trang cảnh báo `ERR_NGROK_6024`; khách chọn **Visit Site** để vào trang bàn.

QR cố định của từng bàn hiện ngay trong chi tiết bàn của POS và dẫn tới `/table/<table-id>`. Khách quét QR, phiên bàn được mở tự động và web cấp guest token ngắn hạn để chọn món, gửi yêu cầu; không cần PIN. Khi còn ở `AWAITING_APPROVAL`, khách có thể sửa số lượng, rút món hoặc hủy yêu cầu. Phục vụ xác nhận thì Order mới yêu cầu Inventory giữ nguyên liệu. Phiên `CHECKOUT` chặn gọi món mới; nhân viên đóng phiên sau khi các đơn đã thanh toán, bị hủy hoặc bị từ chối. Ai có ảnh QR đều có thể vào trang bàn, nên nhân viên cần xác nhận yêu cầu của khách trước khi pha chế.

Thanh toán QR giả lập được tắt mặc định (`DEMO_QR_ENABLED=false`). Bật biến này chỉ trong môi trường kiểm thử cục bộ; VNPAY Sandbox dùng IPN đã xác thực để ghi nhận thanh toán thật.

**Tính nhất quán.** Saga giữ nguyên liệu theo công thức trước khi xác nhận đơn: tồn sổ sách chưa giảm, tồn khả dụng bằng tồn sổ sách trừ lượng đã giữ. Khi bắt đầu pha chế (`PREPARING`), kho mới ghi xuất theo định mức và giảm tồn sổ sách dự kiến; hủy trước đó chỉ bỏ lượng đã giữ. Order, Inventory và Payment dùng transactional outbox và nhận diện sự kiện đã xử lý để chịu được việc gửi lại. Payment dùng `Idempotency-Key` và ràng buộc trong PostgreSQL để tránh thu trùng. [Luồng Order–Inventory](docs/sequence/order-inventory.md) · [Luồng Payment–Notification](docs/sequence/payment-notification.md) · [Quy tắc xử lý sự kiện](docs/events.md)

**Kiểm kho.** Số tồn trong hệ thống là số sổ sách dự kiến: xuất theo công thức chỉ là định mức. Quản lý dùng nút **Kiểm kho** nhập số lượng thực đếm; hệ thống lưu số dự kiến, số thực đếm, chênh lệch và ghi chú hao hụt/hỏng/đổ vỡ, rồi điều chỉnh sổ sách về số thực đếm. Xem lại tại **Lịch sử kiểm kho**.

### Bố cục repository

| Thư mục | Nội dung |
|---|---|
| [services/](services/) | Tám ứng dụng FastAPI, gồm Table và Reporting Service |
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

Mở [Nếp Café trên máy đang chạy Docker](http://localhost/). Seed tạo 26 món, 10 bàn ở hai khu, 29 nguyên liệu và công thức tương ứng. Đăng nhập quản trị bằng `ADMIN_USERNAME` / `ADMIN_PASSWORD`, hoặc chọn một tài khoản nhân viên trong bảng trên và dùng `DEMO_USER_PASSWORD` đã đặt trong `.env`. Muốn dừng và giữ dữ liệu, chạy `docker compose stop`. Lần sau chạy `docker compose up -d --wait`.

**Công cụ local.** [Traefik](http://localhost:8080/dashboard/) · [RabbitMQ](http://localhost:15672/) · [Prometheus](http://localhost:9090/) · [Grafana](http://localhost:3000/). Swagger theo từng service dùng [Auth](http://localhost:8001/docs), [Menu](http://localhost:8002/docs), [Order](http://localhost:8003/docs), [Inventory](http://localhost:8004/docs), [Payment](http://localhost:8005/docs) và [Notification](http://localhost:8006/docs) qua Compose override cho môi trường phát triển. Client nghiệp vụ gọi `/api` qua gateway ở cổng 80. [Sequence đăng nhập và truy cập thực đơn](docs/sequence/auth-menu.md)

## Web app POS và quầy pha chế

Mở [Nếp Café](http://localhost/) sau khi Compose chạy và đã seed dữ liệu. Frontend React + Vite được đóng gói vào container `frontend`. Traefik phục vụ web, API và WebSocket trên cùng một địa chỉ. Tại trang đăng nhập, các nút vai trò điền tên tài khoản demo. Mật khẩu của các tài khoản này lấy từ `DEMO_USER_PASSWORD` trong `.env` khi seed.

1. Đăng nhập `waiter1`, chọn bàn trống và **Gọi món**. Chọn món, số lượng, tùy chọn hoặc ghi chú rồi **Gửi đơn**. Quầy POS hiển thị trạng thái chờ kho. Khi kho từ chối, kiểm tra chi tiết đơn và thông báo.
2. Đăng nhập `barista1` ở một phiên riêng. Trong **Quầy pha chế**, bấm **Bắt đầu pha**, sau đó **Xong** trên phiếu của bàn.
3. Quay lại phiên phục vụ và bấm **Đã phục vụ** cho tất cả các đợt gọi món. Đăng nhập `cashier1`, mở chi tiết bàn và chọn **Thanh toán toàn bàn**. Màn hình cộng tất cả Order chưa thanh toán của bàn, gồm từng đợt gọi món. Chọn **Tiền mặt** để hoàn tất ngay hoặc **VNPAY** để tạo QR trên màn hình. Khi hoàn tất, chỉ có một hóa đơn toàn bàn.
4. Mở **Giao dịch** để đối chiếu tổng đã thu, tiền mặt và VNPAY theo ngày hoặc toàn bộ thời gian. Một lần thu toàn bàn xuất hiện thành một dòng; có thể mở hóa đơn gộp từ giao dịch đã hoàn tất.

Mỗi tab giữ phiên đăng nhập riêng. Nếu mất WebSocket, màn hình thử kết nối lại và định kỳ đọc trạng thái đơn. Bản phát triển chạy từ `frontend/` bằng `npm ci` và `npm run dev`; Vite chuyển tiếp `/api` về gateway ở cổng 80. Để kiểm tra bản đóng gói, chạy `npm run build`. Ảnh quán ở màn hình đăng nhập được lưu trong ứng dụng để sử dụng khi demo. [Nguồn ảnh](https://images.unsplash.com/photo-1445116572660-236099ec97a0).

Thực đơn demo có ảnh WebP lưu tại `frontend/public/assets/menu/`, gồm ảnh món do người dùng cung cấp. Ảnh do quán cấu hình qua `image_url` được ưu tiên. Có thể tìm tên món bằng tiếng Việt có dấu hoặc không dấu. Giá và định mức món mới là dữ liệu minh họa, cần chỉnh theo thực tế quán.

### Thanh toán qua VNPAY Sandbox

1. Đăng ký merchant thử nghiệm để lấy `vnp_TmnCode` và `vnp_HashSecret`. [Trang đăng ký Sandbox](https://sandbox.vnpayment.vn/devreg/)
2. Tại thư mục `cafe-system`, sao chép `.env.vnpay.example` thành `.env.vnpay`. Điền mã website và khóa ký. Bỏ dấu `#` trước `VNPAY_RETURN_URL` và thay giá trị bằng địa chỉ HTTPS của quán với đường dẫn `/api/payments/vnpay/return`. Nếu email Sandbox cấp URL thanh toán khác mặc định, đặt `VNPAY_PAY_URL` đúng URL được cấp và `VNPAY_QUERY_URL` theo endpoint QueryDr tương ứng. File riêng này chỉ được Compose nạp cho payment-service. Nếu cần khai báo IP máy chủ cho QueryDr, thêm `VNPAY_SERVER_IP`.
3. Đăng ký với VNPAY địa chỉ IPN `https://<tên-miền-quán>/api/payments/vnpay/ipn`. Khi demo bằng máy cá nhân, dùng tên miền HTTPS hoặc tunnel dẫn về gateway cổng 80. VNPAY cần gọi được IPN từ Internet. [Hướng dẫn tích hợp PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html)
4. Chạy `docker compose up -d --build --wait payment-service frontend`. Tại quầy thu ngân, mở bàn có các đơn **Đã phục vụ** → **Thanh toán toàn bàn** → **VNPAY** → **Tạo mã QR**. POS hiển thị QR dẫn đến trang thanh toán của giao dịch gộp; khách quét bằng điện thoại hoặc thu ngân mở trang trên máy tính.
5. Sau khi nhận IPN hợp lệ, POS hiển thị hóa đơn toàn bàn. Nếu thông báo đến chậm, bấm **Kiểm tra với VNPAY** để tra soát. Bấm **Tạo mã QR VNPAY mới** sẽ tạo mã giao dịch mới và thay mã trước trong hệ thống. Không đưa hai mã cho khách dùng đồng thời: mã cũ có thể vẫn được cổng VNPAY xử lý, cần kiểm tra giao dịch cũ trước khi tạo mã mới. Mã checkout có hiệu lực 15 phút.

Khi trình bày offline, dùng phương thức **Tiền mặt**. Khi thử trên Sandbox, dùng phương thức thử nghiệm được VNPAY hỗ trợ cho tài khoản merchant của bạn. [Hướng dẫn và dữ liệu demo của VNPAY](https://sandbox.vnpayment.vn/apis/vnpay-demo/)

**Lấy IPN URL khi demo trên laptop.** Khi stack chính đã chạy, mở PowerShell tại thư mục `cafe-system` và chạy hai lệnh sau.

```powershell
docker compose -f scripts/demo/vnpay-tunnel.yml up -d
docker compose -f scripts/demo/vnpay-tunnel.yml logs -f tunnel
```

Sao chép địa chỉ HTTPS kết thúc bằng `.trycloudflare.com` trong log. Nhấn Ctrl+C để thoát phần xem log, tunnel vẫn chạy nền. Trên Sandbox, dùng địa chỉ này làm địa chỉ website và thêm `/api/payments/vnpay/ipn` để đăng ký IPN. Trong `.env.vnpay`, đặt `VNPAY_RETURN_URL` thành cùng địa chỉ với đuôi `/api/payments/vnpay/return`, rồi chạy `docker compose up -d --no-deps --force-recreate --wait payment-service`. Mở IPN trực tiếp trong trình duyệt sẽ nhận `RspCode=97` vì yêu cầu thử thiếu chữ ký. Mở quầy thu ngân tại [localhost](http://localhost/).

Kết thúc buổi demo bằng `docker compose -f scripts/demo/vnpay-tunnel.yml down`. Lần tạo tunnel mới sẽ có tên miền mới. Cập nhật cả IPN đã đăng ký và Return URL trước khi tạo giao dịch tiếp theo. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

### Quản trị quán

Với tài khoản quản trị, web mở ở **Quản lý món**. Admin thêm/sửa/xóa danh mục và món, chỉnh giá, ảnh, size/topping hoặc tạm ngừng bán. Ở **Nhân viên**, admin tạo tài khoản, đổi vai trò và khóa/mở lại. Trong **Kho**, admin quản lý nguyên liệu, nhập bổ sung, xem lịch sử nhập xuất/hoàn kho và điều chỉnh kiểm kê, đối chiếu ngưỡng tồn và sửa định lượng cho một phần món. Tên đăng nhập và mật khẩu quản trị nằm trong `ADMIN_USERNAME` và `ADMIN_PASSWORD` của `.env`.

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

1. Khi mọi đơn chưa thanh toán của bàn đã `SERVED`, thu ngân gọi `GET /api/table-payments/tables/{table_id}/bill` để xem tổng. Gửi `POST /api/table-payments` với Bearer token, header `Idempotency-Key` mới và body `{"table_id":"<uuid>","method":"cash"}` hoặc `{"table_id":"<uuid>","method":"vnpay"}`.
2. Tiền mặt trả `completed`. VNPAY trả `pending` và `checkout_url` để hiển thị QR. Mỗi lần gửi với key mới tạo QR/mã giao dịch mới; QR trước được thay thế trong hệ thống. Dùng `POST /api/table-payments/{id}/reconcile` để tra soát lượt đang chờ khi IPN chậm.
3. Tra giao dịch bằng `GET /api/table-payments/{id}`, hóa đơn gộp bằng `GET /api/table-invoices/{payment_id}`. Sau thanh toán, mọi Order trong hóa đơn chuyển `PAID` và bàn được nhả. API `/api/payments` cũ vẫn phục vụ kiểm thử và dữ liệu giao dịch theo từng đơn trước đây; POS dùng API gộp toàn bàn.
4. Kết nối `ws://localhost/api/notifications/ws?token=<access_token>&channel=floor` bằng token thu ngân. Dùng `GET /api/notifications/recent?channel=floor` với Bearer token để xem tối đa 50 tin mới nhất. Barista dùng kênh `bar`, admin đọc được cả `bar`, `floor` và `admin`.

Kiểm tra luồng gộp toàn bàn qua gateway bằng `python -m pytest -q tests/e2e/test_table_checkout.py`; kiểm tra giao dịch VNPAY mới, IPN, mã QR cũ và hóa đơn gộp bằng `docker compose exec -T payment-service python -m pytest -q`.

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
