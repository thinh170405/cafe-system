# Hướng dẫn chạy Nếp Café với ngrok và VNPAY Sandbox

Tài liệu này dùng cho bản demo local của dự án `cafe-system` trên Windows/PowerShell. Ngrok đưa cổng 80 của máy ra Internet để điện thoại mở menu bàn và để VNPAY gọi callback. QR bàn và QR thanh toán là **hai loại khác nhau**: QR bàn dẫn đến trang `/table/<id>`; QR VNPAY dẫn đến trang thanh toán của một giao dịch.

## 1. Chuẩn bị

- Docker Desktop đang chạy; cổng 80 của máy dùng được.
- Ngrok CLI đã cài và đã cấu hình authtoken. Kiểm tra bằng `ngrok version`.
- Có tài khoản VNPAY **Sandbox** với `vnp_TmnCode` và `vnp_HashSecret` của chính tài khoản thử nghiệm. Giữ secret trong `.env.vnpay`, không đưa vào Git, slide hay ảnh chụp màn hình.
- Dùng PowerShell tại thư mục `cafe-system`.

Nếu chưa có `.env`, tạo từ mẫu rồi thay các mật khẩu/secret mẫu:

```powershell
Copy-Item .env.example .env
notepad .env
```

`docker-compose.yml` nạp `.env` cho các service; chỉ Payment nạp thêm `.env.vnpay`. Cả hai file đã nằm trong `.gitignore`.

## 2. Khởi động ứng dụng và tunnel

Mở PowerShell thứ nhất:

```powershell
docker compose up --build -d --wait
docker compose ps
```

