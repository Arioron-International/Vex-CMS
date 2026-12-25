"""The site's design controls.

CONTROLS is the single definition: the editor builds its Design panel from
it, and `css()` turns the saved values into custom properties that override
static/css/tokens.css. Only values that differ from the default are printed.
"""

import re
from urllib.parse import quote_plus

from markupsafe import Markup

from app.cms import sanitize, store

FONTS = [
    # Sans
    "Instrument Sans", "Inter Tight", "Geist", "Manrope", "DM Sans", "Plus Jakarta Sans", "Outfit",
    "Sora", "Figtree", "Onest", "Albert Sans", "Hanken Grotesk", "Schibsted Grotesk", "Bricolage Grotesque",
    "Space Grotesk", "Familjen Grotesk", "Host Grotesk", "Funnel Display", "Funnel Sans", "Archivo",
    "Work Sans", "Public Sans", "IBM Plex Sans", "Source Sans 3", "Libre Franklin", "Barlow", "Rubik",
    "Karla", "Lexend", "Red Hat Display", "Syne", "Unbounded", "Epilogue", "Urbanist", "Roboto",
    "Open Sans", "Montserrat", "Poppins", "Raleway", "Nunito Sans", "Oswald", "Bebas Neue", "Anton",
    # Serif
    "Instrument Serif", "Newsreader", "Fraunces", "Source Serif 4", "Playfair Display", "Cormorant Garamond",
    "EB Garamond", "Libre Caslon Text", "Lora", "Merriweather", "Crimson Pro", "Spectral", "DM Serif Display",
    "Gloock", "Bodoni Moda", "IBM Plex Serif", "Literata",
    # Mono
    "JetBrains Mono", "IBM Plex Mono", "Geist Mono", "DM Mono", "Space Mono", "Fira Code", "Roboto Mono",
    "Martian Mono", "Azeret Mono",
    # Bangla
    "Hind Siliguri", "Noto Sans Bengali", "Noto Serif Bengali", "Tiro Bangla", "Anek Bangla", "Baloo Da 2",
]
SINGLE_WEIGHT = {"Instrument Serif", "Bebas Neue", "Anton", "DM Serif Display", "Gloock", "Libre Caslon Text",
                 "Tiro Bangla"}


def C(key, label, kind, default, **extra):
    return dict(extra, key=key, label=label, kind=kind, default=default)


