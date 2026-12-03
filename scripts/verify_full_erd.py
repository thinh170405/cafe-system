"""Compare full ERD tables, columns and physical FKs with live PostgreSQL."""

from collections import defaultdict
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
ERD = ROOT / "docs" / "erd-toan-he-thong.drawio"
DATABASES = ["auth_db", "menu_db", "table_db", "order_db", "inventory_db", "payment_db", "reporting_db"]


def query(db, sql):
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "cafe", "-d", db, "-At", "-F", "|", "-c", sql],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    return [tuple(line.split("|")) for line in result.stdout.splitlines() if line]


cells = {cell.get("id"): cell for cell in ET.parse(ERD).getroot().findall(".//mxCell")}
errors = []
total_tables = total_columns = total_fks = 0
for db in DATABASES:
    live_cols = defaultdict(set)
    for table, column in query(db, "SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='public' AND table_name <> 'alembic_version' ORDER BY table_name,ordinal_position"):
        live_cols[table].add(column)
    drawn = {}
    prefix = f"{db}_ent_"
    for name, cell in cells.items():
        if not name.startswith(prefix) or cell.get("parent") != f"group_{db}":
            continue
        table = name[len(prefix):]
        body = cells.get(f"{name}_body")
        if body is None:
            errors.append(f"{db}.{table}: missing body")
            continue
        drawn[table] = set(re.findall(r"(?:^|\n)\s*(?:PK |FK )*([a-z][a-z0-9_]*)\s*:", body.get("value", "")))
    if set(drawn) != set(live_cols):
        errors.append(f"{db} table mismatch: missing {sorted(set(live_cols)-set(drawn))}, extra {sorted(set(drawn)-set(live_cols))}")
    for table in set(drawn) & set(live_cols):
        if drawn[table] != live_cols[table]:
            errors.append(f"{db}.{table} column mismatch: missing {sorted(live_cols[table]-drawn[table])}, extra {sorted(drawn[table]-live_cols[table])}")
    live_fk = set(query(db, "SELECT tc.table_name, ccu.table_name FROM information_schema.table_constraints tc JOIN information_schema.constraint_column_usage ccu ON ccu.constraint_name=tc.constraint_name AND ccu.constraint_schema=tc.constraint_schema WHERE tc.constraint_type='FOREIGN KEY' AND tc.table_schema='public'"))
    drawn_fk = set()
    for cell in cells.values():
        if cell.get("edge") == "1" and cell.get("parent") == f"group_{db}":
            source = cell.get("source", "").removeprefix(prefix)
            target = cell.get("target", "").removeprefix(prefix)
            drawn_fk.add((source, target))
            style = cell.get("style", "")
            if "startArrow=ERmany" not in style or "endArrow=ERone" not in style:
                errors.append(f"{db}: {cell.get('id')} has wrong cardinality markers")
    if drawn_fk != live_fk:
        errors.append(f"{db} FK mismatch: missing {sorted(live_fk-drawn_fk)}, extra {sorted(drawn_fk-live_fk)}")
    total_tables += len(live_cols)
    total_columns += sum(map(len, live_cols.values()))
    total_fks += len(live_fk)

# Check the actual global geometry. The generic draw.io validator treats
# waypoints relative to a database container as page coordinates, so it cannot
# reliably assess this nested diagram's routed edges.
boxes = {}
for db in DATABASES:
    group_geom = cells[f"group_{db}"].find("mxGeometry")
    gx, gy = float(group_geom.get("x")), float(group_geom.get("y"))
    for name, cell in cells.items():
        if cell.get("parent") != f"group_{db}" or cell.get("vertex") != "1":
            continue
        geom = cell.find("mxGeometry")
        x, y = gx + float(geom.get("x")), gy + float(geom.get("y"))
        boxes[name] = (x, y, x + float(geom.get("width")), y + float(geom.get("height")))


def port(box, style, prefix):
    x0, y0, x1, y1 = box
    x = float(re.search(rf"{prefix}X=([0-9.]+)", style).group(1))
    y = float(re.search(rf"{prefix}Y=([0-9.]+)", style).group(1))
    return (x0 + x * (x1 - x0), y0 + y * (y1 - y0))


paths = {}
for name, cell in cells.items():
    if cell.get("edge") != "1":
        continue
    db = name.split("_fk_", 1)[0]
    group_geom = cells[f"group_{db}"].find("mxGeometry")
    gx, gy = float(group_geom.get("x")), float(group_geom.get("y"))
    style = cell.get("style", "")
    first = port(boxes[cell.get("source")], style, "exit")
    last = port(boxes[cell.get("target")], style, "entry")
    points = [(gx + float(p.get("x")), gy + float(p.get("y"))) for p in cell.findall("./mxGeometry/Array/mxPoint")]
    paths[name] = (cell.get("source"), cell.get("target"), [first, *points, last])


def inside_rect_segment(a, b, rect):
    # Liang–Barsky clipping against a rectangle inset by 2 px. Touching the
    # intended entity border is allowed; entering another entity is not.
    x0, y0, x1, y1 = rect
    x0 += 2; y0 += 2; x1 -= 2; y1 -= 2
    dx, dy = b[0] - a[0], b[1] - a[1]
    lo, hi = 0.0, 1.0
    for p, q in [(-dx, a[0]-x0), (dx, x1-a[0]), (-dy, a[1]-y0), (dy, y1-a[1])]:
        if p == 0:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0: lo = max(lo, t)
            else: hi = min(hi, t)
    return lo < hi


for edge_name, (source, target, points) in paths.items():
    for a, b in zip(points, points[1:]):
        for entity, rect in boxes.items():
            if entity not in {source, target} and inside_rect_segment(a, b, rect):
                errors.append(f"{edge_name} passes through {entity}")


def cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    o1, o2, o3, o4 = orient(a,b,c), orient(a,b,d), orient(c,d,a), orient(c,d,b)
    if o1 == o2 == o3 == o4 == 0:
        if a[0] == b[0] == c[0] == d[0]:
            return min(max(a[1],b[1]),max(c[1],d[1])) > max(min(a[1],b[1]),min(c[1],d[1]))
        if a[1] == b[1] == c[1] == d[1]:
            return min(max(a[0],b[0]),max(c[0],d[0])) > max(min(a[0],b[0]),min(c[0],d[0]))
        return False
    return o1*o2 < 0 and o3*o4 < 0


edge_names = list(paths)
for i, left in enumerate(edge_names):
    for right in edge_names[i+1:]:
        lp, rp = paths[left][2], paths[right][2]
        if any(cross(a,b,c,d) for a,b in zip(lp,lp[1:]) for c,d in zip(rp,rp[1:])):
            errors.append(f"{left} crosses {right}")

print(f"Checked {total_tables} tables, {total_columns} columns, {total_fks} physical FKs across 7 databases")
if errors:
    raise SystemExit("\n".join(errors))
print("ERD matches live PostgreSQL schema; no connector crosses another connector or entity")
