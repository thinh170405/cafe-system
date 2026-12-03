# Bộ sơ đồ Nếp Café

Các sơ đồ đối chiếu với mã nguồn và 7 database PostgreSQL đang chạy sau khi gộp vai trò Manager vào Admin.

## Use case

| Sơ đồ | Xem ảnh | Chỉnh sửa |
|---|---|---|
| Tổng quan | [PNG](usecase-diagram.png) | [draw.io](usecase-diagram.drawio) |
| Gọi món QR và POS | [PNG](usecase-01-goi-mon.png) | [draw.io](usecase-01-goi-mon.drawio) |
| Xử lý đơn và pha chế | [PNG](usecase-02-xu-ly-don.png) | [draw.io](usecase-02-xu-ly-don.drawio) |
| Quản lý kho | [PNG](usecase-03-quan-ly-kho.png) | [draw.io](usecase-03-quan-ly-kho.drawio) |
| Thanh toán toàn bàn | [PNG](usecase-04-thanh-toan.png) | [draw.io](usecase-04-thanh-toan.drawio) |

Sơ đồ tổng liên kết tác nhân chính của từng nghiệp vụ. Admin cũng có thể thao tác bán hàng và thanh toán; sơ đồ chi tiết thể hiện các quyền dùng chung.

Theo quy ước UML, tác nhân đứng ngoài ranh giới hệ thống, ca sử dụng nằm trong hình elip. Đường liền biểu thị tác nhân tham gia; mũi tên nét đứt `«include»` biểu thị bước luôn xảy ra trong ca sử dụng gốc.

## Kiến trúc microservice

[PNG](kien-truc-microservice.png) · [draw.io](kien-truc-microservice.drawio). Có 8 ứng dụng FastAPI: Auth, Menu, Table, Order, Inventory, Payment, Reporting và Notification. Bảy service đầu sở hữu bảy database riêng trong cùng một PostgreSQL instance; Notification dùng Redis. Menu cũng dùng Redis làm cache.

## ERD

[ERD toàn hệ thống trên một trang draw.io](erd-toan-he-thong.drawio) · [PNG xem trước](erd-toan-he-thong.png): đầy đủ 33 bảng, 179 cột của 7 database và 14 FK nội bộ. Quan hệ dùng ký hiệu chân quạ ở phía nhiều và vạch một ở phía bảng cha; các tuyến xa có waypoint riêng để không cắt bảng hoặc chồng nhau. Tham chiếu UUID xuyên database được chú giải riêng vì không có FK vật lý. Có thể chạy `python scripts/verify_full_erd.py` để đối chiếu với PostgreSQL đang chạy.

Các ERD chi tiết từng database có file draw.io và PNG riêng. `alembic_version` được lược khỏi hình vì chỉ phục vụ migration.

| Database | Bảng | PNG |
|---|---:|---|
| Auth | 1 | [erd-auth_db.png](erd-auth_db.png) |
| Menu | 3 | [erd-menu_db.png](erd-menu_db.png) |
| Table | 2 | [erd-table_db.png](erd-table_db.png) |
| Order | 6 | [erd-order_db.png](erd-order_db.png) |
| Inventory | 11 | [erd-inventory_db.png](erd-inventory_db.png) |
| Payment | 8 | [erd-payment_db.png](erd-payment_db.png) |
| Reporting | 2 | [erd-reporting_db.png](erd-reporting_db.png) |

**Ký hiệu:** PK là khóa chính; FK là khóa ngoại thật trong cùng database. Các cột như `table_id`, `order_id`, `product_id`, `payment_id` được dùng để tham chiếu logic giữa service và không có ràng buộc FK xuyên database.

`table_db.table_sessions` vẫn còn `pin_hash` và cột khóa PIN từ phiên bản trước; luồng QR hiện tại không yêu cầu PIN. `payment_db.payments` và `invoices` lưu giao dịch theo Order để tương thích lịch sử; giao diện hiện tại dùng `table_payments` và `table_invoices` để thanh toán toàn bàn. `outbox`, `processed_events` và các bảng theo dõi thay đổi phục vụ phát/nhận sự kiện và chống xử lý lặp.