CONTROLS = [
    ("Fonts", "fa-font", [
        C("font_display", "Headings", "font", "Instrument Sans"),
        C("font_body", "Body text", "font", "Instrument Sans"),
        C("font_serif", "Accent and quotes", "font", "Instrument Serif"),
        C("font_label", "Labels", "font", "JetBrains Mono"),
        C("font_mono", "Code", "font", "JetBrains Mono"),
        C("custom_fonts", "Uploaded fonts", "fontfiles", [],
          help="Upload WOFF2, WOFF, TTF or OTF files. Each then appears in every font menu."),
    ]),
    ("Type scale", "fa-text-height", [
        C("size_display", "Hero headline", "range", 6.4, min=2.5, max=12, step=0.1, unit="rem"),
        C("size_page", "Page headline", "range", 5.2, min=2, max=10, step=0.1, unit="rem"),
        C("size_title", "Section title", "range", 4.1, min=1.6, max=8, step=0.1, unit="rem"),
        C("size_heading", "Heading", "range", 2.75, min=1.2, max=5, step=0.05, unit="rem"),
        C("size_body", "Body", "range", 1.0625, min=0.8, max=1.6, step=0.0125, unit="rem"),
        C("size_small", "Small text", "range", 0.9375, min=0.7, max=1.3, step=0.0125, unit="rem"),
        C("size_meta", "Labels", "range", 0.78, min=0.6, max=1.1, step=0.01, unit="rem"),
        C("weight_display", "Headline weight", "range", 600, min=300, max=900, step=10),
        C("weight_heading", "Heading weight", "range", 600, min=300, max=900, step=10),
        C("track_display", "Headline spacing", "range", -0.035, min=-0.08, max=0.1, step=0.005, unit="em"),
        C("leading_display", "Headline line height", "range", 1.02, min=0.8, max=1.6, step=0.01),
        C("leading_body", "Body line height", "range", 1.62, min=1.1, max=2.2, step=0.01),
        C("label_case", "Labels", "select", "uppercase",
          options=[["uppercase", "UPPERCASE"], ["none", "As typed"], ["lowercase", "lowercase"]]),
    ]),
    ("Light colours", "fa-sun", [
        C("light_bg", "Background", "color", "#FAFAFF"),
        C("light_text", "Text", "color", "#1C1C1C"),
        C("light_sunken", "Tinted sections", "color", "#ECEBE4"),
        C("light_raised", "Raised surfaces", "color", "#FFFFFF"),
        C("light_inverse", "Dark sections", "color", "#131314"),
        C("light_inverse_text", "Text on dark sections", "color", "#FAFAFF"),
        C("light_accent", "Accent (buttons, marks)", "color", "#1C1C1C"),
        C("light_accent_text", "Text on accent", "color", "#FAFAFF"),
    ]),
    ("Dark colours", "fa-moon", [
        C("dark_bg", "Background", "color", "#08080A"),
        C("dark_text", "Text", "color", "#F1F1F4"),
        C("dark_sunken", "Tinted sections", "color", "#101013"),
        C("dark_raised", "Raised surfaces", "color", "#1A1A1E"),
        C("dark_inverse", "Contrast sections", "color", "#ECEBE4"),
        C("dark_inverse_text", "Text on contrast sections", "color", "#131314"),
        C("dark_accent", "Accent (buttons, marks)", "color", "#F1F1F4"),
        C("dark_accent_text", "Text on accent", "color", "#08080A"),
    ]),
    ("Contrast", "fa-circle-half-stroke", [
        C("mode", "Colour mode", "select", "auto",
          options=[["auto", "Follow the visitor's device"], ["light", "Start light"], ["dark", "Start dark"]]),
        C("muted", "Secondary text", "range", 60, min=35, max=100, step=1, unit="%"),
        C("faint", "Labels", "range", 38, min=25, max=100, step=1, unit="%"),
        C("line", "Lines", "range", 14, min=0, max=60, step=1, unit="%"),
    ]),
    ("Layout", "fa-ruler-combined", [
        C("shell", "Content width", "range", 1460, min=960, max=2000, step=10, unit="px"),
        C("gutter", "Side margin", "range", 56, min=12, max=140, step=2, unit="px"),
        C("section", "Section spacing", "range", 168, min=40, max=320, step=4, unit="px"),
        C("measure", "Text column width", "range", 68, min=40, max=100, step=1, unit="ch"),
        C("radius", "Corner roundness", "range", 1, min=0, max=2.5, step=0.05, unit="×"),
        C("grid_gap", "Column gap", "range", 32, min=8, max=80, step=2, unit="px"),
    ]),
    ("Buttons", "fa-hand-pointer", [
        C("btn_radius", "Corners", "range", 999, min=0, max=999, step=1, unit="px"),
        C("btn_pad_y", "Height", "range", 14, min=4, max=30, step=1, unit="px"),
        C("btn_pad_x", "Width", "range", 26, min=8, max=60, step=1, unit="px"),
        C("btn_weight", "Weight", "range", 500, min=300, max=800, step=10),
        C("btn_case", "Text", "select", "none", options=[["none", "As typed"], ["uppercase", "UPPERCASE"]]),
    ]),
    ("Atmosphere and motion", "fa-wind", [
        C("mesh", "Gravity mesh", "bool", True, help="The drifting grid behind sections."),
        C("mesh_strength", "Mesh visibility", "range", 5.5, min=1, max=40, step=0.5, unit="%"),
        C("mesh_spacing", "Mesh spacing", "range", 56, min=24, max=140, step=2, unit="px"),
        C("mesh_speed", "Mesh speed", "range", 1, min=0, max=5, step=0.1, unit="×"),
        C("motifs", "Corner drawings", "bool", True, help="The line drawings in section corners."),
        C("grain", "Paper grain", "range", 0, min=0, max=30, step=1, unit="%"),
        C("animate", "Entrance animations", "bool", True),
        C("speed", "Animation speed", "range", 1, min=0.3, max=3, step=0.1, unit="×"),
        C("page_transitions", "Smooth page changes", "bool", True),
        C("progress", "Reading progress line", "bool", True, help="On articles and research papers."),
    ]),
    ("Brand", "fa-stamp", [
        C("favicon", "Browser icon", "image", "/static/img/favicon.ico"),
        C("og_image", "Default share image", "image", "",
          help="Used for link previews when a page has none. Blank uses the one in Site settings."),
    ]),
    ("Custom code", "fa-code", [
        C("css", "Custom CSS", "code", "", help="Applied after everything else, on every page."),
        C("head_html", "Code for <head>", "code", "", help="Verification tags or scripts. Runs for every visitor."),
        C("body_html", "Code before </body>", "code", "", help="Chat widgets and similar. Not run inside the editor."),
    ]),
]
DEFAULTS = {c["key"]: c["default"] for _, _, group in CONTROLS for c in group}
KINDS = {c["key"]: c for _, _, group in CONTROLS for c in group}

