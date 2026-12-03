"""Build an editable Vietnamese project defense deck from repository facts."""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Slide-bao-cao-do-an-Nep-Cafe-ERD-hoan-chinh.pptx"
DOC = ROOT / "docs"
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

INK = RGBColor(24, 55, 59)
TEAL = RGBColor(32, 92, 93)
PALE = RGBColor(235, 244, 240)
GOLD = RGBColor(212, 156, 75)
WHITE = RGBColor(255, 255, 255)
MUTED = RGBColor(84, 105, 107)


def box(slide, x, y, w, h, text="", fill=PALE, size=18, bold=False):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(.18)
    tf.margin_right = Inches(.18)
    tf.margin_top = Inches(.12)
    p = tf.paragraphs[0]
    p.text = text
    p.font.name = "Aptos"
    p.font.size = Pt(size)
    p.font.bold = bold
    p.font.color.rgb = WHITE if fill == TEAL else INK
    return shape


def title(slide, text, sub=None):
    tf = slide.shapes.add_textbox(Inches(.65), Inches(.36), Inches(12), Inches(.62)).text_frame
    p = tf.paragraphs[0]
    p.text = text
    p.font.name = "Aptos Display"
    p.font.size = Pt(30)
    p.font.bold = True
    p.font.color.rgb = INK
    if sub:
        p = slide.shapes.add_textbox(Inches(.68), Inches(1.02), Inches(11.9), Inches(.42)).text_frame.paragraphs[0]
        p.text = sub
        p.font.name = "Aptos"
        p.font.size = Pt(14)
        p.font.color.rgb = MUTED


def base(name, sub=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = WHITE
    title(slide, name, sub)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(.65), Inches(7.18), Inches(12), Inches(.035))
    line.fill.solid(); line.fill.fore_color.rgb = GOLD; line.line.fill.background()
    p = slide.shapes.add_textbox(Inches(11.65), Inches(7.22), Inches(1), Inches(.2)).text_frame.paragraphs[0]
    p.text = str(len(prs.slides)); p.alignment = PP_ALIGN.RIGHT; p.font.size = Pt(9); p.font.color.rgb = MUTED
    return slide


def bullets(slide, items, x=.8, y=1.65, w=11.8, size=21, gap=.88):
    for i, item in enumerate(items):
        p = slide.shapes.add_textbox(Inches(x), Inches(y+i*gap), Inches(w), Inches(gap-.1)).text_frame.paragraphs[0]
        p.text = "•  " + item
        p.font.name = "Aptos"; p.font.size = Pt(size); p.font.color.rgb = INK


def picture(slide, filename, x=.75, y=1.45, w=11.85, h=5.5):
    from PIL import Image
    path = DOC / filename
    with Image.open(path) as im:
        ratio = im.width / im.height
    if w/h > ratio:
        dw = h*ratio; x += (w-dw)/2; w = dw
    else:
        dh = w/ratio; y += (h-dh)/2; h = dh
    slide.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


s = prs.slides.add_slide(prs.slide_layouts[6]); s.background.fill.solid(); s.background.fill.fore_color.rgb = INK
box(s, .8, .86, 2.1, .52, "ĐỒ ÁN CUỐI KỲ", GOLD, 16, True)
p = s.shapes.add_textbox(Inches(.8), Inches(2.05), Inches(11.7), Inches(1.6)).text_frame.paragraphs[0]
p.text = "NẾP CAFÉ\nHệ thống quản lý quán cà phê theo microservice"
p.font.name = "Aptos Display"; p.font.size = Pt(38); p.font.bold = True; p.font.color.rgb = WHITE
p = s.shapes.add_textbox(Inches(.83), Inches(5.7), Inches(11), Inches(.6)).text_frame.paragraphs[0]
p.text = "Kiến trúc hướng dịch vụ · Học kỳ 1, 2026–2027 · Đại học Tôn Đức Thắng"
p.font.size = Pt(18); p.font.color.rgb = WHITE

s = base("Giới thiệu đề tài", "Bài toán quản lý vận hành quán cà phê theo kiến trúc hướng dịch vụ")
bullets(s, ["Nếp Café là ứng dụng web cho nhân viên quán và khách tại bàn.", "Một phiên bán hàng đi từ thực đơn → gọi món → pha chế → phục vụ → thanh toán → báo cáo.", "QR cố định giúp khách gọi món bằng điện thoại; POS xử lý đơn, kho và hóa đơn.", "Dự án chạy local bằng Docker Compose, FastAPI và React/Vite."], size=20, gap=1.12)

