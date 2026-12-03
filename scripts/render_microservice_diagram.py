"""Render the editable microservice draw.io diagram as a PNG preview."""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs" / "kien-truc-microservice.drawio"
TARGET = SOURCE.with_suffix(".png")
SCALE = 2


def color(value: str | None, fallback: str | None = None):
    if not value or value == "none":
        return fallback
    try:
        return ImageColor.getrgb(value)
    except ValueError:
        return fallback


def font(size: int, bold: bool = False):
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    paths = [Path("C:/Windows/Fonts") / name, Path("C:/Windows/Fonts/arial.ttf")]
    for path in paths:
        if path.exists():
            return ImageFont.truetype(str(path), size * SCALE)
    return ImageFont.load_default()


tree = ET.parse(SOURCE)
model = tree.find(".//mxGraphModel")
if model is None:
    raise SystemExit("Missing mxGraphModel")
width = int(model.get("pageWidth", "1050"))
height = int(model.get("pageHeight", "850"))
image = Image.new("RGB", (width * SCALE, height * SCALE), "white")
draw = ImageDraw.Draw(image)
cells = {c.get("id"): c for c in model.findall(".//mxCell")}


def style(cell):
    result = {}
    for part in cell.get("style", "").split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            result[key] = value
        elif part:
            result[part] = "1"
    return result


def box(cell):
    geom = cell.find("mxGeometry")
    if geom is None:
        return None
    x = float(geom.get("x", 0))
    y = float(geom.get("y", 0))
    parent = cells.get(cell.get("parent"))
    while parent is not None and parent.get("id") not in {"0", "1"}:
        pg = parent.find("mxGeometry")
        if pg is not None:
            x += float(pg.get("x", 0))
            y += float(pg.get("y", 0))
        parent = cells.get(parent.get("parent"))
    w = float(geom.get("width", 0))
    h = float(geom.get("height", 0))
    return tuple(round(v * SCALE) for v in (x, y, x + w, y + h))


def center(cell):
    b = box(cell)
    return ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2)


def boundary(cell, toward):
    b = box(cell)
    cx, cy = center(cell)
    dx, dy = toward[0] - cx, toward[1] - cy
    if dx == 0 and dy == 0:
        return (cx, cy)
    rx, ry = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2
    if "ellipse" in style(cell):
        factor = ((dx / rx) ** 2 + (dy / ry) ** 2) ** -0.5
    else:
        factor = 1 / max(abs(dx) / rx, abs(dy) / ry)
    return (round(cx + dx * factor), round(cy + dy * factor))


def text_in_box(value, b, s):
    value = re.sub(r"<br\s*/?>", "\n", value or "", flags=re.I)
    value = re.sub(r"<[^>]+>", "", value)
    lines = value.split("\n")
    size = int(float(s.get("fontSize", 13)))
    f = font(size, s.get("fontStyle") == "1")
    line_h = round(size * SCALE * 1.3)
    align = s.get("align", "center")
    valign = s.get("verticalAlign", "middle")
    total_h = line_h * len(lines)
    y = b[1] + (b[3] - b[1] - total_h) // 2
    if valign == "top":
        y = b[1] + 5 * SCALE
    for line in lines:
        bounds = draw.textbbox((0, 0), line, font=f)
        line_w = bounds[2] - bounds[0]
        x = b[0] + (b[2] - b[0] - line_w) // 2
        if align == "left":
            x = b[0] + 4 * SCALE
        draw.text((x, y), line, font=f, fill=color(s.get("fontColor"), "#20353B"))
        y += line_h


# Draw large boundaries first so associations remain visible inside them.
background_ids = [name for name in cells if name in {"services", "system"} or name.startswith("group_")]
for group_id in background_ids:
    group = cells.get(group_id)
    if group is None:
        continue
    b = box(group)
    s = style(group)
    draw.rectangle(b, fill=color(s.get("fillColor"), "#FAFCFB"),
                   outline=color(s.get("strokeColor"), "#B2C9CD"), width=2 * SCALE)
    label_box = (b[0] + 16 * SCALE, b[1] + 4 * SCALE,
                 b[2] - 16 * SCALE, b[1] + 39 * SCALE)
    text_in_box(group.get("value", ""), label_box, s)

