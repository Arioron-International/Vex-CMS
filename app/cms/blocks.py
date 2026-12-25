"""Every kind of section a page can be made of.

A block type is a label, an icon, a group for the "Add section" picker and a
list of fields. The editor builds its inspector from the fields; the matching
template in templates/blocks/ prints them. Adding a section type means adding
an entry here and one template — nothing in the editor changes.

Field options:
  bind   the value lives in Site settings and is shared wherever it appears
  when   only show this control when another field has the given value
"""

from app.cms import modules, store
from app.cms.data import data


def F(key, label, kind="text", default="", **extra):
    return dict(extra, key=key, label=label, kind=kind, default=default)


def L(label="", url="", new=False):
    return {"label": label, "url": url, "new": new}


def eyebrow(default="", **k): return F("eyebrow", "Small label", "text", default, **k)
def heading(default="", **k): return F("heading", "Heading", "textarea", default, **k)
def note(default="", **k): return F("note", "Side note", "textarea", default, **k)
def link(default=None, key="link", label="Link"): return F(key, label, "link", default or L())
def count(default, high=24): return F("count", "How many", "range", default, min=1, max=high, step=1)
def select(key, label, default, *options, **k): return F(key, label, "select", default, options=[list(o) for o in options], **k)
def body(default="", **k): return F("body", "Text", "textarea", default, **k)


SCOPE = lambda default="all": select("scope", "Show", default, ("all", "Everything"),
                                     ("company", "Only the company this page is about"),
                                     ("others", "Everything except the current page"))
HEAD_SIZE = select("head_size", "Heading size", "title", ("display", "Very large"), ("title", "Large"), ("heading", "Medium"))
COLUMNS = lambda default=3: F("columns", "Columns", "range", default, min=1, max=6, step=1)


def _process():
    return [{"title": t, "body": x} for t, x in store.site().process_list()]


def _technologies():
    return [{"text": t} for t in store.site().technology_list()]


def _hours():
    return [{"days": d, "hours": h} for d, h in store.site().office_hours_list()]


def _socials():
    site = store.site()
    rows = [("Hugging Face", site.social_huggingface), ("LinkedIn", site.social_linkedin), ("GitHub", site.social_github),
            ("X", site.social_x), ("Facebook", site.social_facebook), ("Discord", site.social_discord)]
    return [{"link": L(name, url, True)} for name, url in rows if url]


def _footer_columns():
    return data.footer_groups


def _emails():
    site = store.site()
    rows = [("General", site.contact_email), ("Press", site.press_email), ("Careers", site.careers_email),
            ("Business / sales", site.sales_email), ("Technical support", site.support_email)]
    return [{"title": t, "link": L(e, "mailto:" + e)} for t, e in rows if e]


# --------------------------------------------------------------------------
# Settings shared by every section
# --------------------------------------------------------------------------

PADS = [["none", "None"], ["s", "Small"], ["m", "Medium"], ["l", "Large"], ["xl", "Extra large"], ["page", "Page top (clears the menu)"]]
SECTION_FIELDS = [
    select("bg", "Background", "none", ("none", "Page background"), ("sunken", "Tinted"), ("raised", "Raised"),
           ("inverse", "Dark contrast"), ("custom", "My own colour"), group="Background"),
    F("bg_color", "Background colour", "color", "", when={"bg": "custom"}, group="Background"),
    F("text_color", "Text colour", "color", "", group="Background"),
    F("bg_image", "Background image or video", "image", "", group="Background"),
    F("bg_overlay", "Darken the image", "range", 40, min=0, max=95, step=5, unit="%", when={"bg_image": "*"}, group="Background"),
    F("mesh", "Gravity mesh", "bool", False, group="Decoration"),
    select("motif", "Corner drawing", "none", ("none", "None"), ("0", "Orbit"), ("1", "Frames"), ("2", "Arc"), ("3", "Levels"),
           ("4", "Two bodies"), ("5", "Hexagon"), ("custom", "My own image"), group="Decoration"),
    F("motif_image", "Corner image", "image", "", when={"motif": "custom"}, group="Decoration"),
    select("motif_pos", "Corner", "br", ("tl", "Top left"), ("tr", "Top right"), ("bl", "Bottom left"), ("br", "Bottom right"),
           group="Decoration"),
    F("motif_size", "Drawing size", "range", 220, min=80, max=900, step=10, unit="px", group="Decoration"),
    F("motif_opacity", "Drawing strength", "range", 32, min=5, max=100, step=1, unit="%", group="Decoration"),
    F("line_top", "Line above", "bool", False, group="Decoration"),
    F("line_bottom", "Line below", "bool", False, group="Decoration"),
    F("pad_top", "Space above", "select", "l", options=PADS, group="Spacing"),
    F("pad_bottom", "Space below", "select", "l", options=PADS, group="Spacing"),
    F("pad_top_px", "Exact space above", "range", None, min=0, max=400, step=2, unit="px", group="Spacing"),
    F("pad_bottom_px", "Exact space below", "range", None, min=0, max=400, step=2, unit="px", group="Spacing"),
    F("min_height", "Minimum height", "range", 0, min=0, max=100, step=5, unit="vh", group="Spacing"),
    select("width", "Content width", "normal", ("narrow", "Narrow"), ("normal", "Normal"), ("full", "Edge to edge"), group="Spacing"),
    select("animate", "Entrance", "", ("", "Default"), ("none", "None"), ("fade", "Fade"), ("up", "Rise"), ("left", "From left"),
           ("right", "From right"), ("zoom", "Zoom"), group="Behaviour"),
    select("hide_on", "Hide on", "", ("", "Never"), ("mobile", "Phones"), ("desktop", "Computers"), group="Behaviour"),
    F("anchor", "Link name (for #links)", "text", "", group="Behaviour"),
    F("cls", "CSS class", "text", "", group="Behaviour"),
]

BLOCKS = {}


def block(key, label, icon, group, fields, section=None, help="", **extra):
    BLOCKS[key] = dict(extra, key=key, label=label, icon="fa-solid " + icon, group=group, fields=fields,
                       section=section or {}, help=help)


