"""Diagrams and charts stored as data and drawn as SVG.

A diagram is {"w", "h", "nodes": [...], "edges": [...]}. The editor in
static/js/builder-diagram.js reads and writes the same shape, and keeps the
same routing rules as `route()` below.
"""

import math

from markupsafe import Markup, escape

from app.cms import sanitize

SHAPES = ("box", "pill", "circle", "plain")
FILLS = ("line", "soft", "solid")


def _n(value, default, low=-4000, high=4000):
    return sanitize.number(value, default, low, high)


def clean(data):
    """Normalise untrusted diagram data into something safe to draw."""
    data = data if isinstance(data, dict) else {}
    nodes, seen = [], set()
    for raw in (data.get("nodes") or [])[:120]:
        if not isinstance(raw, dict):
            continue
        node_id = str(raw.get("id") or "n%d" % len(nodes))[:40]
        if node_id in seen:
            continue
        seen.add(node_id)
        nodes.append({
            "id": node_id, "x": _n(raw.get("x"), 40), "y": _n(raw.get("y"), 40),
            "w": _n(raw.get("w"), 180, 24, 1600), "h": _n(raw.get("h"), 80, 20, 1200),
            "title": str(raw.get("title") or "")[:160], "text": str(raw.get("text") or "")[:400],
            "tag": str(raw.get("tag") or "")[:40], "url": sanitize.url(raw.get("url")),
            "shape": raw.get("shape") if raw.get("shape") in SHAPES else "box",
            "fill": raw.get("fill") if raw.get("fill") in FILLS else "line",
        })
    edges = []
    for raw in (data.get("edges") or [])[:240]:
        if isinstance(raw, dict) and raw.get("from") in seen and raw.get("to") in seen and raw["from"] != raw["to"]:
            edges.append({
                "from": raw["from"], "to": raw["to"], "label": str(raw.get("label") or "")[:80],
                "line": raw.get("line") if raw.get("line") in ("solid", "dashed", "flow") else "solid",
                "route": raw.get("route") if raw.get("route") in ("elbow", "straight", "curve") else "elbow",
                "arrow": bool(raw.get("arrow")),
            })
    return {"w": _n(data.get("w"), 880, 200, 3000), "h": _n(data.get("h"), 340, 100, 3000),
            "nodes": nodes, "edges": edges}


def route(a, b, style):
    """Path data between two nodes, plus the label position."""
    ax, ay = a["x"] + a["w"] / 2, a["y"] + a["h"] / 2
    bx, by = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
    gap_y = max(b["y"] - (a["y"] + a["h"]), a["y"] - (b["y"] + b["h"]))
    vertical = gap_y >= 0
    if vertical:
        down = by > ay
        y1, y2 = (a["y"] + a["h"], b["y"]) if down else (a["y"], b["y"] + b["h"])
        x1, x2 = ax, bx
    else:
        right = bx > ax
        x1, x2 = (a["x"] + a["w"], b["x"]) if right else (a["x"], b["x"] + b["w"])
        y1, y2 = ay, by
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    if style == "straight":
        path = "M%g %gL%g %g" % (x1, y1, x2, y2)
    elif style == "curve":
        path = ("M%g %gC%g %g %g %g %g %g" % ((x1, y1, x1, my, x2, my, x2, y2) if vertical
                                              else (x1, y1, mx, y1, mx, y2, x2, y2)))
    elif vertical:
        path = "M%g %gL%g %gL%g %gL%g %g" % (x1, y1, x1, my, x2, my, x2, y2)
    else:
        path = "M%g %gL%g %gL%g %gL%g %g" % (x1, y1, mx, y1, mx, y2, x2, y2)
    return path, mx, my


