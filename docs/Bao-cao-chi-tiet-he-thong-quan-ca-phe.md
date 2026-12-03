# BÁO CÁO ĐỒ ÁN CUỐI KỲ

## Nếp Café: hệ thống quản lý quán cà phê theo kiến trúc microservice

Trường Đại học Tôn Đức Thắng, Khoa Công nghệ thông tin
Học phần Kiến trúc hướng dịch vụ (504070)
Học kỳ 1, năm học 2026–2027
Ngày cập nhật: 03/12/2026

## Tóm tắt

Phần phân tích trách nhiệm, database, API, liên kết và kỹ thuật của từng service, đặc biệt là Payment, nằm trong [báo cáo kỹ thuật từng service](BAO_CAO_TUNG_SERVICE.md). [Slide bảo vệ với ERD hoàn chỉnh](Slide-bao-cao-do-an-Nep-Cafe-ERD-hoan-chinh.pptx) trình bày các nội dung chính và sơ đồ.

Nếp Café là ứng dụng web phục vụ quy trình tại quán: quản lý thực đơn và bàn, gọi món tại quầy hoặc từ QR ở bàn, giữ nguyên liệu, pha chế, phục vụ, thanh toán, thông báo và báo cáo. Hệ thống dùng tám ứng dụng FastAPI: bảy service nghiệp vụ Auth, Menu, Table, Order, Inventory, Payment, Reporting và một Notification Service. Frontend React/Vite gọi qua Traefik; PostgreSQL, RabbitMQ và Redis đảm nhiệm lưu trữ và truyền tin. Docker Compose hiện khai báo 15 container.

Bản báo cáo này mô tả **mã nguồn đang có**, không coi các chức năng dự kiến là đã hoàn tất. Các giao dịch liên service dùng sự kiện; Order–Inventory là một saga, còn Payment dùng khóa idempotency để chống thu trùng. Định lượng công thức chỉ cho số tồn sổ sách dự kiến. Kiểm kho nhập số thực đếm, lưu chênh lệch và hiệu chỉnh sổ sách; vì vậy hao hụt thực tế vẫn được ghi nhận.

Bộ dữ liệu demo có 26 món thuộc năm danh mục, 29 nguyên liệu, công thức cho mọi món, 10 bàn thuộc hai khu và tài khoản nhân viên mẫu. Script seed giữ nguyên dữ liệu đã có khi chạy lại. Phạm vi phiên bản này không gồm ca làm/chấm công, hoàn tiền, xuất Excel, thanh toán VNPAY production hoặc ứng dụng mobile riêng.

## 1. Bài toán và mục tiêu

Trong ca bán hàng, phục vụ cần biết bàn và món nào còn nhận được, pha chế cần nhận đúng thứ tự, thu ngân cần biết đơn nào đủ điều kiện thu tiền, còn quản lý cần nhìn doanh thu và tồn kho. Nếu mỗi bộ phận ghi nhận riêng, giá món có thể đổi giữa lúc đặt và thu, một yêu cầu gửi lại có thể tạo giao dịch trùng, và số lượng nguyên liệu theo công thức có thể bị nhầm với số đếm thực tế.

Hệ thống đặt ra năm mục tiêu: (1) chốt tên, giá và tùy chọn tại thời điểm khách gọi; (2) chỉ xác nhận đơn khi kho giữ được định mức nguyên liệu; (3) theo dõi trạng thái từ tiếp nhận đến đã thanh toán; (4) chống xử lý lặp ở các điểm nhận sự kiện và thanh toán; (5) để người quản lý đối chiếu tồn sổ sách với kết quả kiểm kho. Kết quả phải có thể quan sát qua giao diện, API, log, trạng thái hàng đợi và dữ liệu kiểm thử.

### 1.1 Tác nhân và quyền

| Tác nhân | Quyền chính | Giới hạn |
|---|---|---|
| Admin | Quản lý tài khoản, menu, bàn, kho; xem báo cáo và giao dịch | Không có đặc quyền bỏ qua quy tắc trạng thái đơn |
| Cashier | Tạo đơn, thanh toán toàn bàn, xem giao dịch/hóa đơn, thao tác phiên bàn | Không sửa công thức hoặc tài khoản |
| Waiter | Mở bàn, tạo đơn, duyệt yêu cầu QR, xác nhận đã phục vụ | Không thu tiền hoặc sửa kho |
| Barista | Xem đơn đã xác nhận, bắt đầu pha chế, báo món sẵn sàng | Không tự xác nhận thanh toán |
| Khách tại bàn | Quét QR, xem menu, gửi/sửa/hủy yêu cầu trước khi duyệt | Chỉ truy cập phiên bàn và yêu cầu của mình |

### 1.2 Phạm vi đã chốt

Quán bán tại bàn và thu một lần cho toàn bộ các đợt gọi món đã phục vụ của bàn. Bàn có thể được đánh dấu giữ chỗ, nhưng chưa có lịch đặt bàn theo khung giờ. QR cố định của từng bàn hiện trong POS, không yêu cầu PIN. VNPAY chỉ tích hợp môi trường Sandbox; QR thanh toán giả lập mặc định bị tắt. Chưa có hoàn tiền, thanh toán từng phần hay xuất Excel. Quản lý ca làm và chấm công đã được loại khỏi phạm vi đồ án.