# --------------------------------------------------------------------------
# Free layouts
#
# A "free" section holds other blocks, nested as deep as needed:
#     {"id", "type", "props", "styles", "blocks": [...]}
#   kids    this block holds others
#   inner   only exists inside a free layout
#   nest    an ordinary section that also fits in a column
#   main    the part whose style opens first in the editor
#   start   what a new one contains
# --------------------------------------------------------------------------

GAP = lambda default: F("gap", "Space between", "range", default, min=0, max=160, step=2, unit="px")
PHOTO = [F("photo", "Background image or video", "image", ""),
         F("shade", "Darken the image", "range", 40, min=0, max=95, step=5, unit="%", when={"photo": "*"})]
PLACE = lambda label, default="start", *more: select("place", label, default, ("start", "Top"), ("center", "Middle"), ("end", "Bottom"), *more)
OWN = "Build your own"

# A record's fields are chosen by name. `pick` says whose: "around" is what
# this part of the page is about, "own" is the list's own content type.
DATES = select("dates", "Dates as", "", ("", "The site's usual way"), ("dmy", "5 March 2026"), ("mdy", "March 5, 2026"), ("short", "5 Mar 2026"),
               ("weekday", "Thursday 5 March"), ("dm", "5 March"), ("month", "March 2026"), ("day", "5"), ("mon", "Mar"), ("year", "2026"),
               ("time", "18:30"), ("full", "5 March 2026, 18:30"), ("number", "05.03.2026"), ("iso", "2026-03-05"), when_kind=["date", "moment", "datetime"])
TESTS = [("is", "is"), ("not", "is not"), ("has", "contains"), ("more", "is more than"), ("less", "is less than"), ("future", "is today or later"),
         ("past", "is over"), ("set", "is filled in or ticked"), ("unset", "is empty or not ticked")]
VALUED = ["is", "not", "has", "more", "less"]


def condition(whose, label, *more):
    """Three controls that together say when something is shown."""
    return [F("if_field", label, "field", "", pick=whose, none="Always" if whose == "around" else "Everything"),
            select("if_test", "Condition", "set" if whose == "around" else "is", *TESTS, *more, when={"if_field": "*"}),
            F("if_value", "Value", "text", "", when={"if_field": "*", "if_test": VALUED})]


block("free", "Free layout", "fa-table-cells", OWN, [GAP(40)], {}, "An open space. Add columns, boxes, text, pictures and more, anywhere.",
      kids=True, start=[{"type": "row", "blocks": [
          {"type": "column", "props": {"place": "center"}, "blocks": [{"type": "el_heading"}, {"type": "el_text"}, {"type": "el_button"}]},
          {"type": "column", "blocks": [{"type": "el_image"}]}]}])
block("row", "Columns", "fa-table-columns", OWN, [
    GAP(40), PLACE("Line up", "stretch", ("stretch", "Same height")),
    select("tablet", "On tablets", "keep", ("keep", "Same as on a computer"), ("two", "Two in a row"), ("one", "One under another")),
    select("phone", "On phones", "one", ("one", "One under another"), ("two", "Two in a row"), ("keep", "Same as on a computer")),
    F("flip", "Last one first on phones", "bool", False),
], inner=True, kids=True, start=[{"type": "column"}, {"type": "column"}])
block("column", "Column", "fa-grip-lines-vertical", OWN, [
    F("share", "Width compared with the others", "range", 1, min=0.25, max=6, step=0.25),
    GAP(18), PLACE("Contents sit at", "start", ("between", "Spread out")), F("sticky", "Stays in view while scrolling", "bool", False), *PHOTO,
], inner=True, kids=True, help="Holds anything. Drag things in, or press + inside it.")
block("group", "Box", "fa-vector-square", OWN, [
    select("flow", "Contents go", "down", ("down", "Down"), ("across", "Across")), GAP(14), PLACE("Line up", "start"),
    select("spread", "Position", "start", ("start", "Start"), ("center", "Centre"), ("end", "End"), ("between", "Spread out"), when={"flow": "across"}),
    F("url", "Make the whole box a link", "url", "", help="Write {item.url} to go to the entry shown here."),
    F("url_label", "Link description for screen readers", "text", "", when={"url": "*"}), *PHOTO, *condition("around", "Only show when"),
], inner=True, kids=True, help="Keeps things together: a card, a row of buttons, an icon beside a text.")

block("repeat", "List of content", "fa-layer-group", OWN, [
    F("source", "What to list", "select", "", options="listable"),
    COLUMNS(3), GAP(32), F("inner_gap", "Space inside each", "range", 12, min=0, max=80, step=2, unit="px"),
    count(6, 100), F("sort", "Sort by", "field", "", pick="own", none="Its usual order"),
    F("back", "Highest or newest first", "bool", False, when={"sort": "*"}),
    select("scope", "Leave out", "all", ("all", "Nothing"), ("others", "The one this page is about")),
    *condition("own", "Only those where", ("here", "is what this page is about")),
    F("paging", "Links to more when there are too many", "bool", False), F("empty", "When there is nothing", "text", ""),
], inner=True, kids=True, help="Whatever you put inside is repeated for every entry. Use “Field” items to show its details, or write {item.title} in any text.",
      start=[{"type": "el_field", "props": {"field": "title", "look": "subhead", "level": "h3", "link": True}}])

ITEMS = "Items"
block("el_heading", "Heading", "fa-heading", ITEMS, [
    F("text", "Heading", "textarea", "A heading."), select("size", "Size", "heading", ("display", "Very large"), ("title", "Large"), ("heading", "Medium"), ("subhead", "Small")),
    select("level", "Level, for search engines", "h2", ("h1", "Main title of the page"), ("h2", "Heading"), ("h3", "Subheading"), ("h4", "Smaller subheading"), ("p", "Not a heading")),
], inner=True, main="text")
block("el_text", "Text", "fa-align-left", ITEMS, [
    F("text", "Text", "textarea", "Write something here."), select("size", "Size", "", ("", "Normal"), ("large", "Large"), ("small", "Small")),
], inner=True, main="text")
block("el_label", "Small label", "fa-tag", ITEMS, [F("text", "Label", "text", "Label")], inner=True, main="text")
block("el_button", "Button", "fa-hand-pointer", ITEMS, [
    F("button", "Button", "link", dict(L("Button", "/"), look="solid")), F("wide", "Full width", "bool", False),
], inner=True, main="button")
block("el_image", "Image or video", "fa-image", ITEMS, [
    F("image", "Image, video or drawing", "image", "art:contour:3"), F("alt", "Description for screen readers", "text", ""),
    F("href", "Link when clicked", "url", ""), F("caption", "Caption", "text", ""),
], inner=True, main="image")
block("el_icon", "Icon", "fa-star", ITEMS, [F("icon", "Icon", "icon", "fa-solid fa-star"), F("href", "Link when clicked", "url", ""),
      F("label", "Description for screen readers", "text", "", when={"href": "*"})], inner=True, main="icon")