def svg(data, label="Diagram"):
    data = clean(data)
    by_id = {n["id"]: n for n in data["nodes"]}
    out = ['<div class="diagram-scroll"><svg class="diagram" viewBox="0 0 %g %g" style="--dgm-w:%gpx" role="img" '
           'aria-label="%s">' % (data["w"], data["h"], min(data["w"] * 0.82, 820), escape(label))]
    out.append('<defs><marker id="dgm-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
               'orient="auto-start-reverse"><path d="M1 1L9 5L1 9" fill="none" stroke="context-stroke"/></marker></defs>')
    for edge in data["edges"]:
        path, mx, my = route(by_id[edge["from"]], by_id[edge["to"]], edge["route"])
        out.append('<path class="dgm-edge" d="%s"%s/>' % (path, ' marker-end="url(#dgm-arrow)"' if edge["arrow"] else ""))
        if edge["line"] != "solid":
            out[-1] = out[-1].replace("dgm-edge", "dgm-edge dgm-edge--" + edge["line"])
        if edge["line"] == "flow":
            out.append('<path class="dgm-pulse" d="%s" pathLength="100"/>' % path)
        if edge["label"]:
            out.append('<text class="dgm-label" x="%g" y="%g" text-anchor="middle">%s</text>' % (mx, my - 6, escape(edge["label"])))
    for node in data["nodes"]:
        x, y, w, h = node["x"], node["y"], node["w"], node["h"]
        inner = []
        if node["shape"] == "circle":
            inner.append('<ellipse class="dgm-shape" cx="%g" cy="%g" rx="%g" ry="%g"/>' % (x + w / 2, y + h / 2, w / 2, h / 2))
        elif node["shape"] != "plain":
            inner.append('<rect class="dgm-shape" x="%g" y="%g" width="%g" height="%g" rx="%g"/>' % (
                x, y, w, h, h / 2 if node["shape"] == "pill" else 14))
        parts = [('<strong>%s</strong>' % escape(node["title"])) if node["title"] else "",
                 ('<span>%s</span>' % escape(node["text"])) if node["text"] else "",
                 ('<em>%s</em>' % escape(node["tag"])) if node["tag"] else ""]
        inner.append('<foreignObject x="%g" y="%g" width="%g" height="%g"><div xmlns="http://www.w3.org/1999/xhtml" '
                     'class="dgm-node">%s</div></foreignObject>' % (x, y, w, h, "".join(parts)))
        body = "".join(inner)
        if node["url"]:
            body = '<a href="%s">%s</a>' % (escape(node["url"]), body)
        out.append('<g class="dgm dgm--%s">%s</g>' % (node["fill"], body))
    return Markup("".join(out) + "</svg></div>")


def group_structure(brands):
    """The default diagram: the site above its companies, or an example."""
    from app.cms import store
    if not brands:
        return clean({"w": 880, "h": 300, "nodes": [
            {"id": "a", "x": 40, "y": 110, "w": 200, "h": 80, "fill": "solid", "title": "First"},
            {"id": "b", "x": 340, "y": 110, "w": 200, "h": 80, "fill": "soft", "title": "Second"},
            {"id": "c", "x": 640, "y": 110, "w": 200, "h": 80, "fill": "soft", "title": "Third"}],
            "edges": [{"from": "a", "to": "b", "line": "flow"}, {"from": "b", "to": "c", "line": "flow"}]})
    operating = brands
    gap, width = 24, 196
    total = max(880, len(operating) * (width + gap) + gap)
    nodes = [{"id": "owner", "x": total / 2 - 130, "y": 16, "w": 260, "h": 78, "fill": "solid",
              "title": store.site().site_name}]
    edges = []
    span = len(operating) * (width + gap) - gap
    left = (total - span) / 2
    for i, brand in enumerate(operating):
        node_id = "b%s" % brand.id
        nodes.append({"id": node_id, "x": left + i * (width + gap), "y": 160, "w": width, "h": 122,
                      "title": brand.name, "text": brand.descriptor, "tag": brand.code, "fill": "soft",
                      "url": "/companies/" + brand.slug})
        edges.append({"from": "owner", "to": node_id, "line": "flow"})
    return clean({"w": total, "h": 300, "nodes": nodes, "edges": edges})


# --------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------

