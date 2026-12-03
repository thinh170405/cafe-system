"""Compose all source-backed database ERDs into one editable draw.io page."""

from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"
OUT = DOC / "erd-toan-he-thong.drawio"
WIDTH, HEIGHT = 2400, 2350

DATABASES = [
    ("auth_db", 20, 135, 660, 382, "Auth Service"),
    ("menu_db", 700, 135, 978, 382, "Menu Service"),
    ("table_db", 1700, 135, 660, 402, "Table Service"),
    ("order_db", 20, 565, 978, 652, "Order Service"),
    ("inventory_db", 1050, 565, 1296, 762, "Inventory Service"),
    ("payment_db", 20, 1385, 1296, 732, "Payment Service"),
    ("reporting_db", 1360, 1385, 660, 402, "Reporting Service"),
]

mxfile = ET.Element("mxfile", host="app.diagrams.net", type="device")
page = ET.SubElement(mxfile, "diagram", id="erd-all", name="ERD toàn hệ thống · 33 bảng")
model = ET.SubElement(
    page,
    "mxGraphModel",
    dx=str(WIDTH),
    dy=str(HEIGHT),
    grid="1",
    gridSize="10",
    page="1",
    pageScale="1",
    pageWidth=str(WIDTH),
    pageHeight=str(HEIGHT),
    background="#FFFFFF",
)
root = ET.SubElement(model, "root")
ET.SubElement(root, "mxCell", id="0")
ET.SubElement(root, "mxCell", id="1", parent="0")


def vertex(identifier, value, x, y, w, h, style):
    cell = ET.SubElement(root, "mxCell", id=identifier, value=value, style=style, vertex="1", parent="1")
    ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(w), height=str(h), attrib={"as": "geometry"})
    return cell


vertex(
    "title",
    "ERD TOÀN HỆ THỐNG · NẾP CAFÉ",
    30, 17, 2310, 45,
    "text;html=1;align=left;fontSize=29;fontStyle=1;fontColor=#173A43;strokeColor=none;fillColor=none;",
)
vertex(
    "subtitle",
    "33 bảng trong 7 database PostgreSQL · PK/FK hiện trên từng cột · chân quạ thể hiện FK nội bộ từng database",
    32, 67, 2300, 35,
    "text;html=1;align=left;fontSize=17;fontColor=#52636A;strokeColor=none;fillColor=none;",
)

entity_count = fk_count = 0
for db, gx, gy, gw, gh, service in DATABASES:
    vertex(
        f"group_{db}", f"{db}  |  {service}", gx, gy, gw, gh,
        "rounded=1;html=1;container=1;pointerEvents=0;fillColor=#F7FAF8;strokeColor=#B9CFCA;strokeWidth=2;"
        "verticalAlign=top;align=left;spacingLeft=22;spacingTop=14;"
        "fontSize=20;fontStyle=1;fontColor=#174C58;",
    )
    source = ET.parse(DOC / f"erd-{db}.drawio").getroot()
    cells = source.findall(".//mxCell")
    for original in cells:
        old_id = original.get("id", "")
        if not old_id.startswith(("ent_", "fk_")):
            continue
        cell = deepcopy(original)
        cell.set("id", f"{db}_{old_id}")
        for attr in ("parent", "source", "target"):
            value = cell.get(attr)
            if value == "1" and attr == "parent":
                cell.set(attr, f"group_{db}")
            elif value and value != "1":
                cell.set(attr, f"{db}_{value}")
        if original.get("parent") == "1" and original.get("vertex") == "1":
            entity_count += 1
        elif original.get("edge") == "1":
            fk_count += 1
        root.append(cell)

# All FK names already appear beside their columns. Keep connectors unlabeled so
# the narrow gaps between entity cards stay clear. Pin endpoints and give the
# long relationships their own corridors instead of allowing automatic overlap.
ROUTES = {
    "order_db_fk_0": ("exitX=1;exitY=0.5;entryX=0.1;entryY=1;", [(350, 1075), (350, 976), (395, 976)]),
    "inventory_db_fk_1": ("exitX=0.5;exitY=0;entryX=0.7;entryY=0;", [(1857, 648), (1278, 648)]),
    "inventory_db_fk_2": ("exitX=0.5;exitY=0;entryX=0.25;entryY=0;", [(2175, 632), (1150, 632)]),
    "inventory_db_fk_3": ("exitX=0;exitY=0.25;entryX=0.8;entryY=1;", [(1380, 947), (1380, 857), (1307, 857)]),
    "payment_db_fk_1": ("exitX=0.5;exitY=0;entryX=0.55;entryY=0;", [(827, 1465), (205, 1465)]),
}
for cell in root.findall("mxCell"):
    if cell.get("edge") != "1":
        continue
    edge_id = cell.get("id")
    cell.set("value", "")
    extra, points = ROUTES.get(edge_id, ("exitX=0;exitY=0.5;entryX=1;entryY=0.5;", []))
    cell.set(
        "style",
        "edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=20;html=1;"
        "strokeColor=#3F7780;strokeWidth=2;startArrow=ERmany;endArrow=ERone;"
        "startFill=0;endFill=0;" + extra,
    )
    geom = cell.find("mxGeometry")
    for old in list(geom):
        geom.remove(old)
    if points:
        array = ET.SubElement(geom, "Array", attrib={"as": "points"})
        db = edge_id.split("_fk_", 1)[0]
        gx, gy = next((x, y) for name, x, y, *_ in DATABASES if name == db)
        for x, y in points:
            ET.SubElement(array, "mxPoint", x=str(x - gx), y=str(y - gy))

vertex(
    "legend_head", "QUY ƯỚC VÀ THAM CHIẾU LIÊN SERVICE", 30, 2152, 2310, 36,
    "text;html=1;align=left;fontSize=21;fontStyle=1;fontColor=#173A43;strokeColor=none;fillColor=none;",
)
legend_lines = [
    "PK = khóa chính; FK = khóa ngoại PostgreSQL trong cùng database. Chân quạ: bảng con nhiều → bảng cha một.",
    "UUID xuyên database chỉ là liên kết logic, không phải FK vật lý:",
    "table_db.table_sessions.table_id → order_db.tables.id; inventory_db.recipes.product_id → menu_db.products.id;",
    "inventory_db.stock_reservations.order_id → order_db.orders.id; payment_db.table_payments.table_id → order_db.tables.id;",
    "payment_db.table_payment_orders.order_id → order_db.orders.id; reporting_db.sales.order_id → order_db.orders.id;",
    "Các cột người tạo/người thu tiền dùng UUID tham chiếu logic tới auth_db.users.id.",
]
for index, line in enumerate(legend_lines):
    vertex(
        f"legend_{index}", line, 32, 2193 + index * 25, 2300, 23,
        "text;html=1;align=left;fontSize=15;fontColor=#52636A;strokeColor=none;fillColor=none;",
    )

ET.indent(mxfile, space="  ")
ET.ElementTree(mxfile).write(OUT, encoding="utf-8", xml_declaration=True)
print(f"{OUT}: {entity_count} tables, {fk_count} physical FKs, 7 database areas")