block("el_list", "List", "fa-list-ul", ITEMS, [
    F("items", "Points", "list", [{"text": "First"}, {"text": "Second"}, {"text": "Third"}], item="Point", fields=[F("text", "Text", "textarea", "Point")]),
    select("look", "Look", "dots", ("dots", "Dots"), ("numbers", "Numbers"), ("icon", "An icon"), ("none", "Nothing")),
    F("icon", "Icon", "icon", "fa-solid fa-check", when={"look": "icon"}),
], inner=True)
block("el_field", "Field", "fa-database", ITEMS, [
    F("field", "What to show", "field", "title", pick="around"),
    select("look", "Look", "", ("", "Normal"), ("display", "Very large heading"), ("title", "Large heading"), ("heading", "Medium heading"), ("subhead", "Small heading"),
           ("large", "Large text"), ("small", "Small text"), ("label", "Small label"), when_kind=["text", "textarea", "number", "select", "date", "moment", "datetime", "checkbox", "relation", "email", "url", "lines"]),
    select("level", "Level, for search engines", "p", ("p", "Not a heading"), ("h1", "Main title of the page"), ("h2", "Heading"), ("h3", "Subheading"),
           when={"look": ["display", "title", "heading", "subhead"]}),
    DATES, F("trim", "Shorten to", "range", 0, min=0, max=600, step=10, unit="letters", when_kind=["text", "textarea"]),
    F("link", "Link to the entry's page", "bool", False), F("before", "Text in front", "text", ""), F("after", "Text behind", "text", ""),
], inner=True, main="field", help="Shows one detail of the entry this part of the page is about.")
block("el_details", "All details", "fa-table-list", ITEMS, [
    F("items", "Details", "list", [], item="Detail", help="Leave empty to show every short field that is filled in.",
      fields=[F("field", "Detail", "field", "", pick="around"), F("label", "Name", "text", "", help="Leave empty to use the field's own name.")]), DATES,
], inner=True, help="A table with the names and values of the entry's fields.")
block("el_line", "Line", "fa-minus", ITEMS, [
    F("thickness", "Thickness", "range", 1, min=1, max=20, step=1, unit="px"), F("color", "Colour", "color", ""),
    select("look", "Look", "solid", ("solid", "Solid"), ("dashed", "Dashed"), ("dotted", "Dotted")),
], inner=True)
block("el_embed", "Map or other site", "fa-window-maximize", ITEMS, [
    F("url", "Address to show", "url", "", help="Use the address from the other site's “Embed” option. It has to start with https."),
    F("title", "Description for screen readers", "text", ""), F("height", "Height", "range", 420, min=80, max=1200, step=10, unit="px"),
], inner=True)


# --------------------------------------------------------------------------
# Openers
# --------------------------------------------------------------------------

block("hero", "Home opener", "fa-star", "Openers", [
    eyebrow(bind="site.1.hero_eyebrow"), heading(bind="site.1.hero_headline"),
    F("intro", "Introduction", "textarea", "", bind="site.1.hero_standfirst"),
    link(L("Get in touch", "/contact"), "primary", "Main button"),
    link(L("About", "/about"), "secondary", "Second button"),
    select("art", "Artwork", "none", ("none", "None"), ("media", "Image, video or drawing"), ("sheet", "Gravity surface (3D, moving)")),
    F("nodes", "Show the companies on the surface", "bool", True, when={"art": "sheet"}),
    F("depth", "Well depth", "range", 1, min=0.2, max=2.5, step=0.1, when={"art": "sheet"}),
    F("image", "Image, video or drawing", "image", "art:well:1", when={"art": "media"}),
    select("layout", "Layout", "aside", ("aside", "Headline left, introduction right"), ("split", "Text left, artwork right"), ("stage", "Artwork behind the text"),
           ("center", "Centred")),
    F("scroll", "Scroll hint", "text", "Scroll"),
], {"pad_top": "page", "pad_bottom": "m", "min_height": 100, "motif": "0", "motif_pos": "tr", "motif_size": 380, "motif_opacity": 50}, "The large opening of the home page.")

block("page_hero", "Page opener", "fa-heading", "Openers", [
    link(L(), "back", "Back link"), eyebrow("Label"), heading("Page heading."),
    F("note", "Introduction", "textarea", ""), link(),
    select("size", "Heading size", "page", ("display", "Very large"), ("page", "Large"), ("title", "Medium")),
    F("buttons", "Buttons", "list", [], item="Button", fields=[link(L("Button", "/"), "link", "Button")]),
    F("image", "Image, video or drawing", "image", ""),
], {"pad_top": "page", "pad_bottom": "m", "motif": "1", "motif_pos": "tr", "motif_size": 380, "motif_opacity": 50},
    "Label, headline and a short introduction.")

# --------------------------------------------------------------------------
# Text and media
# --------------------------------------------------------------------------

