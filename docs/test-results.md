# Kết quả kiểm thử Giai đoạn 4

Ngày 27/11/2026, hai lượt Locust đạt đủ 50 và 100 người dùng đồng thời. Ở mức 100 người dùng, tổng throughput đạt 30,13 request/giây. Tại mốc dừng phát tải, PostgreSQL ghi nhận 74 trong số 205 đơn của lượt này đã chuyển sang `CONFIRMED`. Sau khi worker xử lý hết hàng đợi, cả 205 đơn đều được xác nhận.

## Tải qua gateway

| Người dùng | Request HTTP | Request/giây | p95 HTTP | Lỗi HTTP | p95 tạo đơn | p95 đọc trạng thái |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 1.547 | 20,39 | 3,6 s | 1/1.547 (0,065%) | 7,2 s | 3,1 s |
| 100 | 2.288 | 30,13 | 6,6 s | 0/2.288 (0%) | 11,0 s | 5,3 s |

Số liệu HTTP lấy từ dòng `Aggregated`, `POST` và `GET` trong CSV cuối lượt của Locust. Throughput gồm cả request tạo đơn và request hỏi trạng thái. Ở mức 50 người dùng có 184 request tạo đơn, trong đó một request trả `502` và Locust kết thúc với exit code 1. Ở mức 100 người dùng có 203 phản hồi cho request tạo đơn. Hai lượt lần lượt có 1.363 và 2.085 phản hồi cho request đọc trạng thái. Báo cáo chưa xác định được nguyên nhân của phản hồi `502`.

Dữ liệu Locust của từng lượt được lưu cùng repo. [Thống kê 50 user](test-results/users50_stats.csv) · [Lỗi 50 user](test-results/users50_failures.csv) · [Thống kê 100 user](test-results/users100_stats.csv) · [Lỗi 100 user](test-results/users100_failures.csv).

## Hoàn tất saga

| Người dùng | Đơn ghi vào Order DB | DB xác nhận trước mốc dừng | Client đã thấy xác nhận trước mốc dừng | Lượt chờ quá 45 s | Xác nhận sau khi xử lý hết backlog |
|---:|---:|---:|---:|---:|---:|
| 50 | 183 | 140 | 135 | 0 | 183/183 |
| 100 | 205 | 74 | 67 | 38 | 205/205 |

Cột DB dùng `orders.note` để nhận diện lượt chạy và `updated_at` để đối chiếu lần chuyển sang `CONFIRMED` với mốc dừng. Số liệu client được chụp tại event `test_stopping`. Locust có thể dừng chờ một request mà server đã nhận, và lần poll cuối có thể diễn ra trước khi Inventory xác nhận. Vì vậy số bản ghi DB, số phản hồi HTTP và số xác nhận client thấy được dùng cho ba phép đếm riêng. Sau khi hai lượt xử lý hết backlog, số đơn còn `PENDING` và số đơn `REJECTED` đều bằng 0.

| Người dùng | Mã lượt chạy | Mốc dừng (giờ Việt Nam) |
|---:|---|---|
| 50 | `locust-498b9336bf2d496aadb092179fd9d8b3` | 19:49:41,800 |
| 100 | `locust-4fe033657f3346a1a34b91e44915da15` | 19:51:37,449 |

Mốc dừng và bộ đếm client được lưu trong [JSON 50 user](test-results/users50_saga.json) và [JSON 100 user](test-results/users100_saga.json). Hai file chụp tại thời điểm bắt đầu dừng user. CSV cuối lượt có thêm các request hoàn tất trong quá trình dừng.

## Điều kiện đo

- Docker Desktop dùng Linux Engine 29.8.2, được cấp 12 CPU logic và 3,66 GiB RAM. Stack demo và stack benchmark chạy trên cùng máy. Project `cafe-load` có gateway, PostgreSQL, RabbitMQ, Redis và sáu service riêng, chạy từ image ứng dụng và dùng cổng gateway 18080.
- Locust 2.47.0 chạy trên Windows với Python 3.11.9. Các container FastAPI dùng Python 3.12. Mỗi mức chạy một lượt 75 giây, tăng 10 người dùng/giây. Số liệu gồm cả thời gian tăng tải.
- Mỗi người dùng gửi một đơn Cà phê sữa cho một bàn ngẫu nhiên trong 10 bàn rồi poll đơn sau mỗi giây. Khi quan sát trạng thái cuối hoặc hết thời hạn chờ 45 giây, người dùng nghỉ 1–2 giây trước lượt mới. Các user dùng chung access token thu ngân cấp trước khi tính thời gian.
- Lượt 100 người dùng bắt đầu sau khi lượt 50 người dùng đã hết đơn `PENDING`. Các kết quả mô tả tải tạo đơn và xử lý saga trong môi trường này. Chưa có ngưỡng SLA hoặc phép đo tải thanh toán, WebSocket và đăng nhập đồng thời.

## Retry, DLQ và giám sát

- Test chạy consumer Payment với PostgreSQL thật và một vhost RabbitMQ riêng. Handler được đặt lỗi sau khi ghi snapshot. Hai lần đầu rollback, lần thứ ba thành công. Gửi trùng event vẫn chỉ ghi một snapshot nghiệp vụ.
- Với lỗi kéo dài, test đếm bốn lần gọi handler, đo khoảng nghỉ tối thiểu 1, 2 và 4 giây và đọc đúng event từ `cafe.dead_letter` với `x-death.reason=rejected`. Event lỗi không để lại snapshot hoặc cờ đã xử lý trong DB.
- Grafana tự nạp dashboard `cafe-overview` từ provisioning. Test gọi API Grafana để lấy chính bốn truy vấn trên dashboard, thực thi trên Prometheus và đối chiếu tám trạng thái đơn với `GROUP BY status` trên PostgreSQL.

Lệnh tái lập benchmark, địa chỉ dashboard và lệnh chạy test nằm trong [README](../README.md).

## Hồi quy sau benchmark

`docker compose up --build -d --wait` thành công. Stack demo có 12/12 container healthy. Stack benchmark đã dừng và giữ volume để đối chiếu dữ liệu. Ruff lint và format pass. Pytest có **23 test pass** gồm 17 test trong sáu service và 6 test trong `tests/e2e`. Workflow GitHub Actions đã được cấu hình để kiểm tra import kịch bản Locust, chạy Ruff, khởi động Compose và chạy pytest. Các kết quả trên được đo local. Workflow chưa được chạy trên GitHub trong lần triển khai này.
