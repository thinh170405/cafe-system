# Đối chiếu đặc tả 7 service (03/12/2026)

Đích triển khai: `cafe-system`, giữ FastAPI theo lựa chọn của người dùng. Bảng công nghệ Java/Spring Boot trong đặc tả được xem là đề xuất, không phải yêu cầu chuyển nền tảng.

**Phạm vi đã chốt:** không triển khai quản lý ca làm việc/chấm công (`ID-FR12`, `ID-FR13`), hoàn tiền (`PM-FR19` và các trạng thái hoàn tiền), hoặc xuất báo cáo Excel (`RP-FR18`). Các mục này trong bản đặc tả gốc không còn là tiêu chí hoàn thành của đồ án. Báo cáo tập trung vào dữ liệu thanh toán thành công; xuất CSV cũng không nằm trong kế hoạch triển khai hiện tại.

| Nhóm trong đặc tả | Hiện trạng | Việc tiếp theo |
|---|---|---|
| Identity | `auth-service`: đăng nhập, refresh JWT, tài khoản và vai trò cơ bản | Rà soát quyền nghiệp vụ và audit cần thiết |
| Menu | `menu-service`: món, danh mục, giá, tùy chọn | Rà soát tương thích size/topping và trạng thái tồn kho |
| Table | `table-service` quản lý phiên tự mở khi quét QR, guest token và QR cố định không cần PIN; bàn vật lý vẫn ở Order | Chuyển dữ liệu bàn vật lý sang Table Service bằng migration |
| Order | POS và Saga đã có; QR request gắn Table Session, chờ phục vụ xác nhận hoặc từ chối; khách sửa số lượng/rút món trước xác nhận | Bổ sung hủy từng món sau xác nhận theo chính sách và kiểm thử cạnh tranh checkout |
| Inventory | Giữ/hoàn nguyên liệu và công thức đã có | Rà soát mức độ đáp ứng chi tiết |
| Payment | POS thu một lần cho mọi Order đã phục vụ của bàn, khóa gọi thêm, hai phương thức tiền mặt/VNPAY Sandbox, một hóa đơn gộp; mỗi lần bấm VNPAY tạo QR mới | Đối soát tự động nếu QR cũ được quét sau khi tạo mã thay thế |
| Reporting | `reporting-service` nhận sự kiện, database riêng, doanh thu, món bán chạy, nguồn đơn QR/POS và số đơn hủy | Bổ sung sử dụng bàn và replay lịch sử |

`notification-service` vẫn phục vụ thông báo thời gian thực. Nó là service hỗ trợ ngoài 7 service nghiệp vụ của đặc tả; Compose hiện có 15 container. Table Service hiện sở hữu phiên bàn nhưng chưa sở hữu bản ghi bàn vật lý, vì Order còn phụ thuộc khóa ngoại và trạng thái bàn.

## Reporting hiện có

`GET /api/reports/overview?start=YYYY-MM-DD&end=YYYY-MM-DD` trả số đơn đã trả tiền, doanh thu thực thu, giá trị trung bình, doanh thu theo ngày, phương thức thanh toán, nguồn QR/POS, số đơn bị hủy/từ chối và top món. Ngày được tính theo giờ Việt Nam. Gateway yêu cầu JWT; backend chấp nhận vai trò `admin` hoặc `manager`.

Reporting có `reporting_db` riêng và bảng `processed_events` để không tính trùng sự kiện. `payment.completed` là nguồn ghi nhận doanh thu; `order.status_changed` cấp tên món và trạng thái. Đơn bị hủy/chưa thanh toán không được tính doanh thu. Sự kiện được xử lý bất đồng bộ, vì vậy báo cáo có thể trễ ngắn sau thanh toán.

Read model bắt đầu nhận sự kiện từ lúc queue `reporting.events` được khai báo. Các giao dịch có trước lần triển khai này chưa được nạp lại, nên số liệu hiện tại chỉ phản ánh sự kiện mới. Cần một bước replay có kiểm soát trước khi dùng báo cáo để đối soát dữ liệu cũ.

Database mới được tạo lúc khởi động trên volume PostgreSQL cũ nếu `POSTGRES_USER` có quyền `CREATE DATABASE`; volume mới được tạo qua `init-databases.sql`. Nếu dùng `DATABASE_URL` tùy chỉnh thì database đó phải tồn tại sẵn.

## Thứ tự chuyển đổi tiếp

1. Chuyển bản ghi bàn vật lý từ Order sang Table Service, giữ UUID để không hỏng Order lịch sử. Order giữ bản chiếu khóa ngoại tạm thời rồi loại bỏ sau migration.
2. Bổ sung đối soát tự động cho QR VNPAY cũ đã được thay thế, tránh bỏ sót giao dịch bên cổng thanh toán.
3. Bổ sung hủy từng món theo trạng thái, audit và các quyền cần cho luồng nghiệp vụ chính.
4. Mở rộng Reporting bằng event Table để thống kê sử dụng bàn; replay sự kiện lịch sử có kiểm soát.

Các bước tiếp theo cần migration và kiểm thử dữ liệu hiện có trước khi dùng cho vận hành thực tế. Chưa coi hệ thống hiện tại là đã đáp ứng toàn bộ yêu cầu chức năng còn thuộc phạm vi sau khi lược bỏ.