block("text_split", "Heading and text", "fa-align-left", "Text", [
    eyebrow("Label"), heading("A clear heading."), HEAD_SIZE, body("Write something here."), link(),
    F("button", "Button", "link", L()),
    F("details", "Side list", "list", [], item="Point", fields=[F("title", "Title", "text", "Title"), F("body", "Text", "textarea", "Short text.")]),
    F("image", "Image, video or drawing", "image", ""),
    select("side", "Text side", "right", ("right", "Heading left, text right"), ("left", "Text left, heading right"),
           ("stack", "Stacked"), ("center", "Centred")),
    F("large", "Larger text", "bool", True),
])
block("rich_text", "Long text", "fa-paragraph", "Text", [
    eyebrow(""), heading(""), F("content", "Text", "markdown", "Write here. Use **bold**, *italic*, lists, tables and images."),
    select("align", "Position", "offset", ("offset", "Reading column, offset"), ("left", "Left"), ("center", "Centred"), ("wide", "Full width")),
], {"pad_top": "s", "pad_bottom": "l"}, "Formatted text with headings, lists, tables and images.")
block("statement", "Large statement", "fa-quote-left", "Text", [
    F("text", "Statement", "textarea", "One sentence worth stopping for."), F("source", "Name or source", "text", ""),
    F("serif", "Accent font", "bool", True),
], {"pad_top": "m", "pad_bottom": "m"})
block("image", "Image or video", "fa-image", "Media", [
    F("image", "Image, video or drawing", "image", "art:contour:3"), F("alt", "Description for screen readers", "text", ""),
    F("caption", "Caption", "text", ""), F("href", "Link when clicked", "url", ""),
    select("ratio", "Shape", "16/9", ("auto", "Original"), ("21/9", "Panorama"), ("16/9", "Wide"), ("4/3", "Standard"), ("1/1", "Square"), ("3/4", "Portrait")),
], {"pad_top": "s", "pad_bottom": "s"})
block("gallery", "Gallery", "fa-images", "Media", [
    eyebrow(""), heading(""),
    F("images", "Images", "list", [{"image": "art:orbit:2"}, {"image": "art:strata:5"}, {"image": "art:lattice:3"}], item="Image",
      fields=[F("image", "Image", "image", ""), F("caption", "Caption", "text", "")]),
    COLUMNS(3), select("ratio", "Shape", "4/3", ("auto", "Original"), ("16/9", "Wide"), ("4/3", "Standard"), ("1/1", "Square"), ("3/4", "Portrait")),
], {"pad_top": "m", "pad_bottom": "m"})
block("video", "Embedded video", "fa-circle-play", "Media", [
    heading(""), F("url", "YouTube, Vimeo or video file address", "url", ""), F("caption", "Caption", "text", ""),
], {"pad_top": "m", "pad_bottom": "m"})
block("feature_grid", "Feature grid", "fa-table-cells-large", "Text", [
    eyebrow("Label"), heading("What it includes."), HEAD_SIZE, note(""),
    F("items", "Items", "list", [{"title": "First", "body": "Say what it does."}, {"title": "Second", "body": "Say what it does."},
                                 {"title": "Third", "body": "Say what it does."}], item="Item",
      fields=[F("title", "Title", "text", "Title"), F("body", "Text", "textarea", ""), F("icon", "Icon", "icon", ""),
              F("image", "Image", "image", ""), link()]),
    COLUMNS(3), select("look", "Look", "lines", ("lines", "Ruled"), ("cards", "Cards"), ("numbers", "Numbered")),
])
block("steps", "Steps", "fa-list-ol", "Text", [
    eyebrow("Working together"), heading("", bind="site.1.process_heading"), HEAD_SIZE, note(""),
    F("items", "Steps", "list", _process, item="Step", fields=[F("title", "Title", "text", "Step"), F("body", "Text", "textarea", "")]),
])
block("faq", "Questions and answers", "fa-circle-question", "Text", [
    eyebrow("Questions"), heading("Asked often."), HEAD_SIZE,
    F("items", "Questions", "list", [{"question": "A question?", "answer": "The answer."}], item="Question",
      fields=[F("question", "Question", "text", "A question?"), F("answer", "Answer", "textarea", "The answer.")]),
])
block("columns", "Columns", "fa-table-columns", "Text", [
    F("items", "Columns", "list", [{"content": "### First\nText."}, {"content": "### Second\nText."}], item="Column",
      fields=[F("image", "Image", "image", ""), F("content", "Text", "markdown", "Text."), link()]),
    COLUMNS(2),
], {"pad_top": "m", "pad_bottom": "m"})
block("cta", "Call to action", "fa-bullhorn", "Openers", [
    eyebrow(""), F("text", "Statement", "textarea", "", bind="site.1.closing_statement"), F("body", "Text", "textarea", ""),
    link(L("Get in touch", "/contact"), "primary", "Main button"), link(L(), "secondary", "Second button"),
    select("size", "Text size", "display", ("display", "Very large"), ("title", "Large")),
], {"bg": "inverse", "pad_top": "xl", "pad_bottom": "xl"})
block("buttons", "Buttons", "fa-hand-pointer", "Text", [
    F("buttons", "Buttons", "list", [{"link": L("Button", "/")}], item="Button", fields=[link(L("Button", "/"), "link", "Button")]),
    select("align", "Position", "left", ("left", "Left"), ("center", "Centre"), ("right", "Right")),
], {"pad_top": "s", "pad_bottom": "s"})
block("spacer", "Empty space", "fa-arrows-up-down", "Text", [
    F("height", "Height", "range", 80, min=8, max=400, step=4, unit="px"), F("line", "Line across the middle", "bool", False),
], {"pad_top": "none", "pad_bottom": "none"})
block("html", "Custom HTML", "fa-code", "Advanced", [
    F("html", "HTML", "code", "<p>Paste an embed or your own HTML.</p>"),
], {"pad_top": "s", "pad_bottom": "s"}, "For embeds and one-off code.", admin=True)

# --------------------------------------------------------------------------
# Diagrams and figures
# --------------------------------------------------------------------------