s = base("Mục tiêu nghiệp vụ")
bullets(s, ["Giá và tên món được chụp tại thời điểm đặt; đổi menu không sửa hóa đơn cũ.", "Đơn chỉ được xác nhận khi kho giữ được định mức nguyên liệu.", "Một lần thu cho tất cả đợt gọi món đã phục vụ của bàn: tiền mặt hoặc VNPAY Sandbox.", "Kiểm kho ghi số thực tế và chênh lệch; báo cáo phản ánh giao dịch đã hoàn tất."], size=20, gap=1.12)

s = base("Phạm vi và vai trò")
bullets(s, ["Admin quản lý tài khoản, menu, bàn, kho và xem báo cáo.", "Waiter duyệt yêu cầu QR và phục vụ; Barista nhận và hoàn tất pha chế.", "Cashier chốt hóa đơn toàn bàn; khách quét QR xem menu và gửi yêu cầu.", "Không triển khai ca làm, hoàn tiền, xuất Excel hoặc VNPAY production."], size=20, gap=1.12)

s = base("Tác nhân và use case", "Admin đã gộp quyền Manager")
picture(s, "usecase-diagram.png")

s = base("Kiến trúc triển khai", "8 FastAPI service · 7 database logic · Gateway · RabbitMQ · Redis")
picture(s, "kien-truc-microservice.png")

s = base("ERD tổng quan: ranh giới dữ liệu", "Bảy database thực tế, tham chiếu xuyên service bằng UUID logic")
picture(s, "erd-tong-quan.png")

s = base("ERD toàn hệ thống: 33 bảng", "Một canvas draw.io đầy đủ; 14 FK vật lý nội bộ và chú giải tham chiếu logic xuyên service")
picture(s, "erd-toan-he-thong.png")

s = base("ERD Payment: giao dịch toàn bàn", "Bảng và khóa ngoại lấy từ payment_db đang chạy")
picture(s, "erd-payment_db.png")

s = base("Các service nghiệp vụ")
for i,(name,desc) in enumerate([
    ("Auth", "Tài khoản, JWT, quyền"), ("Menu", "Danh mục, giá, ảnh, tùy chọn"),
    ("Table", "Phiên khách, QR, guest token"), ("Order", "Bàn vật lý, đơn, trạng thái"),
    ("Inventory", "Nguyên liệu, công thức, kiểm kho"), ("Payment", "Giao dịch và hóa đơn toàn bàn"),
    ("Reporting", "Doanh thu và bản chiếu sự kiện"), ("Notification", "Tin gần nhất và WebSocket")]):
    col=i%2; row=i//2
    box(s, .75+col*6.15, 1.55+row*1.32, 5.85, 1.08, name+"\n"+desc, PALE, 17, False)

s = base("Gọi món và pha chế", "Order điều phối; Menu và Inventory giữ đúng ranh giới")
bullets(s, ["POS/QR → Order chụp tên, giá và tùy chọn từ Menu.", "Order phát event; Inventory giữ nguyên liệu theo công thức, phản hồi thành công/thất bại.", "Barista chuyển PREPARING → READY; Waiter xác nhận SERVED.", "Outbox + processed_events chống mất và xử lý lặp event."], size=20, gap=1.17)

s = base("Kiểm kho phản ánh thực tế")
box(s, .85, 1.55, 3.7, 1.65, "Định mức\nƯớc lượng tiêu hao/món", PALE, 22)
box(s, 4.82, 1.55, 3.7, 1.65, "Tồn sổ sách\nGhi biến động và lượng giữ", PALE, 22)
box(s, 8.8, 1.55, 3.7, 1.65, "Thực đếm\nLấy làm mốc tồn mới", TEAL, 22)
bullets(s, ["Chênh lệch = số thực đếm − tồn sổ sách trước kiểm.", "Nhập kho, xuất theo định mức và điều chỉnh kiểm kho đều có lịch sử."], y=4.05, size=22, gap=1)

s = base("Payment: một hóa đơn cho cả bàn")
bullets(s, ["Cashier xem bill tổng hợp các Order đã SERVED.", "Order khóa bàn khi chốt; Payment lấy tổng tiền từ server.", "Một table_payment và một table_invoice; liên kết từng Order trong table_payment_orders.", "Hoàn tất phát payment.completed cho mỗi Order; Reporting không cộng trùng."], size=21, gap=1.12)

