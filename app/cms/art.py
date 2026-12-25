"""Deterministic drawn artwork.

The site has no stock photography on purpose; identity is carried by line
geometry about gravity, structure and signal. Each drawing is a pure function
of its style and seed, so a record always gets the same plate, and an image
field can hold "art:<style>:<seed>" to pick one by hand.
"""

import math
import random
import re
from functools import lru_cache

from markupsafe import Markup

W, H = 480, 320
STYLES = [
    ("well", "Gravity well"), ("contour", "Contours"), ("orbit", "Orbits"), ("lattice", "Lattice"),
    ("strata", "Strata"), ("signal", "Signal"), ("halftone", "Halftone"), ("tower", "Structure"),
    ("network", "Network"), ("page", "Columns"),
]
KEYS = [key for key, _ in STYLES]


def _path(points, width=1.0, opacity=0.6, closed=False, fill="none"):
    data = "M" + "L".join("%.1f %.1f" % p for p in points) + ("Z" if closed else "")
    return '<path d="%s" fill="%s" stroke="currentColor" stroke-width="%.2f" stroke-opacity="%.2f"/>' % (
        data, fill, width, opacity)


def _dot(x, y, r, opacity=0.8):
    return '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="currentColor" fill-opacity="%.2f"/>' % (x, y, r, opacity)


def well(rnd):
    cx, cy, depth = rnd.uniform(200, 330), rnd.uniform(95, 135), rnd.uniform(110, 165)

    def project(u, v):
        d2 = ((u - cx) / 95) ** 2 + ((v - cy) / 62) ** 2
        return u + (cx - u) * 0.30 / (1 + d2), v * 0.86 + depth / (1 + d2 * 1.5)

    out = []
    for row in range(-3, 20):
        v = row * 17
        out.append(_path([project(u, v) for u in range(-30, W + 31, 10)], 0.9, 0.22 + 0.36 * max(0, row) / 19))
    for col in range(-2, 31):
        u = col * 17
        out.append(_path([project(u, v) for v in range(-50, 335, 9)], 0.9, 0.34))
    x, y = project(cx, cy)
    return out + [_dot(x, y - 17, 15, 1)]


def contour(rnd):
    peaks = [(rnd.uniform(60, W - 60), rnd.uniform(40, H - 40), rnd.uniform(0.7, 1.3)) for _ in range(3)]
    out = []
    for px, py, scale in peaks[:1]:
        phases = [rnd.uniform(0, math.tau) for _ in range(4)]
        for ring in range(1, 27):
            radius = ring * 13 * scale
            pts = []
            for step in range(0, 73):
                a = step / 72 * math.tau
                wobble = 1 + 0.16 * math.sin(2 * a + phases[0]) + 0.10 * math.sin(3 * a + phases[1] + ring * 0.09) \
                    + 0.05 * math.sin(5 * a + phases[2] - ring * 0.13)
                pts.append((px + math.cos(a) * radius * wobble * 1.25, py + math.sin(a) * radius * wobble * 0.85))
            out.append(_path(pts, 1.5 if ring % 5 == 0 else 0.8, 0.75 if ring % 5 == 0 else 0.38, True))
        out.append(_dot(px, py, 4, 1))
    return out


def orbit(rnd):
    cx, cy = W * rnd.uniform(0.46, 0.6), H * 0.5
    tilt = rnd.uniform(-28, 28)
    out = ['<g transform="rotate(%.1f %.1f %.1f)">' % (tilt, cx, cy)]
    for i in range(1, 9):
        rx, ry = 26 + i * 27, (26 + i * 27) * 0.42
        dash = ' stroke-dasharray="1.5 6"' if i % 3 == 0 else ""
        out.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="none" stroke="currentColor" '
                   'stroke-width="%.1f" stroke-opacity="%.2f"%s/>' % (cx, cy, rx, ry, 1.2, 0.75 - i * 0.055, dash))
        a = rnd.uniform(0, math.tau)
        out.append(_dot(cx + rx * math.cos(a), cy + ry * math.sin(a), rnd.choice([3, 4, 7]), 0.95))
    return out + [_dot(cx, cy, 17, 1), "</g>"]


def lattice(rnd):
    out, size = [], 34
    skip = rnd.randrange(3, 6)
    for row in range(-1, 12):
        for col in range(-1, 10):
            x, y = col * size * 1.732 + (row % 2) * size * 0.866, row * size * 0.86 * 1.02
            top = [(x, y - size / 2), (x + size * 0.866, y), (x, y + size / 2), (x - size * 0.866, y)]
            lift = (row * 7 + col * 13 + rnd.randrange(3)) % skip == 0
            fill = "currentColor" if lift else "none"
            data = "M" + "L".join("%.1f %.1f" % p for p in top) + "Z"
            out.append('<path d="%s" fill="%s" fill-opacity="%.2f" stroke="currentColor" stroke-width="0.8" '
                       'stroke-opacity="0.4"/>' % (data, fill, rnd.uniform(0.12, 0.9)))
    return out


def strata(rnd):
    out, a, b = [], rnd.uniform(0, 6), rnd.uniform(0, 6)
    for i in range(34):
        base = 26 + i * 8.6
        swell = 34 * math.exp(-((i - 15) / 9) ** 2)
        pts = [(x, base - swell * math.sin(x / 78 + a) * math.sin(x / 151 + b + i * 0.05)) for x in range(-5, W + 10, 9)]
        out.append(_path(pts, 0.7 + 1.5 * math.exp(-((i - 15) / 6) ** 2), 0.32 + 0.5 * math.exp(-((i - 15) / 8) ** 2)))
    return out