block("diagram", "Diagram", "fa-diagram-project", "Data", [
    eyebrow("Structure"), heading("How it fits together."), HEAD_SIZE,
    note(""),
    F("diagram", "Diagram", "diagram", None, help="Until you edit it, this is drawn from your list of companies, or an example if there are none."),
    F("diagram_label", "Description for screen readers", "text", "Diagram"),
], {"bg": "sunken", "pad_top": "m", "pad_bottom": "m"}, "Boxes and arrows you can drag, connect and restyle.")
block("chart", "Chart", "fa-chart-simple", "Data", [
    eyebrow("Figures"), heading("A chart."), HEAD_SIZE, note(""),
    select("chart_type", "Chart", "column", ("column", "Columns"), ("bar", "Horizontal bars"), ("line", "Line"), ("area", "Area"), ("donut", "Ring")),
    F("rows", "Values", "list", [{"label": "2023", "value": "24"}, {"label": "2024", "value": "41"}, {"label": "2025", "value": "68"}],
      item="Value", fields=[F("label", "Label", "text", "Label"), F("value", "Number", "text", "10"), F("note", "Note", "text", "")]),
    F("suffix", "Unit after the number", "text", ""), F("max", "Highest value on the scale", "text", ""),
    F("caption", "Caption", "text", ""),
])
block("metrics", "Figures", "fa-gauge-high", "Data", [
    eyebrow("Figures"), heading("", bind="site.1.numbers_heading"), HEAD_SIZE, note("", bind="site.1.numbers_note"),
    F("group", "Which figures", "select", "home", options="metric_groups"),
    F("count_up", "Count up when seen", "bool", True),
], {"pad_top": "m", "pad_bottom": "m"}, "Numbers managed under Figures.", manage="metrics")
block("text_metrics", "Text with figures", "fa-chart-line", "Data", [
    eyebrow("In numbers"), heading("", bind="site.1.infrastructure_heading"), HEAD_SIZE, body("", bind="site.1.infrastructure_body"), link(),
    F("group", "Which figures", "select", "infrastructure", options="metric_groups"),
    F("count_up", "Count up when seen", "bool", True),
], {}, manage="metrics")
block("timeline", "Timeline", "fa-timeline", "Data", [
    eyebrow("History"), heading("How we got here."), HEAD_SIZE, note(""),
], {"pad_top": "m", "pad_bottom": "m"}, manage="milestones")

# --------------------------------------------------------------------------
# Company content
# --------------------------------------------------------------------------

block("marquee", "Moving strip", "fa-arrows-left-right", "Media", [
    F("items", "Words", "list", _technologies, item="Word", fields=[F("text", "Word", "text", "Word"), F("image", "Logo", "image", "")]),
    F("separator", "Separator", "text", "/"), F("seconds", "Seconds per loop", "range", 48, min=8, max=160, step=2),
    F("reverse", "Move right", "bool", False), F("large", "Large type", "bool", False),
], {"pad_top": "none", "pad_bottom": "none", "width": "full"})
block("clients", "Client names", "fa-handshake", "Company", [eyebrow("Trusted by teams at")],
      {"pad_top": "s", "pad_bottom": "s", "line_bottom": True}, manage="clients")
block("clients_work", "Client work and quotes", "fa-briefcase", "Company", [
    eyebrow("Clients"), heading("Who we've built for."), HEAD_SIZE, note(""),
    F("work_label", "Label above the work", "text", "Selected work"),
    F("show_work", "Show work", "bool", True), F("show_quotes", "Show quotes", "bool", True),
], {"bg": "sunken"}, manage="clients")
block("news_latest", "Latest news", "fa-newspaper", "Company", [
    eyebrow("Latest"), heading("News."), HEAD_SIZE, note(""), link(L("All news", "/news")),
    count(4), SCOPE(), select("layout", "Layout", "lead", ("lead", "One large, the rest beside it"), ("grid", "Grid"), ("rows", "Rows")),
], {"pad_top": "m", "pad_bottom": "m"}, manage="news")
block("newsroom_strip", "News strip", "fa-bolt", "Company", [
    F("text", "Label", "text", "Latest"), F("icon", "Icon", "icon", "fa-solid fa-bolt"), link(L("All news", "/news")), count(3, 5),
], {"pad_top": "none", "pad_bottom": "none"}, manage="news")
block("brand_index", "Company index", "fa-list", "Company", [
    eyebrow("Companies"), heading("Our companies."), HEAD_SIZE, note("", bind="site.1.ecosystem_intro"), SCOPE(),
    select("marker", "In front of each", "number", ("number", "Number"), ("logo", "Logo or code"), ("none", "Nothing")),
    F("preview", "Large preview beside the list", "bool", True), F("compact", "Smaller names", "bool", False),
], manage="brands")
block("feature_brand", "Company in focus", "fa-crosshairs", "Company", [
    eyebrow("In focus"), F("brand", "Company", "select", "", options="brands"), F("facts", "Show facts", "bool", True),
    F("link_text", "Link text", "text", "{name}"),
], {"pad_top": "m", "pad_bottom": "m"}, manage="brands")
block("research_latest", "Latest research", "fa-flask", "Company", [
    eyebrow("Research"), heading("Published research."), HEAD_SIZE, note(""), link(L("All research", "/research")),
    F("featured", "Lead with the featured paper and its results", "bool", True), F("read_text", "Featured link text", "text", "Read the paper"),
    count(3), SCOPE(),
], manage="research")
block("leadership", "People", "fa-user-group", "Company", [
    eyebrow("Leadership"), heading("Who runs it."), HEAD_SIZE, note(""),
    select("layout", "Layout", "rows", ("rows", "Rows with biographies"), ("grid", "Portraits"), ("names", "Names only")),
], {"bg": "inverse"}, manage="people")
block("jobs_latest", "Open roles", "fa-id-badge", "Company", [
    eyebrow("Careers"), heading("Open roles."), HEAD_SIZE, note("", bind="site.1.careers_body"), link(L("All roles", "/careers")),
    count(4), SCOPE(),
], manage="jobs")
block("products_latest", "Products", "fa-cube", "Company", [
    eyebrow(""), heading("Products"), HEAD_SIZE, note(""), link(L("All products", "/products")), count(12), SCOPE(),
    select("layout", "Layout", "grid", ("grid", "Grid"), ("index", "Large list")),
], manage="products")

# Full lists, with their filters
block("brands_list", "All companies", "fa-building", "Full lists", [
    F("read_text", "Link text", "text", "Read more"), F("chips", "Practices shown", "range", 3, min=0, max=8, step=1),
], {"pad_top": "s", "pad_bottom": "l"}, manage="brands")
block("products_list", "All products", "fa-cubes", "Full lists", [F("empty", "When empty", "text", "Nothing published here yet.")],
      {"pad_top": "s", "pad_bottom": "l"}, manage="products")