## 2. Cấu trúc hệ thống và trách nhiệm dữ liệu

![Sơ đồ kiến trúc các service và hạ tầng](kien-truc-microservice.png)

Luồng truy cập chính là `Trình duyệt → Traefik → service FastAPI`. Với API nhân viên, gateway gọi ForwardAuth để xác thực JWT, rồi chuyển định danh và vai trò tới service đích. Những API phục vụ khách hoặc callback VNPAY có route riêng. Các service không truy vấn thẳng database của nhau. Khi cần dữ liệu đồng bộ tức thời, Order gọi Menu để chụp giá và Table gọi Order để kiểm tra điều kiện phiên; thay đổi trạng thái liên service được phát qua RabbitMQ.

| Thành phần | Trách nhiệm và dữ liệu sở hữu |
|---|---|
| Auth Service | Tài khoản, mật khẩu băm, vai trò, access/refresh token và thu hồi token qua phiên bản token; `auth_db` |
| Menu Service | Danh mục, món, giá, ảnh, tùy chọn, khả dụng; `menu_db`, cache Redis có thời hạn |
| Table Service | Phiên bàn tự mở khi quét QR, guest token băm và QR cố định; `table_db` |
| Order Service | Bàn vật lý, đơn, dòng món, giá chụp khi đặt, trạng thái, yêu cầu thêm món và outbox; `order_db` |
| Inventory Service | Nguyên liệu, định lượng, lượng đã giữ, tồn sổ sách, nhập hàng, lịch sử biến động và kiểm kho; `inventory_db` |
| Payment Service | Giao dịch và hóa đơn gộp toàn bàn, bản chiếu trạng thái đơn, VNPAY Sandbox và outbox; `payment_db` |
| Reporting Service | Bản chiếu sự kiện thanh toán/đơn và chỉ số báo cáo; `reporting_db` |
| Notification Service | Tin gần nhất và WebSocket theo kênh; Redis |

Ranh giới hiện tại có một ngoại lệ có chủ ý: **bàn vật lý nằm trong Order**, còn Table quản lý phiên bàn và xác thực khách. Khi muốn Table sở hữu toàn bộ bàn, cần migration dữ liệu và thay các truy vấn phụ thuộc. Báo cáo không gộp hai quyền sở hữu này thành một service giả định.

### 2.1 Hạ tầng và số container

Compose có tám ứng dụng FastAPI, một frontend Nginx, một gateway Traefik và năm thành phần hạ tầng là PostgreSQL, RabbitMQ, Redis, Prometheus, Grafana. PostgreSQL dùng bảy database nghiệp vụ riêng trên một server. Tách database giúp mỗi service tự quản lý bảng và migration, nhưng **không** đồng nghĩa tách máy chủ hoặc tách khả năng chịu lỗi của PostgreSQL. RabbitMQ dùng topic exchange `cafe.events`. Prometheus lấy metrics, Grafana hiển thị dashboard. Docker healthcheck kiểm tra khả năng sẵn sàng của container.

### 2.2 Tổ chức mã nguồn

`services/` chứa ứng dụng và migration theo từng service. Trong mỗi service, route FastAPI nhận và kiểm tra yêu cầu, schema Pydantic quy định hợp đồng dữ liệu, service xử lý quy tắc nghiệp vụ, repository thao tác database, worker nhận/phát sự kiện. `frontend/` chứa POS, màn hình pha chế, trang quản trị và trang khách tại bàn. `gateway/`, `infra/`, `monitoring/` chứa cấu hình triển khai; `scripts/` chứa seed/demo; `tests/` chứa kịch bản qua gateway và kiểm thử tải; `docs/` chứa đặc tả và kết quả đo.

## 3. Cách xây dựng hệ thống

### 3.1 Khởi tạo từng service

Mỗi service được đóng gói thành image Python 3.12 với FastAPI. Route công khai trả schema xác định; quy tắc nghiệp vụ đặt ở lớp service để route không phải tự phối hợp SQL. SQLAlchemy async và asyncpg truy cập PostgreSQL. Alembic đánh số migration riêng theo service; container áp dụng migration lúc khởi động. Cấu hình môi trường đọc từ `.env` và được kiểm tra bởi Pydantic Settings. `/health` là kiểm tra sống; `/health/ready` dùng cho Compose chờ service sẵn sàng.

### 3.2 Định tuyến và xác thực

Traefik định tuyến `/api/...` theo prefix, bỏ `/api` trước khi chuyển tới service. Với API bảo vệ, middleware ForwardAuth gọi Auth Service để xác minh Bearer token. Auth trả `X-User-Id` và `X-User-Role`; service đích kiểm tra vai trò trên route và nghiệp vụ. Route guest dùng token do Table cấp; route IPN/return của VNPAY được mở công khai nhưng Payment xác minh chữ ký và thông tin giao dịch. Không được coi việc mở route callback là tin tưởng nội dung callback.

### 3.3 Phát triển theo đường đi của một đơn