PRESETS = [
    {"name": "Ink", "values": {}},
    {"name": "Graphite", "values": {
        "light_bg": "#F4F4F3", "light_sunken": "#E4E4E1", "light_text": "#141414", "light_accent": "#141414",
        "light_inverse": "#0D0D0D", "dark_bg": "#0B0B0B", "dark_sunken": "#141414", "dark_raised": "#1E1E1E"}},
    {"name": "Oxide", "values": {
        "light_bg": "#FBFAF7", "light_sunken": "#EFEAE1", "light_text": "#231A15", "light_accent": "#A63D1E",
        "light_accent_text": "#FFFFFF", "light_inverse": "#1E1511", "dark_bg": "#120D0A", "dark_sunken": "#1B1410",
        "dark_raised": "#261C17", "dark_text": "#F5EEE8", "dark_accent": "#E8825F", "dark_accent_text": "#170C07"}},
    {"name": "Deep field", "values": {
        "light_bg": "#F7F9FB", "light_sunken": "#E6ECF1", "light_text": "#0E1A24", "light_accent": "#0B4F7A",
        "light_accent_text": "#FFFFFF", "light_inverse": "#07131C", "dark_bg": "#060D13", "dark_sunken": "#0B151D",
        "dark_raised": "#13212C", "dark_text": "#E8F0F6", "dark_accent": "#7CC4F2", "dark_accent_text": "#04121C"}},
    {"name": "Verdant", "values": {
        "light_bg": "#F8FAF6", "light_sunken": "#E6EBDF", "light_text": "#17201A", "light_accent": "#24573A",
        "light_accent_text": "#FFFFFF", "light_inverse": "#0F1812", "dark_bg": "#090E0B", "dark_sunken": "#101812",
        "dark_raised": "#19231C", "dark_text": "#EBF2EC", "dark_accent": "#8FD3A6", "dark_accent_text": "#07120B"}},
]


def values():
    out = dict(DEFAULTS)
    out.update({k: v for k, v in store.get_dict("theme").items() if k in DEFAULTS and v is not None})
    return out


def _rgb(color, fallback):
    match = re.fullmatch(r"#?([0-9a-f]{6})", str(color or "").strip(), re.I)
    digits = match.group(1) if match else fallback.lstrip("#")
    return ", ".join(str(int(digits[i:i + 2], 16)) for i in (0, 2, 4))