def chart(kind, rows, suffix="", maximum=None):
    points = []
    for row in rows or []:
        value = sanitize.number(row.get("value"), None)
        if value is not None:
            points.append((str(row.get("label") or ""), value, str(row.get("note") or "")))
    if not points:
        return Markup('<p class="muted">Add rows to draw this chart.</p>')
    top = sanitize.number(maximum, None) or max(max(p[1] for p in points), 0) or 1
    fmt = lambda v: "%s%s" % (("%g" % v), escape(suffix or ""))

    if kind == "bar":
        rows_html = "".join(
            '<div class="bench-row"><div class="bench-label"><span>%s</span>%s</div><div class="bench-track">'
            '<div class="bench-fill" style="width:%.1f%%"></div></div><div class="bench-value">%s</div></div>' % (
                escape(label), '<span class="bench-note">%s</span>' % escape(note) if note else "",
                max(0, min(100, value / top * 100)), fmt(value)) for label, value, note in points)
        return Markup('<div class="chart chart--bar">%s</div>' % rows_html)

    width, height, pad_x, pad_top, pad_bottom = 720, 340, 44, 26, 40
    inner_w, inner_h = width - pad_x * 2, height - pad_top - pad_bottom
    out = ['<svg class="chart-svg" viewBox="0 0 %d %d" role="img" aria-label="%s">' % (
        width, height, escape("; ".join("%s %s" % (p[0], fmt(p[1])) for p in points)))]

    if kind == "donut":
        total, angle = sum(max(p[1], 0) for p in points) or 1, -math.pi / 2
        for i, (label, value, _) in enumerate(points):
            sweep = max(value, 0) / total * math.tau * 0.9999
            x1, y1 = 170 + 112 * math.cos(angle), 170 + 112 * math.sin(angle)
            x2, y2 = 170 + 112 * math.cos(angle + sweep), 170 + 112 * math.sin(angle + sweep)
            opacity = max(0.14, 0.95 - i * 0.8 / max(len(points) - 1, 1))
            out.append('<path d="M%.1f %.1fA112 112 0 %d 1 %.1f %.1f" fill="none" stroke="currentColor" stroke-width="44" '
                       'stroke-opacity="%.2f"/>' % (x1, y1, sweep > math.pi, x2, y2, opacity))
            y = 170 - len(points) * 15 + i * 30 + 15
            out.append('<rect x="360" y="%.1f" width="12" height="12" fill="currentColor" fill-opacity="%.2f"/>' % (y - 10, opacity))
            out.append('<text x="384" y="%.1f">%s</text><text class="chart-num" x="690" y="%.1f" text-anchor="end">%s</text>' % (
                y, escape(label), y, fmt(value)))
            angle += max(value, 0) / total * math.tau
        return Markup("".join(out) + "</svg>")

    for step in range(5):
        y = pad_top + inner_h * step / 4
        out.append('<line class="chart-grid" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/><text class="chart-axis" x="%d" y="%.1f" '
                   'text-anchor="end">%s</text>' % (pad_x, width - pad_x, y, y, pad_x - 8, y + 4, fmt(round(top * (4 - step) / 4, 2))))
    if kind == "column":
        slot = inner_w / len(points)
        for i, (label, value, _) in enumerate(points):
            bar_h = max(0, min(1, value / top)) * inner_h
            x = pad_x + slot * i + slot * 0.2
            out.append('<rect class="chart-col" x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3"/>' % (
                x, pad_top + inner_h - bar_h, slot * 0.6, bar_h))
            out.append('<text class="chart-num" x="%.1f" y="%.1f" text-anchor="middle">%s</text><text class="chart-axis" x="%.1f" '
                       'y="%d" text-anchor="middle">%s</text>' % (x + slot * 0.3, pad_top + inner_h - bar_h - 7, fmt(value),
                                                                   x + slot * 0.3, height - 14, escape(label)))
    else:
        gap = inner_w / max(len(points) - 1, 1)
        pts = [(pad_x + gap * i, pad_top + inner_h * (1 - max(0, min(1, p[1] / top)))) for i, p in enumerate(points)]
        line = "M" + "L".join("%.1f %.1f" % p for p in pts)
        if kind == "area":
            out.append('<path class="chart-area" d="%sL%.1f %.1fL%.1f %.1fZ"/>' % (
                line, pts[-1][0], pad_top + inner_h, pts[0][0], pad_top + inner_h))
        out.append('<path class="chart-line" d="%s"/>' % line)
        for (x, y), (label, value, _) in zip(pts, points):
            out.append('<circle class="chart-dot" cx="%.1f" cy="%.1f" r="4"><title>%s: %s</title></circle><text class="chart-axis" '
                       'x="%.1f" y="%d" text-anchor="middle">%s</text>' % (x, y, escape(label), fmt(value), x, height - 14, escape(label)))
    return Markup("".join(out) + "</svg>")