block("news_list", "All news", "fa-newspaper", "Full lists", [
    F("filters", "Category filter", "bool", True), F("all_text", "“All” filter", "text", "All"), F("read_text", "Link text", "text", "Read"),
    F("featured", "Lead with the featured story", "bool", True),
    F("empty", "When empty", "text", "Nothing published under this category yet."),
], {"pad_top": "s", "pad_bottom": "l"}, manage="news")
block("research_list", "All research", "fa-flask", "Full lists", [
    heading("All publications"), F("filters", "Topic filter", "bool", True), F("all_text", "“All” filter", "text", "All"),
    F("featured", "Lead with the featured paper", "bool", True), F("artifact_text", "Weights label", "text", "Weights available"),
    F("empty", "When empty", "text", "No publications under this topic yet."),
], {"pad_top": "s", "pad_bottom": "l"}, manage="research")
block("jobs_list", "All roles", "fa-id-badge", "Full lists", [
    F("one", "Heading for one role", "text", "{count} open role"), F("many", "Heading for several", "text", "{count} open roles"),
    F("filters", "Department filter", "bool", True), F("all_text", "“All” filter", "text", "All"),
    F("empty", "When empty", "textarea", "No open roles right now."),
], {"pad_top": "s", "pad_bottom": "l"}, manage="jobs")
block("search", "Search", "fa-magnifying-glass", "Full lists", [
    eyebrow("Search"), F("placeholder", "Text inside the box", "text", "What are you looking for?"),
    F("intro", "Before searching", "textarea", "Search everything on this site."),
    F("one", "One result", "text", "{count} result for “{term}”"), F("many", "Several results", "text", "{count} results for “{term}”"),
    F("none", "No results", "text", "Nothing matched “{term}”."),
    F("none_help", "No results, second line", "textarea",
      'Try a broader term, or go back to the <a href="/">home page</a>.'),
], {"pad_top": "page", "pad_bottom": "l", "motif": "1", "motif_pos": "tr", "motif_size": 380, "motif_opacity": 50})
block("contact_form", "Contact form", "fa-envelope", "Full lists", [
    F("routes", "Addresses", "list", _emails, item="Address", fields=[F("title", "Label", "text", "Label"), link()]),
    F("place_label", "Address label", "text", "Where we are"), F("address", "Address", "textarea", "", bind="site.1.contact_address"),
    F("phone", "Phone", "text", "", bind="site.1.contact_phone"),
    F("hours_label", "Hours label", "text", "Office hours"),
    F("hours", "Hours", "list", _hours, item="Row", fields=[F("days", "Days", "text", "Days"), F("hours", "Hours", "text", "Hours")]),
    F("fields", "Form fields", "list", [
        {"name": "name", "label": "Name", "type": "text", "required": True, "half": True},
        {"name": "email", "label": "Email", "type": "email", "required": True, "half": True},
        {"name": "organisation", "label": "Organisation", "type": "text", "half": True},
        {"name": "enquiry_type", "label": "What is this about", "type": "select", "half": True, "placeholder": "Select…",
         "options": "A question\nWork together\nSomething else"},
        {"name": "subject", "label": "Subject", "type": "text"},
        {"name": "message", "label": "Message", "type": "textarea", "required": True},
    ], item="Field", fields=[
        F("label", "Label", "text", "Label"),
        select("type", "Type", "text", ("text", "Short text"), ("email", "Email"), ("tel", "Phone"), ("url", "Web address"),
               ("textarea", "Long text"), ("select", "Menu"), ("checkbox", "Tick box")),
        F("placeholder", "Hint inside the field", "text", ""), F("options", "Menu choices, one per line", "lines", "", when={"type": "select"}),
        F("companies", "Also list the companies", "bool", False, when={"type": "select"}),
        F("required", "Required", "bool", False), F("half", "Half width", "bool", False),
        F("name", "Stored as", "text", "", help="Leave name, email and message as they are: replies depend on them."),
    ]),
    F("button", "Button", "text", "Send message"),
    F("note", "Below the button", "textarea", "We only use your details to reply."),
], {"pad_top": "s", "pad_bottom": "l", "motif": "3"})
TYPED = ["name", "text", "email", "tel", "url", "number", "textarea", "select"]
block("form", "Form", "fa-clipboard-list", "Text", [
    F("name", "Form name", "text", "Form", help="Only you see this. It says in the inbox which form an answer came from."),
    F("questions", "Questions", "list", [
        {"label": "Name", "kind": "name", "required": True, "half": True}, {"label": "Email", "kind": "email", "required": True, "half": True},
        {"label": "Message", "kind": "textarea", "required": True},
    ], item="Question", fields=[
        F("label", "Question", "text", "Question"),
        select("kind", "Answer", "text", ("text", "Short text"), ("textarea", "Long text"), ("name", "Name"), ("email", "Email"), ("tel", "Phone"),
               ("url", "Web address"), ("number", "Number"), ("date", "Date"), ("time", "Time"), ("select", "Pick one, from a menu"),
               ("radio", "Pick one, all shown"), ("checkboxes", "Pick several"), ("checkbox", "Tick box"), ("note", "No answer: just text")),
        F("options", "Choices, one per line", "lines", "First\nSecond", when={"kind": ["select", "radio", "checkboxes"]}),
        F("low", "Lowest", "text", "", when={"kind": "number"}), F("high", "Highest", "text", "", when={"kind": "number"}),
        F("placeholder", "Hint inside the box", "text", "", when={"kind": TYPED}), F("help", "Help below it", "text", ""),
        F("required", "Has to be answered", "bool", False), F("half", "Half width", "bool", False),
        F("if_question", "Ask only after", "field", "", pick="questions", none="Always ask it", help="An earlier question."),
        F("if_answer", "And its answer is", "text", "", when={"if_question": "*"}, help="Leave empty for any answer. For a tick box, write Yes."),
    ]),
    F("button", "Button", "text", "Send"), F("note", "Below the button", "textarea", ""),
    select("look", "Boxes", "line", ("line", "Line below"), ("box", "Outlined"), ("fill", "Filled")),
    select("then", "After sending", "text", ("text", "Show a message"), ("page", "Open a page")),
    F("thanks", "Message", "textarea", "Thank you. Your answers have been received.", when={"then": "text"}),
    F("go", "Page to open", "url", "", when={"then": "page"}),
], help="Ask anything. Answers arrive in the inbox.")

# --------------------------------------------------------------------------
# Detail pages — each prints the record the page is about
# --------------------------------------------------------------------------

BACK = lambda text, url: link(L(text, url), "back", "Back link")
OPENER = {"pad_top": "page", "pad_bottom": "m", "motif": "1", "motif_pos": "tr", "motif_size": 380, "motif_opacity": 50}
R = "This page"
block("brand_hero", "Company opener", "fa-building", R, [BACK("← Companies", "/companies"), F("visit", "Website link", "text", "Visit"),
      F("flagship", "Flagship badge", "text", "Flagship")], OPENER, needs="brand")