def signal(rnd):
    out, x = [], 22
    phase = rnd.uniform(0, 6)
    while x < W - 18:
        t = (x - W / 2) / W
        height = 16 + 210 * math.exp(-(t * 3.1) ** 2) * abs(math.sin(x / 31 + phase) * 0.62 + math.sin(x / 9.0) * 0.38)
        out.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="currentColor" stroke-width="2.4" '
                   'stroke-opacity="%.2f" stroke-linecap="round"/>' % (
                       x, x, H / 2 - height / 2, H / 2 + height / 2, 0.3 + min(0.65, height / 230)))
        x += 7.4
    return out


def halftone(rnd):
    cx, cy, spread = rnd.uniform(130, 350), rnd.uniform(90, 230), rnd.uniform(105, 150)
    out = []
    for row in range(0, 24):
        for col in range(0, 36):
            x, y = 6 + col * 13.6 + (row % 2) * 6.8, 6 + row * 13.6
            d = math.hypot(x - cx, (y - cy) * 1.1)
            r = 5.9 * math.exp(-(d / spread) ** 2) + 2.6 * math.exp(-((d - spread * 1.65) / 24) ** 2) + 0.55
            out.append(_dot(x, y, r, 0.82))
    return out


def tower(rnd):
    out, x = [], 34
    while x < W - 50:
        w, h = rnd.choice([26, 38, 52]), rnd.uniform(70, 255)
        y = H - 24 - h
        solid = rnd.random() < 0.28
        out.append('<rect x="%.1f" y="%.1f" width="%d" height="%.1f" fill="currentColor" fill-opacity="%s" '
                   'stroke="currentColor" stroke-width="1" stroke-opacity="0.75"/>' % (x, y, w, h, "0.9" if solid else "0.03"))
        if not solid:
            floors = int(h // 13)
            for f in range(1, floors):
                out.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="currentColor" stroke-width="0.8" '
                           'stroke-opacity="0.36"/>' % (x, x + w, y + f * 13, y + f * 13))
        x += w + rnd.choice([7, 7, 16])
    return out + ['<line x1="0" x2="480" y1="296" y2="296" stroke="currentColor" stroke-width="1.4"/>']


def network(rnd):
    pts = [(rnd.uniform(24, W - 24), rnd.uniform(24, H - 24)) for _ in range(30)]
    out = []
    for i, a in enumerate(pts):
        near = sorted(range(len(pts)), key=lambda j: math.dist(a, pts[j]))[1:4]
        for j in near:
            out.append(_path([a, pts[j]], 1, 0.42))
    hub = min(pts, key=lambda p: math.dist(p, (W / 2, H / 2)))
    for p in pts[::4]:
        out.append(_path([hub, p], 1.5, 0.75))
    return out + [_dot(p[0], p[1], rnd.choice([2.5, 3.5, 5]), 0.95) for p in pts] + [_dot(hub[0], hub[1], 13, 1)]


def page(rnd):
    out = []
    for col in range(5):
        x, y = 30 + col * 86, 32 + rnd.choice([0, 0, 34])
        if rnd.random() < 0.55:
            h = rnd.uniform(54, 104)
            out.append('<rect x="%d" y="%.1f" width="72" height="%.1f" fill="currentColor" fill-opacity="%.2f"/>' % (
                x, y, h, rnd.uniform(0.55, 0.95)))
            y += h + 14
        while y < H - 26:
            w = rnd.choice([72, 72, 72, 68, 44])
            out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="currentColor" stroke-width="3" '
                       'stroke-opacity="0.38"/>' % (x, x + w, y, y))
            y += 9.5 if w > 50 else 20
    return out


DRAW = {"well": well, "contour": contour, "orbit": orbit, "lattice": lattice, "strata": strata, "signal": signal,
        "halftone": halftone, "tower": tower, "network": network, "page": page}


VERSION = "1"  # bump when a drawing changes: files are cached for a year


@lru_cache(maxsize=256)
def file(style, seed):
    """The drawing as a standalone SVG, referenced by every place it is used."""
    body = "".join(DRAW[style](random.Random("%s-%s" % (style, seed))))
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d"><g id="a">%s</g></svg>' % (W, H, body)


def svg(style, seed=1):
    """Refers to the file rather than repeating it, so pages stay light. The
    reference still inherits the text colour, which an <img> would not."""
    style = style if style in DRAW else KEYS[0]
    seed = re.sub(r"[^\w-]", "", str(seed))[:24] or "1"
    return Markup('<svg class="art art--%s" viewBox="0 0 %d %d" preserveAspectRatio="xMidYMid slice" aria-hidden="true" '
                  'focusable="false"><use href="/art/%s/%s.svg?v=%s#a"/></svg>' % (style, W, H, style, seed, VERSION))


def is_art(value):
    return str(value or "").startswith("art:")


def from_value(value):
    """'art:orbit:4' -> drawing."""
    parts = (str(value).split(":") + ["", ""])[1:3]
    return svg(parts[0], parts[1] or 1)


def auto(seed):
    """The plate a record gets when nobody has chosen one."""
    seed = int(seed or 0)
    return "art:%s:%s" % (KEYS[(seed * 3 + 1) % len(KEYS)], seed)


def for_brand(brand):
    style = KEYS[(brand.id or 0) % len(KEYS)]
    return "art:%s:%s" % (style, brand.id or 1)