Trình tự xây dựng có thể tái hiện từ mã nguồn: dựng hạ tầng và Auth/Menu; thêm Order và Inventory với saga giữ nguyên liệu; thêm Payment và Notification; bổ sung Table/QR guest; bổ sung Reporting và kiểm kho. Mỗi bước có migration, API, giao diện và kịch bản kiểm thử tương ứng. Sơ đồ tại `docs/kien-truc-microservice.drawio` và các sequence trong `docs/sequence/` giải thích thông điệp; đặc tả `docs/CAFE_MICROSERVICE_SPEC.md` mô tả hợp đồng hiện hành.

### 3.4 Đường đi của một HTTP request trong mã

Ví dụ `POST /api/orders`: Traefik xác thực và chuyển request vào route tại `services/order-service/app/api/routes.py`. Schema trong `app/schemas/domain.py` kiểm tra kiểu UUID, số lượng và cấu trúc dòng món. Lớp `app/services/orders.py` kiểm tra bàn, trạng thái, quyền và gọi Menu; repository thực hiện các lệnh SQL. Session database bao quanh tác vụ, nên việc ghi đơn và ghi outbox cùng thành công hoặc cùng rollback. Route trả dữ liệu đơn cho frontend; thành công HTTP ở bước này chưa có nghĩa Inventory đã xác nhận. Frontend tiếp tục theo dõi trạng thái qua API và thông báo.

Mẫu tương tự được áp dụng cho Inventory: route `services/inventory-service/app/api/routes.py` chỉ nhận dữ liệu và cấp phụ thuộc; `app/services/inventory.py` quyết định giữ, xuất theo công thức, nhả giữ hoặc kiểm kho; `app/repositories/inventory.py` khóa hàng và cập nhật. Phần này quan trọng vì hai đơn đồng thời cùng cần một nguyên liệu không được cùng nhìn thấy số khả dụng cũ rồi cùng giữ vượt số có sẵn. Mọi phép kiểm và giữ các nguyên liệu của một yêu cầu diễn ra trong transaction với khóa cần thiết.

### 3.5 Thiết kế hợp đồng API và event

Lúc thêm một chức năng, xác định trước nguồn dữ liệu có thẩm quyền. Giá sản phẩm ở Menu; Order giữ snapshot sau khi nhận; tồn kho ở Inventory; xác nhận tiền ở Payment. API đồng bộ chỉ dùng khi caller phải có kết quả tức thời để tiếp tục, như lấy giá khi lập đơn. Những thay đổi trạng thái mà service khác có thể xử lý sau được biểu diễn thành event có tên rõ ràng và payload đủ dùng. Mỗi event có `event_id` để chống xử lý lặp và `correlation_id` để truy vết. Khi đổi payload, cần giữ khả năng đọc phiên bản đã phát trước đó hoặc có kế hoạch migration/replay; envelope hiện đặt `version=1`.

HTTP dùng mã lỗi có cấu trúc, ví dụ 401 khi thiếu xác thực, 403 khi không đúng vai trò, 404 khi không tìm thấy tài nguyên, 409 khi xung đột trạng thái hoặc thiếu kho. Client không nên thử lại mù quáng một thao tác đã được ghi; cần dùng `Idempotency-Key` cho điểm tạo giao dịch và đọc lại trạng thái với mã đơn. Thông báo WebSocket dùng để cập nhật nhanh, còn API/database là nguồn dữ liệu bền vững khi trình duyệt mất kết nối.

### 3.6 Migration và tương thích dữ liệu cũ

Mỗi database có chuỗi migration Alembic riêng. Khi thêm chức năng kiểm kho, Inventory bổ sung bảng `stock_counts` thay vì ghi đè lịch sử biến động; bản ghi kiểm kho giữ cả số trước và sau để giải thích chênh lệch. Khi tách lượng đã giữ khỏi tồn sổ sách, migration thêm `reserved_quantity` và cờ `legacy_deducted` cho reservation cũ: reservation trước migration đã giảm sổ sách nên không được trừ thêm lần nữa lúc đơn sang pha chế. Cách nâng cấp này giữ dữ liệu đang dùng mà vẫn cho đơn mới theo quy tắc mới.

Về vận hành, migration phải chạy trước khi service nhận request. Sau nâng cấp cần kiểm tra revision hiện tại, healthcheck, một đơn cũ đang mở và một đơn mới. Việc hạ phiên bản migration có thể bỏ cột/bảng mới và mất lịch sử mới; không nên coi `downgrade` là phương án thay backup PostgreSQL. Với dữ liệu thật, cần sao lưu và thử migration trên bản sao trước khi áp dụng.

### 3.7 Xây dựng frontend và dữ liệu demo

Frontend chia màn hình theo công việc: POS xem bàn/menu/đơn và QR cố định; quầy pha chế xem phiếu; admin quản lý danh mục, tài khoản, kho và báo cáo; trang khách ở `/table/{table_id}` không yêu cầu PIN. Client gọi `/api` cùng origin với web để tránh phải nhúng địa chỉ từng service. Các thay đổi bất đồng bộ được hiển thị bằng trạng thái đang chờ và làm mới dữ liệu, không tự giả định đã hoàn tất. Ảnh món được đặt trong `frontend/public/assets/menu/` và lưu URL tương ứng ở Menu.