block("brand_identity", "Company image and facts", "fa-panorama", R, [eyebrow("At a glance"), F("show_approach", "Show approach", "bool", True)],
      {"pad_top": "none", "pad_bottom": "m"}, needs="brand")
block("record_gallery", "Screenshots", "fa-images", R, [eyebrow("Mockups & screenshots"), COLUMNS(2)], {"pad_top": "m", "pad_bottom": "m"},
      needs="record")
block("brand_statement", "Company statement", "fa-quote-left", R, [], {"pad_top": "m", "pad_bottom": "m"}, needs="brand")
block("brand_overview", "Company overview", "fa-align-left", R, [eyebrow("Overview"), F("practice", "Practices label", "text", "Practice")],
      {"bg": "sunken"}, needs="brand")
block("product_hero", "Product opener", "fa-cube", R, [BACK("← Products", "/products"), F("open", "Link when live", "text", "Open"),
      F("learn", "Link before launch", "text", "Learn more"), F("flagship", "Flagship badge", "text", "Flagship")], OPENER, needs="product")
block("product_media", "Product image", "fa-image", R, [F("drawn", "Draw something when there is no image", "bool", False)],
      {"pad_top": "none", "pad_bottom": "m"}, needs="product")
block("product_summary", "Product summary", "fa-align-left", R, [], {"pad_top": "none", "pad_bottom": "m"}, needs="product")
block("product_features", "Product features", "fa-table-cells-large", R, [eyebrow("Features"), COLUMNS(3)],
      {"bg": "sunken", "pad_top": "m", "pad_bottom": "m"}, needs="product")
block("product_body", "Product text", "fa-paragraph", R, [], {}, needs="product")
block("paper_hero", "Paper opener", "fa-flask", R, [BACK("← Research", "/research"), F("toolbar", "Listen and share", "bool", True)], OPENER, needs="paper")
block("paper_body", "Paper text", "fa-paragraph", R, [
    F("authors", "Authors label", "text", "Authors"), F("authors_default", "When no authors are given", "text", "{site}"),
    F("published", "Date label", "text", "Published"), F("artifacts", "Artifacts label", "text", "Artifacts"),
    F("artifact_text", "Artifacts link", "text", "Weights and data"), F("results", "Results label", "text", "Results"),
    F("findings", "Findings label", "text", "In short")], {"pad_top": "s", "pad_bottom": "l"}, needs="paper")
block("article_hero", "Article opener", "fa-newspaper", R, [BACK("← News", "/news"), F("toolbar", "Listen and share", "bool", True)],
      OPENER, needs="article")
block("article_media", "Article image", "fa-image", R, [
    select("ratio", "Shape", "21/9", ("21/9", "Panorama"), ("16/9", "Wide"), ("4/3", "Standard"), ("auto", "Original"))],
      {"pad_top": "none", "pad_bottom": "none"}, needs="article")
block("article_body", "Article text", "fa-paragraph", R, [], {"pad_top": "m", "pad_bottom": "m"}, needs="article")
block("article_nav", "Previous and next", "fa-arrow-right-arrow-left", R, [F("previous", "Previous", "text", "← Previous"), F("next", "Next", "text", "Next →")],
      {"pad_top": "s", "pad_bottom": "l"}, needs="article")
block("job_hero", "Role opener", "fa-id-badge", R, [BACK("← Careers", "/careers")], OPENER, needs="job")
block("job_body", "Role and application form", "fa-file-signature", R, [
    F("own", "Responsibilities heading", "text", "What you will own"), F("want", "Requirements heading", "text", "What we are looking for"),
    F("apply", "Form heading", "text", "Apply"), F("apply_note", "Form introduction", "textarea", ""),
    F("f_name", "Name field", "text", "Name"), F("f_email", "Email field", "text", "Email"), F("f_portfolio", "Portfolio field", "text", "Portfolio or GitHub"),
    F("f_message", "Message field", "text", "Why this role"), F("button", "Button", "text", "Send application")],
      {"pad_top": "s", "pad_bottom": "l"}, needs="job")

# --------------------------------------------------------------------------
# Site-wide pieces
# --------------------------------------------------------------------------

GLOBAL_BLOCKS = {
    "header": {"key": "header", "label": "Header and menu", "icon": "fa-solid fa-bars", "template": "global_header", "fields": [
        F("logo_light", "Logo on light", "image", "", help="Without a logo, the site name is shown."),
        F("logo_dark", "Logo on dark", "image", ""),
        F("logo_height", "Logo height", "range", 30, min=14, max=90, step=1, unit="px"),
        F("menu", "Menu", "list", [
            {"link": L("Home", "/")}, {"link": L("About", "/about")}, {"link": L("News", "/news")}], item="Menu item", fields=[
                link(L("Menu item", "/")),
                select("panel", "Opens", "", ("", "The page"), ("companies", "A panel with the companies"), ("links", "A panel with my links")),
                F("links", "Panel links", "list", [], item="Link", when={"panel": "links"},
                  fields=[link(L("Link", "/")), F("text", "Description", "text", "")])]),
        F("cta", "Button", "link", L("Contact", "/contact")),
        F("show_search", "Search icon", "bool", True), F("show_theme", "Light and dark switch", "bool", True),
        select("layout", "Shape", "floating", ("floating", "Floating bar"), ("bar", "Full-width bar")),
        F("mega_eyebrow", "Panel label", "text", "Companies"),
        F("mega_heading", "Panel heading", "textarea", "Our companies."),
        F("mega_text", "Panel text", "textarea", "", bind="site.1.ecosystem_intro"),
        F("mega_link", "Panel link", "link", L("All companies", "/companies")),
        F("appearance", "Mobile menu: theme label", "text", "Appearance"),
        F("announce", "Announcement bar", "bool", False),
        F("announce_text", "Announcement", "text", "Something new.", when={"announce": True}),
        F("announce_link", "Announcement link", "link", L("Read more", "/news"), when={"announce": True}),
    ]},
    "footer": {"key": "footer", "label": "Footer", "icon": "fa-solid fa-shoe-prints", "template": "global_footer", "fields": [
        F("statement", "Statement", "textarea", "", bind="site.1.footer_statement"),
        F("columns", "Columns", "list", _footer_columns, item="Column", fields=[
            F("heading", "Heading", "text", "Heading"),
            F("links", "Links", "list", [], item="Link", fields=[link(L("Link", "/"))])]),
        F("socials", "Social links", "list", _socials, item="Link", fields=[link(L("Link", "https://", True))]),
        F("email", "Email", "text", "", bind="site.1.contact_email"),
        F("logo", "Small logo", "image", ""),
        F("copyright", "Copyright line", "text", "© {year} {site}"),
        F("wordmark", "Giant wordmark", "text", "{site}", help="Leave blank to remove it."),
        select("bg", "Background", "sunken", ("sunken", "Tinted"), ("inverse", "Dark contrast"), ("none", "Page background")),
    ]},
    "cookies": {"key": "cookies", "label": "Cookie notice", "icon": "fa-solid fa-cookie-bite", "template": "global_cookies", "fields": [
        F("text", "Text", "textarea", "We use a small number of first-party cookies to see how the site is used — no ads, no third-party "
                                      "trackers, IP addresses hashed before they're stored."),
        F("link", "Link", "link", L("Privacy policy", "/privacy")), F("decline", "Decline button", "text", "Necessary only"),
        F("accept", "Accept button", "text", "Accept all"),
    ]},
}

