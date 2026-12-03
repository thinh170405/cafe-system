# Sơ đồ use case Nếp Café

Các sơ đồ mô tả chức năng đã triển khai, theo [đặc tả hiện trạng](CAFE_MICROSERVICE_SPEC.md). Tác nhân đứng ngoài ranh giới hệ thống; ca sử dụng nằm trong hình elip. Đường liền không mũi tên biểu thị sự tham gia của tác nhân. Mũi tên nét đứt `«include»` biểu thị bước bắt buộc trong ca sử dụng gốc.

| Phạm vi | PNG | Bản chỉnh sửa draw.io |
|---|---|---|
| Tổng quan | [Xem ảnh](usecase-diagram.png) | [Mở sơ đồ](usecase-diagram.drawio) |
| Gọi món QR và POS | [Xem ảnh](usecase-01-goi-mon.png) | [Mở sơ đồ](usecase-01-goi-mon.drawio) |
| Xử lý đơn và pha chế | [Xem ảnh](usecase-02-xu-ly-don.png) | [Mở sơ đồ](usecase-02-xu-ly-don.drawio) |
| Quản lý kho | [Xem ảnh](usecase-03-quan-ly-kho.png) | [Mở sơ đồ](usecase-03-quan-ly-kho.drawio) |
| Thanh toán toàn bàn | [Xem ảnh](usecase-04-thanh-toan.png) | [Mở sơ đồ](usecase-04-thanh-toan.drawio) |

Trong sơ đồ kho, Admin có quyền quản lý nguyên liệu, nhập hàng, công thức và kiểm kho. Trong sơ đồ thanh toán, Thu ngân và Admin đều có quyền thu tiền. VNPAY Sandbox là hệ thống ngoài tham gia xác nhận thanh toán.

Các quan hệ `«include»` được dùng cho bước luôn xảy ra: bắt đầu pha chế ghi xuất nguyên liệu theo định mức; kiểm kho ghi nhận chênh lệch; thanh toán thành công tạo hóa đơn gộp. Không vẽ hoàn tiền, quản lý ca làm hay xuất Excel vì chúng không nằm trong phạm vi hiện tại.