Script seed dùng chính API qua gateway, do đó kiểm tra được cả đăng nhập, định tuyến và quyền quản trị khi nạp dữ liệu. Nó tra tên trước khi tạo nhân viên/danh mục/món/bàn/nguyên liệu, rồi chỉ ghi công thức còn thiếu. Cách này hữu ích cho demo vì chạy lại không đặt lại số đã kiểm kho hay giá đã chỉnh. Khi đổi tên món sau khi seed, tên cũ và tên mới có thể cùng tồn tại; đây là giới hạn của việc đồng nhất dữ liệu mẫu theo tên thay vì mã nghiệp vụ ổn định.

## 4. Thiết kế dữ liệu

### 4.1 Danh tính, menu và bàn

Auth lưu username duy nhất, hash mật khẩu, vai trò và trạng thái tài khoản. Token mang danh tính và được kiểm tra cùng phiên bản token để đăng xuất/thu hồi. Menu tách danh mục, sản phẩm và tùy chọn; ảnh món là URL phục vụ từ frontend. Giá hiện tại trong Menu không được dùng để tính lại đơn cũ: Order lưu `product_name`, giá cơ bản, lựa chọn và giá của từng dòng ngay khi đặt.

Order lưu bàn vật lý với tên, khu và trạng thái. Table lưu phiên `OPEN`, `CHECKOUT` hoặc đã đóng cùng guest token băm. Một bàn chỉ có một phiên chưa đóng; phiên được mở tự động khi khách quét QR lần đầu. Đóng phiên thu hồi guest token. QR dẫn về đường `/table/{table_id}` và hiện sẵn trong POS. Vì ảnh QR có thể bị sao chép, mọi yêu cầu gọi món vẫn cần nhân viên xác nhận.

### 4.2 Đơn, kho và thanh toán

Order tách đơn và dòng món; `item_changes` theo dõi lần gọi thêm với `change_id`. Dữ liệu snapshot giữ được giá lịch sử khi Menu thay đổi. Inventory có `ingredients`, `recipes`, `stock_reservations`, `stock_reservation_items`, `stock_movements`, `stock_counts`, dấu xử lý sự kiện, bảng đánh dấu đơn đã kết thúc và outbox. Reservation chứa lượng đã giữ cho mỗi nguyên liệu. `stock_quantity` là **tồn sổ sách dự kiến**; `reserved_quantity` là phần dành cho các đơn chưa bắt đầu pha; tồn khả dụng bằng hiệu của hai số. `stock_counts` lưu số sổ sách trước kiểm, số thực đếm, chênh lệch, ghi chú, người kiểm và thời điểm.

Payment lưu giao dịch, phương thức, trạng thái, mã tham chiếu VNPAY, idempotency key và hóa đơn. Bản chiếu Order trong Payment chỉ cung cấp dữ liệu đủ để quyết định có thể thu và giá phải thu. Reporting dựng read model từ sự kiện, không tính doanh thu bằng cách truy vấn trực tiếp Payment DB. Vì nhận event bất đồng bộ, báo cáo có thể trễ ngắn so với màn hình thanh toán.

### 4.3 Khóa, ràng buộc và dữ liệu lịch sử

ID nghiệp vụ dùng UUID để service phát sinh mã mà không cần hỏi một bộ đếm chung. Khóa ngoại nằm trong database của từng service, chẳng hạn dòng công thức tham chiếu nguyên liệu trong Inventory; giữa Order và Payment chỉ lưu `order_id` cùng snapshot, không tạo khóa ngoại xuyên database. Ràng buộc duy nhất của tên hoặc mã idempotency giúp phát hiện thao tác trùng ở tầng database thay vì chỉ dựa vào kiểm tra ở Python.

Lịch sử không nên được tính lại từ trạng thái hiện tại. Order giữ giá đã chụp, Payment giữ hóa đơn lúc thu, stock movement giữ biến động sổ sách, stock count giữ số thực đếm trước/sau. Một bản ghi xuất theo công thức không chứng minh nguyên liệu thật đã hao đúng mức đó; một bản ghi kiểm kho là điểm đối chiếu độc lập. Khi tra nguyên nhân lệch, quản lý cần xem cả hai nguồn và ghi chú kiểm kho theo thời gian.

## 5. Quy trình gọi món và saga Order–Inventory