s = base("Hai phương thức thanh toán")
box(s, .75, 1.6, 5.9, 4.85, "TIỀN MẶT\n\nTạo giao dịch toàn bàn\n→ completed ngay\n→ hóa đơn gộp\n→ Order chuyển PAID", PALE, 23)
box(s, 6.88, 1.6, 5.7, 4.85, "VNPAY SANDBOX\n\nTạo URL ký HMAC-SHA512\n→ hiển thị QR trong POS\n→ chờ IPN/QueryDr\n→ hoàn tất khi xác minh", PALE, 23)

s = base("VNPAY: luồng xác nhận an toàn")
bullets(s, ["Mỗi lần tạo mới dùng payment ID, Idempotency-Key và QR mới.", "IPN kiểm tra chữ ký, terminal code, mã tham chiếu, số tiền, mã phản hồi và trạng thái.", "Return URL chỉ thông báo cho khách; không ghi nhận doanh thu.", "IPN chậm: thu ngân tra soát qua QueryDr rồi mới kết luận."], size=20, gap=1.17)

s = base("Trạng thái Payment và điểm cần lưu ý")
for i,(a,b) in enumerate([("pending","Đang chờ; chưa có hóa đơn"),("completed","Đã xác minh, tạo hóa đơn"),("failed","Thất bại; có thể thử lại"),("superseded","Lượt cũ bị thay trong hệ thống")]):
    box(s, .85, 1.55+i*1.24, 3.0, .88, a, TEAL, 21, True)
    box(s, 4.05, 1.55+i*1.24, 8.35, .88, b, PALE, 19)
box(s, .85, 6.57, 11.55, .4, "QR cũ vẫn có thể được VNPAY xử lý: cần đối soát trước khi thu lại.", GOLD, 15, True)

s = base("Chống thu trùng và chịu lỗi")
bullets(s, ["Idempotency-Key: retry cùng yêu cầu trả lại cùng giao dịch; dùng sai key trả 409.", "Khóa theo key/bàn và chỉ mục unique cho pending cùng bàn.", "IPN lặp hoặc chạy cùng QueryDr không được tạo thêm hóa đơn/event.", "Outbox ghi giao dịch và sự kiện cùng transaction; consumer đánh dấu event đã xử lý."], size=20, gap=1.17)

s = base("Dữ liệu demo và kiểm thử")
bullets(s, ["26 món, 5 danh mục, 29 nguyên liệu, công thức cho mọi món, 10 bàn.", "Kiểm thử service và end-to-end: gọi món, saga kho, QR khách, thanh toán, thông báo.", "Kịch bản bảo vệ: hai đợt gọi món → phục vụ → một hóa đơn toàn bàn.", "Thử lại cùng key, IPN sai chữ ký, VNPAY đang chờ và kiểm kho chênh lệch."], size=20, gap=1.15)

s = base("Giới hạn và hướng phát triển")
bullets(s, ["VNPAY mới ở Sandbox; QR cũ cần quy trình đối soát tự động.", "Reporting chưa replay dữ liệu lịch sử; Table chưa sở hữu bàn vật lý.", "Chưa có hoàn tiền, thanh toán từng phần, ca làm hoặc xuất Excel.", "Cần đo tải lại, backup, giám sát và hạ tầng dự phòng trước vận hành thật."], size=20, gap=1.12)

s = base("Kết luận")
box(s, 1.05, 1.8, 11.25, 3.9, "Nếp Café tách rõ nguồn dữ liệu và trách nhiệm của 8 service.\n\nLuồng gọi món dùng saga và outbox; thanh toán gộp toàn bàn dùng idempotency, xác minh IPN và hóa đơn snapshot.\n\nKiểm kho đối chiếu định mức với số thực đếm.", PALE, 25)

for caption, filename in [
    ("Use case chi tiết: khách gọi món", "usecase-01-goi-mon.png"),
    ("Use case chi tiết: xử lý đơn", "usecase-02-xu-ly-don.png"),
    ("Use case chi tiết: quản lý kho", "usecase-03-quan-ly-kho.png"),
    ("Use case chi tiết: thanh toán", "usecase-04-thanh-toan.png"),
    ("ERD Auth Service", "erd-auth_db.png"),
    ("ERD Menu Service", "erd-menu_db.png"),
    ("ERD Table Service", "erd-table_db.png"),
    ("ERD Order Service", "erd-order_db.png"),
    ("ERD Inventory Service", "erd-inventory_db.png"),
    ("ERD Reporting Service", "erd-reporting_db.png"),
]:
    s = base(caption, "Phụ lục: sơ đồ đã đối chiếu với mã nguồn và database")
    picture(s, filename)

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
print(f"{OUT} ({len(prs.slides)} slides)")