def _color(theme, key):
    value = str(theme[key] or "").strip()
    return value if re.fullmatch(r"#[0-9a-f]{3}([0-9a-f]{3})?([0-9a-f]{2})?", value, re.I) else DEFAULTS[key]


def _num(theme, key):
    control = KINDS[key]
    return sanitize.number(theme[key], control["default"], control["min"], control["max"])


def clean_font(name):
    return re.sub(r"[^\w \-]", "", str(name or ""))[:60].strip()


def font_stack(name, role="body"):
    fallback = {
        "serif": 'Georgia, "Times New Roman", serif',
        "mono": "ui-monospace, SFMono-Regular, Menlo, monospace",
    }.get(role, '-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif')
    return '"%s", %s' % (clean_font(name) or "Instrument Sans", fallback)


def _surface(theme, side):
    bg, text = _color(theme, side + "_bg"), _color(theme, side + "_text")
    text_rgb = _rgb(text, "#1C1C1C")
    muted, faint, line = (_num(theme, k) / 100 for k in ("muted", "faint", "line"))
    soft, mesh_rgb = line / 2, text_rgb
    if side == "dark":
        # The original palette runs a touch stronger on dark, with a mesh in brand grey.
        muted, faint, line = min(muted + 0.04, 1), min(faint + 0.02, 1), line + 0.02 if line else 0
        soft = line * 0.5625
        if text.upper() == "#F1F1F4":
            mesh_rgb = "218,221,216"
    mesh = _num(theme, "mesh_strength") / 100
    return {
        "--bg": bg, "--bg-sunken": _color(theme, side + "_sunken"), "--bg-raised": _color(theme, side + "_raised"),
        "--bg-inverse": _color(theme, side + "_inverse"), "--bg-veil": bg,
        "--text": text, "--text-muted": "rgba(%s, %.3g)" % (text_rgb, muted),
        "--text-faint": "rgba(%s, %.3g)" % (text_rgb, faint),
        "--text-inverse": _color(theme, side + "_inverse_text"),
        "--accent": _color(theme, side + "_accent"), "--accent-text": _color(theme, side + "_accent_text"),
        "--line": "rgba(%s, %.3g)" % (text_rgb, line), "--line-soft": "rgba(%s, %.3g)" % (text_rgb, soft),
        "--mesh-rgb": mesh_rgb, "--mesh-alpha": "%.3g" % (mesh * (1.273 if side == "dark" else 1)),
        "--inverse-rgb": _rgb(_color(theme, side + "_inverse_text"), "#FAFAFF"),
    }


def _fluid(maximum, floor):
    """A size that reaches `maximum` rem on a wide screen and shrinks to a
    readable floor on a phone."""
    low = round(min(maximum, max(maximum * floor, 1.05)), 3)
    return "clamp(%srem, %svw, %srem)" % (low, round(maximum * 1.12, 2), maximum)


def _rules(props):
    return "".join("%s:%s;" % item for item in props.items())