1. Nhân viên chọn bàn, món và số lượng. Order hỏi Menu để kiểm tra món còn bán, chụp tên/giá/tùy chọn, ghi đơn `PENDING` và event `order.created` vào outbox trong cùng transaction. API trả mã đơn để giao diện theo dõi.
2. Relay gửi event tới RabbitMQ. Inventory khóa các nguyên liệu liên quan, tính tổng `định lượng × số phần`, so với `stock_quantity − reserved_quantity`. Thiếu một nguyên liệu thì phát `inventory.failed` và không giữ phần còn lại.
3. Nếu đủ, Inventory tăng lượng giữ, ghi reservation và phát `inventory.reserved`. Order nhận event, chuyển đơn sang `CONFIRMED`. Tồn sổ sách chưa giảm; đơn khác chỉ nhìn thấy lượng khả dụng còn lại.
4. Phục vụ có thể gọi thêm khi đơn còn `PENDING` hoặc `CONFIRMED`. Lần thêm có `change_id` riêng. Inventory giữ thêm trước khi Order cập nhật dòng món và tổng tiền. Lần thêm thiếu kho bị từ chối mà các món cũ vẫn giữ nguyên.
5. Nếu hủy đơn `CONFIRMED`, Inventory bỏ reservation và nhả lượng đã giữ. Nếu đơn chuyển sang `PREPARING`, Inventory ghi tiêu hao theo công thức một lần, giảm tồn sổ sách và xóa lượng giữ. Barista tiếp tục `READY`, waiter xác nhận `SERVED`.

Các trạng thái được mã nguồn hỗ trợ gồm `AWAITING_APPROVAL`, `PENDING`, `CONFIRMED`, `PREPARING`, `READY`, `SERVED`, `PAID`, `CANCELLED`, `REJECTED`. API chặn chuyển trạng thái sai hoặc thiếu vai trò. Đơn `PENDING` quá thời hạn cấu hình có thể bị từ chối để không chờ vô hạn. Consumer có dấu event đã xử lý và transaction bao trùm thay đổi dữ liệu cùng dấu đó; khi RabbitMQ giao lại cùng event, không trừ kho lần nữa. Reservation cũ từ phiên bản trước migration được đánh dấu đã trừ để tránh trừ lặp khi nâng cấp.

### 5.1 Gọi món từ QR

Khách quét QR, vào trang bàn và được cấp guest token ngắn hạn không cần PIN. Khi phiên `OPEN`, khách tạo yêu cầu có `Idempotency-Key`; Order đặt trạng thái `AWAITING_APPROVAL`. Khách có thể sửa lượng, xóa dòng hoặc hủy trước khi nhân viên quyết định. Waiter duyệt mới đưa đơn vào saga giữ kho; từ chối thì kết thúc yêu cầu. `CHECKOUT` chặn yêu cầu mới; đóng phiên chỉ khi các đơn thuộc phiên đã thanh toán, hủy hoặc bị từ chối. Guest token không được đưa vào QR công khai.

## 6. Kho: định mức, thực đếm và hao hụt

Công thức là định mức quản lý, **không phải phép đo trực tiếp**. Ví dụ một ly dùng 20 g hạt cà phê. Khi đơn bắt đầu pha, sổ sách giảm 20 g. Trong thực tế có thể xay rơi, đổ, hỏng hoặc thay đổi định lượng; hệ thống không suy ra được các khoản này chỉ từ đơn hàng. Người quản lý kiểm kho bằng cách nhập số còn thực đếm cho từng nguyên liệu. Giao dịch kiểm kho lưu:

`chênh lệch = số thực đếm − số sổ sách trước kiểm`.

Nếu sổ sách là 75 g và thực đếm 70 g, bản ghi có chênh lệch `−5 g`, ví dụ ghi chú “đổ vỡ khi pha chế”. Sau khi ghi, sổ sách lấy 70 g làm mốc mới. Lịch sử biến động giữ lần điều chỉnh có chiều tăng/giảm; lịch sử kiểm kho giữ thêm hai số gốc và người thao tác. Giao diện Kho hiển thị tồn sổ sách, lượng đã giữ, lượng khả dụng, nút Kiểm kho và tab Lịch sử kiểm kho. Cảnh báo tồn thấp căn cứ vào lượng khả dụng.

Nhập kho là phép cộng có chủ đích; kiểm kho là phép thay mốc từ kết quả thực đếm. Hai thao tác có ý nghĩa khác nhau và được ghi riêng. Phiên bản này chưa có quy trình nhiều người duyệt chênh lệch, ảnh chứng từ hoặc tính giá vốn; đây là giới hạn khi áp dụng ở cửa hàng thật.

## 7. Thanh toán và hóa đơn

Thu ngân mở chi tiết bàn để xem toàn bộ Order chưa thanh toán và tổng tiền. Chỉ có thể chốt khi tất cả đã `SERVED`; Order khóa bàn để chặn gọi thêm. Payment tạo một giao dịch gộp theo `table_id` với `Idempotency-Key` và snapshot của từng Order. Tiền mặt hoàn tất ngay. Chọn VNPAY Sandbox tạo đường thanh toán đã ký bằng HMAC-SHA512, dùng tổng tiền phía server và mã tham chiếu riêng; mỗi lần bấm tạo mới dùng key và mã giao dịch mới, lượt trước được đánh dấu hết hiệu lực trong hệ thống. Payment kiểm tra IPN: chữ ký, mã website, mã giao dịch, số tiền và trạng thái; **return URL chỉ hiển thị kết quả**, không ghi nhận tiền. Khi IPN đến chậm, API tra soát dùng QueryDr. QR cũ vẫn có thể được cổng VNPAY xử lý, nên thu ngân cần kiểm tra trước khi đưa mã mới cho khách.