# Wording that is not part of one section. The key is what the page asks for.
STRINGS = [
    ("skip", "Skip link", "Skip to content"),
    ("listen", "Listen button", "Listen to this article"), ("listen.loading", "Listen button, loading", "Loading audio…"),
    ("listen.pause", "Listen button, playing", "Pause"), ("listen.resume", "Listen button, paused", "Resume"),
    ("listen.error", "Listen button, failed", "Couldn't load audio — try again"), ("share", "Share label", "Share"),
    ("read_minutes", "Reading time", "{minutes} min read"),
    ("flagship", "Flagship badge", "Flagship"), ("more_from", "More from this company", "More from {name}"),
    ("status.live", "Product status: live", "Available now"), ("status.beta", "Product status: beta", "In beta"),
    ("status.coming_soon", "Product status: coming soon", "Coming soon"),
    ("date.long", "Date, long (codes: %d day, %B month, %Y year)", "%d %B %Y"), ("date.short", "Date, short", "%d %b %Y"),
    ("date.month", "Date, month only", "%b %Y"), ("date.day", "Date, in the news strip", "%d %b"),
    ("yes", "Yes, for a ticked field", "Yes"), ("no", "No, for an unticked field", "No"),
    ("list.newer", "List: previous page", "Previous"), ("list.older", "List: next page", "Next"),
    ("kind.company", "Search result: company", "Company"), ("kind.research", "Search result: research", "Research"),
    ("kind.news", "Search result: news", "News"), ("kind.careers", "Search result: role", "Careers"),
    ("kind.product", "Search result: product", "Product"),
    ("form.select", "Form: nothing picked yet", "Select…"), ("form.wait", "Form: while sending", "Sending…"),
    ("form.required", "Form: answer missing", "Please answer this."), ("form.email", "Form: wrong email", "Please check this email address."),
    ("form.url", "Form: wrong web address", "Please enter a full address, starting with https://"), ("form.number", "Form: wrong number", "Please check this number."),
    ("form.date", "Form: wrong date or time", "Please check this."), ("form.choice", "Form: unknown choice", "Please pick from the list."),
    ("form.check", "Form: something to correct", "Please check the marked answers."), ("form.many", "Form: too many messages", "Too many messages. Please try again later."),
    ("form.failed", "Form: could not be sent", "This could not be sent. Please reload the page and try again."),
    ("flash.contact_ok", "Contact form sent", "Thank you. Your message has been received."),
    ("flash.contact_missing", "Contact form incomplete", "Please complete your name, email and message."),
    ("flash.apply_ok", "Application sent", "Application received. Thank you."),
    ("flash.apply_missing", "Application incomplete", "Please include your name and email so we can reply."),
]
NEST = ("rich_text", "statement", "gallery", "video", "feature_grid", "steps", "faq", "buttons", "spacer", "html",
        "diagram", "chart", "metrics", "timeline", "form")
for _key in NEST:
    BLOCKS[_key]["nest"] = True


def accepts(parent, kind):
    """Whether a block type may sit in another ("" is the page itself).
    The editor has the same rule in builder.js."""
    spec = BLOCKS.get(kind)
    if not spec:
        return False
    if not parent:
        return not spec.get("inner")
    if not BLOCKS[parent].get("kids"):
        return False
    if parent == "row" or kind == "column":
        return parent == "row" and kind == "column"
    return bool(spec.get("inner") or spec.get("nest"))


def walk(items):
    """Every block in a page, however deep."""
    for item in items or []:
        if isinstance(item, dict):
            yield item
            yield from walk(item.get("blocks"))


def module_of(spec):
    """The feature a section needs switched on, if any."""
    kind = spec.get("manage")
    kind = {"brand": "brands", "product": "products", "paper": "research", "article": "news", "job": "jobs"}.get(spec.get("needs"), kind)
    return modules.TYPES.get(kind)


STRING_DEFAULTS = {key: default for key, _, default in STRINGS}


def _public_field(field):
    out = {k: v for k, v in field.items() if k not in ("default", "fields", "options")}
    default = field.get("default")
    out["default"] = default() if callable(default) else default
    if "fields" in field:
        out["fields"] = [_public_field(f) for f in field["fields"]]
    if "options" in field:
        from app.cms.data import options
        out["options"] = options(field["options"]) if isinstance(field["options"], str) else field["options"]
    return out


def public_schema():
    """The definitions as plain JSON for the editor."""
    def spec(item):
        out = {k: v for k, v in item.items() if k not in ("fields", "template")}
        out["fields"] = [_public_field(f) for f in item["fields"]]
        module = module_of(item)
        out["off"] = bool(module and module not in modules.enabled())
        return out
    return {"blocks": {k: spec(v) for k, v in BLOCKS.items()}, "globals": {k: spec(v) for k, v in GLOBAL_BLOCKS.items()},
            "order": list(BLOCKS), "section": [_public_field(f) for f in SECTION_FIELDS],
            "strings": [{"key": k, "label": label, "default": default} for k, label, default in STRINGS]}