# Links go behind cards. The draw.io file remains the source of truth.
for cell in cells.values():
    if cell.get("edge") != "1":
        continue
    source, target = cells.get(cell.get("source")), cells.get(cell.get("target"))
    if source is None or target is None or box(source) is None or box(target) is None:
        continue
    s = style(cell)
    stroke = color(s.get("strokeColor"), "#849A96")
    geom = cell.find("mxGeometry")
    points = []
    if geom is not None:
        array = geom.find("Array[@as='points']")
        if array is not None:
            parent = cells.get(cell.get("parent"))
            parent_box = box(parent) if parent is not None and parent.get("id") not in {"0", "1"} else None
            offset_x, offset_y = (parent_box[0], parent_box[1]) if parent_box else (0, 0)
            points = [(round(float(p.get("x", 0)) * SCALE),
                       round(float(p.get("y", 0)) * SCALE)) for p in array]
            points = [(x + offset_x, y + offset_y) for x, y in points]
    a = boundary(source, points[0] if points else center(target))
    b = boundary(target, points[-1] if points else center(source))
    path = [a, *points, b]
    if s.get("dashed") == "1":
        import math
        for p0, p1 in zip(path, path[1:]):
            distance = math.dist(p0, p1)
            if distance == 0:
                continue
            step = 14 * SCALE
            for offset in range(0, int(distance), step):
                end = min(offset + 8 * SCALE, distance)
                u, v = offset / distance, end / distance
                draw.line((p0[0] + (p1[0] - p0[0]) * u,
                           p0[1] + (p1[1] - p0[1]) * u,
                           p0[0] + (p1[0] - p0[0]) * v,
                           p0[1] + (p1[1] - p0[1]) * v),
                          fill=stroke, width=2 * SCALE)
    else:
        draw.line(path, fill=stroke, width=2 * SCALE)
    if s.get("startArrow") == "ERmany" and len(path) > 1:
        import math
        dx, dy = path[1][0] - a[0], path[1][1] - a[1]
        distance = math.hypot(dx, dy) or 1
        ux, uy = dx / distance, dy / distance
        px, py = -uy, ux
        stem = (a[0] + ux * 13 * SCALE, a[1] + uy * 13 * SCALE)
        for spread in (-7, 0, 7):
            draw.line((a[0] + px * spread * SCALE, a[1] + py * spread * SCALE, *stem),
                      fill=stroke, width=2 * SCALE)
    if s.get("endArrow") == "ERone" and len(path) > 1:
        import math
        dx, dy = b[0] - path[-2][0], b[1] - path[-2][1]
        distance = math.hypot(dx, dy) or 1
        ux, uy = dx / distance, dy / distance
        px, py = -uy, ux
        mark = (b[0] - ux * 5 * SCALE, b[1] - uy * 5 * SCALE)
        draw.line((mark[0] - px * 7 * SCALE, mark[1] - py * 7 * SCALE,
                   mark[0] + px * 7 * SCALE, mark[1] + py * 7 * SCALE),
                  fill=stroke, width=2 * SCALE)
    elif s.get("endArrow", "classic") != "none":
        import math
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        length = 9 * SCALE
        wing = 4 * SCALE
        p1 = (b[0] - length * math.cos(angle) + wing * math.sin(angle),
              b[1] - length * math.sin(angle) - wing * math.cos(angle))
        p2 = (b[0] - length * math.cos(angle) - wing * math.sin(angle),
              b[1] - length * math.sin(angle) + wing * math.cos(angle))
        if s.get("endArrow") == "open":
            draw.line([p1, b, p2], fill=stroke, width=2 * SCALE)
        else:
            draw.polygon([b, p1, p2], fill=stroke)
    if cell.get("value"):
        import math
        lengths = [math.dist(p0, p1) for p0, p1 in zip(path, path[1:])]
        halfway = sum(lengths) / 2
        mid = path[0]
        for (p0, p1), length in zip(zip(path, path[1:]), lengths):
            if halfway <= length and length:
                ratio = halfway / length
                mid = (p0[0] + (p1[0] - p0[0]) * ratio,
                       p0[1] + (p1[1] - p0[1]) * ratio)
                break
            halfway -= length
        label = cell.get("value", "")
        f = font(12)
        bounds = draw.textbbox((0, 0), label, font=f)
        tw, th = bounds[2] - bounds[0], bounds[3] - bounds[1]
        x, y = mid[0] - tw // 2, mid[1] - th // 2 - 9 * SCALE
        draw.rectangle((x - 4 * SCALE, y - 2 * SCALE,
                        x + tw + 4 * SCALE, y + th + 3 * SCALE), fill="white")
        draw.text((x, y), label, font=f, fill=stroke)

vertices = [c for c in cells.values() if c.get("vertex") == "1" and box(c)
            and c.get("id") not in background_ids]
vertices.sort(key=lambda c: 0 if c.get("id") == "services" else 1)
for cell in vertices:
    b = box(cell)
    s = style(cell)
    fill = color(s.get("fillColor"))
    stroke = color(s.get("strokeColor"))
    if s.get("shape") == "umlActor":
        cx = (b[0] + b[2]) // 2
        top = b[1] + 3 * SCALE
        draw.ellipse((cx - 8 * SCALE, top, cx + 8 * SCALE, top + 16 * SCALE),
                     outline=stroke or "#174C58", width=2 * SCALE)
        draw.line((cx, top + 16 * SCALE, cx, top + 46 * SCALE),
                  fill=stroke or "#174C58", width=2 * SCALE)
        draw.line((cx - 18 * SCALE, top + 29 * SCALE, cx + 18 * SCALE, top + 29 * SCALE),
                  fill=stroke or "#174C58", width=2 * SCALE)
        draw.line((cx, top + 46 * SCALE, cx - 17 * SCALE, top + 61 * SCALE),
                  fill=stroke or "#174C58", width=2 * SCALE)
        draw.line((cx, top + 46 * SCALE, cx + 17 * SCALE, top + 61 * SCALE),
                  fill=stroke or "#174C58", width=2 * SCALE)
        text_in_box(cell.get("value", ""), (b[0], b[3] - 17 * SCALE, b[2], b[3] + 9 * SCALE), s)
        continue
    if fill or stroke:
        shape = s.get("shape", "")
        if "ellipse" in s or shape == "ellipse":
            draw.ellipse(b, fill=fill, outline=stroke, width=2 * SCALE)
        elif shape == "cylinder":
            draw.rounded_rectangle(b, radius=10 * SCALE, fill=fill, outline=stroke, width=2 * SCALE)
            draw.arc((b[0], b[1], b[2], b[1] + 17 * SCALE), 0, 180, fill=stroke, width=2 * SCALE)
        else:
            radius = 13 * SCALE if "rounded" in s or s.get("rounded") == "1" else 0
            draw.rounded_rectangle(b, radius=radius, fill=fill, outline=stroke, width=2 * SCALE)
    text_in_box(cell.get("value", ""), b, s)

image.save(TARGET)
print(TARGET)