Thanh toán thành công ghi một giao dịch, một hóa đơn toàn bàn và một `payment.completed` cho từng Order cùng transaction. Order nhận event chuyển các đơn sang `PAID`, nhả bàn khi không còn đơn hoạt động. Reporting nhận giá trị của từng Order để tổng doanh thu không bị nhân đôi; lịch sử Payment chỉ tính giao dịch gộp một lần. Notification báo qua WebSocket. Khóa idempotency cùng ràng buộc trong database ngăn một lần gửi lại tạo thêm khoản thu. Hóa đơn lưu danh sách món, giá và tổng tại thời điểm thanh toán. Hệ thống chưa có hoàn tiền hoặc cổng VNPAY production.

## 8. Hợp đồng sự kiện và chịu lỗi

Envelope event phiên bản 1 có `event_id`, `event_type`, `occurred_at`, `correlation_id`, `producer`, `version` và `payload`. Exchange `cafe.events` là topic durable, routing key trùng tên sự kiện. Các event chính gồm `product.updated`, `order.created`, `order.items_added`, `order.status_changed`, `order.cancelled`, `order.rejected`, `inventory.reserved`, `inventory.failed`, `payment.completed`, `payment.failed`. Mỗi consumer chỉ đăng ký routing key cần thiết.

Order, Inventory và Payment dùng **transactional outbox**: ghi thay đổi nghiệp vụ và event vào cùng database transaction, relay mới phát lên RabbitMQ. Cách này tránh tình huống đã ghi đơn nhưng mất event do tiến trình chết giữa hai thao tác. Consumer lưu `event_id` đã xử lý trong cùng transaction với tác dụng nghiệp vụ. Khi handler lỗi, worker rollback và thử lại theo lịch 1, 2, 4 giây; sau các lần thử không thành công, message chuyển sang dead letter để điều tra. `correlation_id` nối log của nhiều service cho cùng một yêu cầu.

Những bảo đảm này là xử lý ít nhất một lần kèm idempotency, không phải một giao dịch ACID xuyên tất cả database. Read model và trạng thái tại các service có thể lệch nhau trong thời gian ngắn. Giao diện hiển thị trạng thái `PENDING`/`pending` thay vì giả định phản hồi HTTP đồng nghĩa công việc liên service đã hoàn tất.

## 9. Notification, Reporting và giám sát

Notification nhận sự kiện, lưu tối đa 50 tin gần nhất trong Redis và đẩy qua WebSocket theo kênh `bar`, `floor`, `admin` phù hợp quyền người dùng. Redis giúp phiên trình duyệt mới đọc lại tin gần nhất. WebSocket là kênh hiển thị, không thay thế trạng thái bền vững trong database nghiệp vụ.

Reporting nhận `order.status_changed` và `payment.completed`, đánh dấu event đã xử lý rồi cập nhật read model. API tổng quan theo ngày giờ Việt Nam trả số đơn đã trả, doanh thu thực thu, giá trị đơn trung bình, doanh thu theo ngày/phương thức/nguồn POS–QR, số đơn hủy/từ chối và mười món bán chạy. Vì dữ liệu đến qua RabbitMQ, báo cáo có độ trễ nhỏ; dữ liệu trước lúc queue Reporting được tạo chưa được replay tự động.

Prometheus lấy metrics HTTP; Grafana hiển thị lưu lượng, độ trễ, mã lỗi và trạng thái đơn. Log JSON có service và correlation ID. Khi một đơn chờ lâu, có thể lần theo: phản hồi của Order, outbox chưa publish, độ dài queue RabbitMQ, dấu processed event của Inventory, trạng thái đơn mới và log cùng correlation ID. Dashboard là quan sát vận hành, không thay thế kiểm tra số tiền trong Payment DB.

## 10. API tiêu biểu

| Nhóm | Đường dẫn công khai qua gateway | Ý nghĩa |
|---|---|---|
| Auth | `POST /api/auth/login`, `POST /api/auth/refresh`, `GET /api/auth/me`, `POST /api/auth/logout` | Đăng nhập và vòng đời token |
| Menu | `GET/POST /api/menu/categories`, `GET/POST /api/menu/products`, `PATCH /api/menu/products/{id}/availability` | Quản lý danh mục, món và tình trạng bán |
| Bàn | `GET/POST /api/tables`, `GET /api/table-qr/{id}.svg`, `POST /api/table-sessions/{id}/guest`, `/checkout`, `/close` | Bàn vật lý, QR và phiên khách tự mở |
| Khách | `GET /api/guest/menu/products`, `POST /api/guest/orders`, `PATCH /api/guest/orders/{id}/items/{item_id}` | Xem menu và gửi/sửa yêu cầu |
| Order | `POST/GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/decision`, `/items`, `/cancel`, `PATCH /api/orders/{id}/status` | Vòng đời đơn và thêm món |
| Inventory | `GET/POST/PUT /api/inventory/ingredients`, `POST /api/inventory/ingredients/{id}/import`, `/count`, `GET /api/inventory/counts`, `/movements`, `GET/PUT /api/inventory/recipes/{product_id}` | Kho, định mức và kiểm kho |
| Payment | `POST/GET /api/payments`, `GET /api/invoices/{order_id}`, `GET /api/payments/vnpay/ipn`, `/return` | Giao dịch và hóa đơn |
| Reporting | `GET /api/reports/overview` | Tổng quan theo khoảng ngày |
| Notification | `GET /api/notifications/recent`, `WS /api/notifications/ws` | Tin gần nhất và cập nhật trực tiếp |