def css(theme=None):
    theme = theme or values()
    n = lambda key: _num(theme, key)
    radius, speed = n("radius"), n("speed")
    base = {
        "--font-display": font_stack(theme["font_display"]), "--font-body": font_stack(theme["font_body"]),
        "--font-serif": font_stack(theme["font_serif"], "serif"), "--font-mono": font_stack(theme["font_mono"], "mono"),
        "--font-label": font_stack(theme["font_label"]),
        "--step-display": _fluid(n("size_display"), 0.45), "--step-page": _fluid(n("size_page"), 0.47),
        "--step-title": _fluid(n("size_title"), 0.52), "--step-section": _fluid(n("size_heading"), 0.62),
        "--step-body": "%srem" % n("size_body"), "--step-small": "%srem" % n("size_small"),
        "--step-meta": "%srem" % n("size_meta"),
        "--weight-display": n("weight_display"), "--weight-heading": n("weight_heading"),
        "--track-display": "%sem" % n("track_display"), "--track-title": "%sem" % round(n("track_display") * 0.8, 4),
        "--leading-tight": n("leading_display"), "--leading-body": n("leading_body"),
        "--label-case": theme["label_case"] if theme["label_case"] in ("uppercase", "none", "lowercase") else "uppercase",
        "--shell": "%spx" % n("shell"), "--gutter": "clamp(%spx, 4vw, %spx)" % (min(20, n("gutter")), n("gutter")),
        "--section-y": "clamp(%spx, 10.5vw, %spx)" % (round(n("section") * 0.46), n("section")),
        "--measure": "%sch" % n("measure"),
        "--grid-gap": "clamp(%spx, 2vw, %spx)" % (min(16, n("grid_gap")), n("grid_gap")),
        "--r-sm": "%gpx" % (8 * radius), "--r-md": "%gpx" % (16 * radius), "--r-lg": "%gpx" % (28 * radius),
        "--r-xl": "%gpx" % (40 * radius),
        "--btn-radius": "%spx" % n("btn_radius"), "--btn-y": "%spx" % n("btn_pad_y"), "--btn-x": "%spx" % n("btn_pad_x"),
        "--btn-weight": n("btn_weight"),
        "--btn-case": "uppercase" if theme["btn_case"] == "uppercase" else "none",
        "--mesh-spacing": n("mesh_spacing"), "--mesh-speed": n("mesh_speed"),
        "--dur-fast": "%gms" % (180 / speed), "--dur-mid": "%gms" % (280 / speed), "--dur-slow": "%gms" % (620 / speed),
        "--dur-reveal": "%gms" % (900 / speed),
        "--grain": "%.3g" % (n("grain") / 100),
    }
    dark = _rules(_surface(theme, "dark"))
    out = [
        ":root{%s%s}" % (_rules(base), _rules(_surface(theme, "light"))),
        ':root[data-theme="dark"]{%s}' % dark,
        '@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){%s}}' % dark,
    ]
    if not theme["mesh"]:
        out.append(".mesh{display:none!important}")
    if not theme["motifs"]:
        out.append(".motif{display:none!important}")
    return Markup("".join(font_faces(theme)) + "".join(out))


def font_faces(theme):
    for font in theme["custom_fonts"] or []:
        name, src = clean_font(font.get("name")), sanitize.css_url(font.get("url"))
        if name and src:
            yield ('@font-face{font-family:"%s";src:url("%s");font-display:swap;'
                   'font-weight:%s;font-style:%s}' % (
                       name, src, sanitize.css_value(font.get("weight"), "100 900"),
                       "italic" if font.get("style") == "italic" else "normal"))


def fonts_href(theme=None, extra=()):
    """One Google Fonts request for exactly the families in use."""
    theme = theme or values()
    uploaded = {clean_font(f.get("name")) for f in theme["custom_fonts"] or []}
    names = [theme[k] for k in ("font_display", "font_body", "font_serif", "font_mono", "font_label")] + list(extra)
    families = []
    for name in dict.fromkeys(clean_font(n) for n in names):
        if not name or name in uploaded:
            continue
        spec = quote_plus(name)
        if name == "Instrument Serif":
            spec += ":ital@0;1"
        elif name in FONTS and name not in SINGLE_WEIGHT:
            spec += ":wght@400;500;600;700"
        families.append("family=" + spec)
    # Families requested separately fail separately: one mistyped name in a
    # combined request would make Google reject every font on the page.
    known = [f for f, n in zip(families, [n for n in dict.fromkeys(clean_font(n) for n in names)
                                          if n and n not in uploaded]) if n in FONTS]
    unknown = [f for f in families if f not in known]
    hrefs = ["https://fonts.googleapis.com/css2?%s&display=swap" % "&".join(known)] if known else []
    return hrefs + ["https://fonts.googleapis.com/css2?%s&display=swap" % f for f in unknown]


def public_schema():
    groups = [{"group": group, "icon": icon, "controls": controls} for group, icon, controls in CONTROLS]
    groups[0]["fonts"] = FONTS
    return groups