Mở [http://localhost/](http://localhost/) trên máy chạy Docker. Nếu hệ thống chưa có dữ liệu mẫu, chạy `python scripts/seed_demo.py` theo [README](../README.md).

Mở PowerShell thứ hai và **giữ cửa sổ này chạy**:

```powershell
ngrok http 80
```

Chép URL ở dòng `Forwarding`, ví dụ `https://ten-tunnel.ngrok-free.dev`. URL này có thể đổi khi ngrok tạo tunnel mới. Có thể xem tunnel đang chạy tại [http://127.0.0.1:4040](http://127.0.0.1:4040) hoặc bằng:

```powershell
(Invoke-RestMethod 'http://127.0.0.1:4040/api/tunnels').tunnels | Select-Object public_url
```

Tunnel phải trỏ tới **`http://localhost:80`**. Nếu trỏ sang cổng khác, trang web hoặc `/api` có thể không hoạt động.

## 3. Cấu hình QR bàn cho điện thoại

Trong `.env`, đặt URL HTTPS vừa nhận, **không có dấu `/` cuối**:

```dotenv
TABLE_PUBLIC_BASE_URL=https://ten-tunnel.ngrok-free.dev
```

Áp dụng cấu hình và mã Table Service hiện tại:

```powershell
docker compose up --build -d --no-deps --force-recreate --wait table-service
```

Mở POS tại `http://localhost/pos`, tải lại trang, chọn một bàn và quét QR đang hiển thị. Dù POS mở bằng `localhost`, QR mới sẽ chứa URL ngrok. QR đã tải hoặc in trước khi đổi URL vẫn giữ địa chỉ cũ, nên phải tải/in lại.

Để kiểm tra QR thực sự chứa gì, dùng script của dự án với ID bàn lấy từ đường dẫn hoặc API:

```powershell
python scripts/check_table_qr.py http://localhost/api/table-qr/ID_BAN.svg
```

Kết quả đúng bắt đầu bằng `https://ten-tunnel.ngrok-free.dev/table/`. Quét trên điện thoại lần đầu có thể thấy trang cảnh báo ngrok `ERR_NGROK_6024`; chọn **Visit Site** để tiếp tục. Sau đó trang khách sẽ tự mở phiên và hiển thị menu, không cần PIN.

## 4. Cấu hình VNPAY Sandbox

Tạo file riêng cho Payment:

```powershell
Copy-Item .env.vnpay.example .env.vnpay
notepad .env.vnpay
```

Điền các biến sau bằng thông tin merchant thử nghiệm của bạn:

```dotenv
VNPAY_TMN_CODE=<ma-website-sandbox>
VNPAY_HASH_SECRET=<secret-sandbox>
VNPAY_PAY_URL=https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html
VNPAY_QUERY_URL=<endpoint-QueryDr-phu-hop-theo-tai-lieu-VNPAY>
VNPAY_RETURN_URL=https://ten-tunnel.ngrok-free.dev/api/payments/vnpay/return
```

`VNPAY_PAY_URL` ở đây là URL Test đã được VNPAY cấp trong email của dự án. File mẫu trong repo có giá trị mặc định khác; dùng URL mà merchant của bạn được cấp. `VNPAY_QUERY_URL` phải là endpoint QueryDr tương ứng với môi trường Test; kiểm tra tài liệu VNPAY của merchant trước khi dùng nút **Kiểm tra với VNPAY**. Không để nguyên chuỗi `<...>` trong file cấu hình.

Khi VNPAY yêu cầu khai báo callback, dùng cùng URL ngrok:

```text
Website: https://ten-tunnel.ngrok-free.dev
IPN:     https://ten-tunnel.ngrok-free.dev/api/payments/vnpay/ipn
Return:  https://ten-tunnel.ngrok-free.dev/api/payments/vnpay/return
```

Nhập URL website thuần, **không thêm dấu chấm hoặc dấu `/` ở cuối** nếu biểu mẫu từ chối định dạng. IPN là callback server-to-server; Return chỉ là trang khách quay lại và **không tự ghi nhận đã thanh toán**.

Áp dụng cấu hình Payment:

```powershell
docker compose up --build -d --no-deps --force-recreate --wait payment-service
docker compose ps
```

## 5. Kiểm tra trước khi thanh toán

1. Kiểm tra `http://localhost/` mở được và `docker compose ps` cho thấy `gateway`, `frontend`, `table-service`, `order-service`, `payment-service` đều `healthy`.
2. Trên điện thoại, mở `https://ten-tunnel.ngrok-free.dev/` và một QR bàn. Nếu hiện cảnh báo ngrok, chọn **Visit Site**.
3. Đăng nhập Thu ngân/Admin ở POS. Trong **Thanh toán toàn bàn**, nút VNPAY phải bật. Nếu giao diện báo *VNPAY Sandbox chưa được cấu hình*, kiểm tra ba biến `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_RETURN_URL` trong `.env.vnpay` và khởi động lại Payment.
4. Cần có ít nhất một Order của bàn ở trạng thái **Đã phục vụ (`SERVED`)**. Nếu còn Order đang chờ/pha chế, nút tạo thanh toán bị khóa theo quy tắc nghiệp vụ.

## 6. Chạy thử một giao dịch VNPAY

1. Tạo món cho một bàn; chuyển tất cả đợt gọi món của bàn tới **Đã phục vụ**.
2. Thu ngân mở bàn → **Thanh toán toàn bàn** → chọn **VNPAY** → **Tạo mã QR VNPAY**.
3. POS hiển thị QR chứa URL thanh toán VNPAY đã ký, tổng tiền toàn bàn và trạng thái `pending`. Khách quét mã, chọn phương thức/ngân hàng mà Sandbox của merchant hỗ trợ và hoàn tất bước thanh toán thử.
4. VNPAY gửi IPN tới URL ngrok. Payment kiểm tra chữ ký, mã merchant, mã giao dịch, số tiền và trạng thái. Thành công thì tạo **một hóa đơn toàn bàn**, phát `payment.completed` cho từng Order; các Order chuyển `PAID`.
5. Nếu POS vẫn `pending`, bấm **Kiểm tra với VNPAY** sau khi xác nhận khách đã hoàn tất. Không bấm tạo QR mới hoặc chọn thu tiền mặt khi chưa tra soát giao dịch cũ.

Mỗi lần bấm **Tạo mã QR VNPAY mới** tạo giao dịch/QR mới và đánh dấu lượt trước `superseded` **trong hệ thống quán**. Việc này không hủy QR cũ tại VNPAY. Nếu khách đã quét QR cũ, hãy đối soát trên VNPAY trước khi đưa mã khác để tránh thu trùng. Mã checkout được tạo với hạn 15 phút.

## 7. Lỗi thường gặp

| Triệu chứng | Kiểm tra và cách xử lý |
|---|---|
| QR bàn quét ra `localhost` | Kiểm tra `TABLE_PUBLIC_BASE_URL` trong `.env`; chạy lại lệnh **có `--build`** cho `table-service`; tải lại POS và tải/in QR mới. Dùng `scripts/check_table_qr.py` để giải mã QR server đang trả. |
| QR bàn mở cảnh báo `ERR_NGROK_6024` | Đây là trang cảnh báo của ngrok miễn phí. Chọn **Visit Site** một lần trên điện thoại. |
| QR bàn mở trang nhưng không có menu | Kiểm tra tunnel trỏ cổng 80, các service `healthy`, và request `/api/table-sessions/<id>/guest` trong ngrok Inspector `127.0.0.1:4040`. |
| VNPAY bị mờ/chưa cấu hình | Kiểm tra `.env.vnpay` và `VNPAY_RETURN_URL`; recreate `payment-service`. |
| Không tạo được QR VNPAY | Kiểm tra mọi Order đã `SERVED`, bill có tổng hợp lệ, `VNPAY_PAY_URL` đúng môi trường Test, và log `docker compose logs --tail=100 payment-service`. |
| VNPAY báo ngân hàng không hỗ trợ | Ứng dụng không ép `vnp_BankCode`; chọn ngân hàng/phương thức thử được merchant Sandbox hỗ trợ trên trang VNPAY. |
| Khách đã trả nhưng POS còn `pending` | Kiểm tra URL IPN, tunnel đang chạy và request trong ngrok Inspector. Sau đó dùng **Kiểm tra với VNPAY** nếu QueryDr đã cấu hình đúng. Không coi trang Return là bằng chứng đã thu. |
| Ngrok đổi URL | Sửa `TABLE_PUBLIC_BASE_URL`, `VNPAY_RETURN_URL`, IPN/website đã khai báo; recreate hai service và tạo QR bàn mới. |

## 8. Kết thúc buổi demo

`Ctrl+C` tại cửa sổ ngrok để đóng tunnel. Dừng ứng dụng nhưng giữ dữ liệu bằng `docker compose stop`; lần sau chạy `docker compose up -d --wait`. Khi tunnel đổi URL, làm lại bước 3 và 4 trước khi dùng QR đã lưu.