Danh sách chi tiết, phương thức, quyền và tham số nằm trong OpenAPI của từng service và `docs/CAFE_MICROSERVICE_SPEC.md`. Route khách, IPN và QR công khai không dùng cùng middleware nhân viên; chúng có cơ chế kiểm tra riêng.

## 11. Dữ liệu mẫu và cách nạp

`python scripts/seed_demo.py` đăng nhập bằng tài khoản quản trị từ `.env`, tạo ba tài khoản `cashier1`, `waiter1`, `barista1` nếu chưa có, năm danh mục, 26 món, 10 bàn thuộc khu A/B, 29 nguyên liệu và công thức cho mọi món. Tất cả món có đường dẫn ảnh phục vụ bởi frontend. Đợt bổ sung này dùng 17 ảnh món do người dùng cung cấp, không đưa ảnh Zalo vào thực đơn và không nhân đôi ảnh bánh táo trùng. Giá và định mức mới chỉ là dữ liệu minh họa.

| Danh mục | Số món | Ví dụ |
|---|---:|---|
| Cà phê | 9 | Cà phê đen, Cà phê sữa, Bạc xỉu, Cappuccino, Cà phê muối, Cold brew, Espresso |
| Trà | 4 | Trà đào, Trà vải, Trà đào cam sả, Trà vải hoa nhài |
| Sinh tố | 5 | Sinh tố bơ, Sinh tố chuối cacao, Sinh tố dâu, Sinh tố xoài |
| Nước đặc biệt | 5 | Chocolate đá xay, nước ép cam, hai món soda, cà phê socola anh đào |
| Bánh | 3 | Bánh tiramisu, Bánh tiramisu cacao, Bánh táo mini kem vani |

Seed tra dữ liệu hiện có theo tên, chỉ tạo bản ghi còn thiếu và chỉ gán công thức khi món chưa có công thức. Chạy lại **không đặt lại số tồn**, giá hoặc công thức đã được người quản lý sửa; điều này tránh xóa dữ liệu demo đang dùng. Giá và định mức là **dữ liệu minh họa**, cần hiệu chỉnh theo thực đơn, đơn vị đo và quy cách thực tế của quán trước khi dùng thật. Seed không tự tạo giao dịch thanh toán hoặc doanh thu giả để Reporting luôn phản ánh các đơn đã đi qua luồng nghiệp vụ.

## 12. Triển khai và tái lập

Máy phát triển cần Docker Desktop/Compose, Python để chạy seed và cổng 80 còn trống. Từ thư mục repository, tạo `.env` theo `.env.example`, đặt bí mật JWT và mật khẩu phù hợp, sau đó chạy:

```powershell
docker compose up --build -d --wait
python -m pip install -r tests/e2e/requirements.txt
python scripts/seed_demo.py
docker compose ps
```

Mở `http://localhost/` cho ứng dụng. Các service dev có Swagger trên cổng được khai báo trong `docker-compose.override.yml`; gateway dùng `http://localhost/api`. Khi cần khách quét QR từ điện thoại, một tunnel HTTPS tới cổng 80 đưa cùng frontend và API ra ngoài; URL công khai phải được đặt đúng trong cấu hình liên quan. Tunnel là cách trình diễn local, không thay thế triển khai production. Không đưa bí mật VNPAY, `.env` hoặc token lên tài liệu công khai.

Migration chạy khi container service khởi động. Nếu một service chưa healthy, xem `docker compose logs <service>` trước khi seed; script sẽ báo lỗi HTTP nếu gateway hoặc quyền chưa sẵn sàng. Dừng bằng `docker compose stop` để giữ dữ liệu trong volume. Khi thử lại seed, dữ liệu hiện có được giữ nguyên.

## 13. Kiểm thử và minh chứng

Ruff kiểm tra định dạng và quy tắc Python. Pytest của từng service kiểm tra schema, quyền và nghiệp vụ; kịch bản end-to-end đi qua gateway cho saga Order–Inventory, guest QR, Payment–Notification, retry/DLQ và monitoring. CI trong `.github/workflows/ci.yml` cài phụ thuộc, chạy Ruff, dựng Compose và chạy các bộ test. Tại lần cập nhật này, các kiểm tra trực tiếp gồm: chạy seed hai lần thành công; kiểm tra tập tên món khớp tập công thức và ảnh, mọi nguyên liệu trong công thức đều có trong seed và mọi đường dẫn ảnh tồn tại; Ruff cho seed pass. Các kết quả cũ được ghi theo ngày trong `docs/test-results.md`, không được xem là benchmark mới sau các thay đổi ngày 03/12.

### 13.1 Kết quả đo tải đã ghi nhận

Ngày 27/11/2026, Locust chạy một lượt 75 giây ở mỗi mức 50 và 100 người dùng trên Docker Desktop. Mức 50 đạt 1.547 HTTP request, 20,39 request/giây, p95 HTTP 3,6 giây, có một HTTP 502. Mức 100 đạt 2.288 request, 30,13 request/giây, p95 HTTP 6,6 giây, không có lỗi HTTP trong lượt đó; p95 tạo đơn 11,0 giây. Sau khi worker xử lý hết backlog, cả 183/183 và 205/205 đơn trong hai lượt được xác nhận. Tuy nhiên ở mốc dừng tải 100 người dùng, chỉ 74/205 đơn đã vào `CONFIRMED` trong database và 38 lượt client chờ quá 45 giây. Số liệu phản ánh cấu hình máy và phiên bản ngày đo, không chứng minh SLA cho phiên bản hiện tại. CSV/JSON và điều kiện đo nằm trong `docs/test-results.md`.

### 13.2 Kịch bản kiểm chứng thủ công

1. Đăng nhập phục vụ, chọn bàn trống, gọi món đủ nguyên liệu. Quan sát `PENDING → CONFIRMED`; lượng giữ tăng, tồn sổ sách chưa giảm.
2. Chuyển sang `PREPARING`, quan sát một lần tiêu hao định mức. Bấm cập nhật trạng thái lặp không làm trừ hai lần. Chuyển `READY → SERVED`.
3. Tạo hai đợt gọi món cho cùng bàn, phục vụ cả hai rồi mở **Thanh toán toàn bàn**. Thu tiền mặt hoặc tạo QR VNPAY Sandbox; gửi lại cùng `Idempotency-Key` phải trả cùng giao dịch. Kiểm tra một hóa đơn gộp, cả hai Order chuyển `PAID` và bàn trở lại trống.
4. Kiểm kho một nguyên liệu bằng số thực đếm khác số sổ sách; kiểm tra chênh lệch, ghi chú và lịch sử. Dùng số mới làm nền cho lần bán kế tiếp.
5. Quét QR cố định của bàn bằng điện thoại, gửi yêu cầu không cần PIN, sửa món trước duyệt, rồi cho waiter duyệt hoặc từ chối. Kiểm tra khách không còn gửi mới khi phiên `CHECKOUT`.

## 14. Đánh giá, giới hạn và hướng cải tiến

Thiết kế chia trách nhiệm rõ: Menu là nguồn giá, Order giữ snapshot, Inventory xác nhận khả dụng và ghi định mức, Payment là nguồn xác nhận tiền, Reporting là bản chiếu, Notification chỉ truyền cập nhật hiển thị. Saga và outbox giúp quan sát các trạng thái chờ và phục hồi khi message giao lại. Kiểm kho tách định mức khỏi kết quả thực đếm nên phù hợp hơn với hao hụt thực tế.

Các giới hạn cần nêu rõ khi bảo vệ đồ án: Table chưa sở hữu bàn vật lý; QR VNPAY cũ có thể vẫn được cổng xử lý sau khi tạo QR mới, cần đối soát thủ công nếu khách quét nhầm; Reporting chưa replay dữ liệu lịch sử trước lúc bắt đầu nhận event; chưa có hủy từng dòng món sau duyệt; chưa có phê duyệt chênh lệch kiểm kho hoặc tính giá vốn; chưa nghiệm thu một giao dịch VNPAY production; benchmark chưa chạy lại sau các cập nhật mới. Một PostgreSQL, Redis và RabbitMQ trong Compose cũng là các điểm lỗi đơn cho demo local. Quy tắc định mức hiện gắn với sản phẩm, chưa điều chỉnh nguyên liệu theo size/topping.

Thứ tự cải tiến hợp lý là đo thời gian từng chặng của saga để xử lý hàng đợi chậm; bổ sung replay/rebuild Reporting; chuyển quyền sở hữu bàn vật lý về Table bằng migration có kiểm thử; bổ sung đối soát tự động cho QR đã thay thế; bổ sung giá vốn và quy trình duyệt chênh lệch kiểm kho; kiểm thử tải lại và triển khai các thành phần hạ tầng có dự phòng khi dùng thực tế.

## Tài liệu đối chiếu trong repository

- `README.md`: cách chạy, tài khoản demo, kịch bản sử dụng và giới hạn.
- `docs/CAFE_MICROSERVICE_SPEC.md`: chức năng theo hiện trạng, API và phạm vi.
- `docs/events.md` và `docs/sequence/`: hợp đồng event và sơ đồ trình tự.
- `docs/doi-chieu-dac-ta-7-service.md`: đối chiếu đặc tả với phần đã làm.
- `docs/test-results.md`: số liệu tải, điều kiện đo và nguồn CSV/JSON.
- `docker-compose.yml`, `gateway/`, `infra/`, `monitoring/`: cấu hình triển khai.
- `scripts/seed_demo.py`, `scripts/seed_inventory.py`: dữ liệu mẫu và định mức.
- `services/`, `frontend/`, `tests/`, `.github/workflows/ci.yml`: mã nguồn, giao diện và kiểm thử.
