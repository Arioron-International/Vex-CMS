"""What each page is made of until someone rearranges it."""

from app.cms.blocks import BLOCKS, L, walk

# key -> (name in the editor, group, address used for editing)
PAGES = {
    "home": ("Home", "Pages", "/"), "brands": ("Companies", "Pages", "/companies"), "products": ("Products", "Pages", "/products"),
    "research": ("Research", "Pages", "/research"), "news": ("News", "Pages", "/news"), "company": ("About", "Pages", "/about"),
    "careers": ("Careers", "Pages", "/careers"), "contact": ("Contact", "Pages", "/contact"), "search": ("Search", "Pages", "/search"),
    "privacy": ("Privacy", "Pages", "/privacy"), "terms": ("Terms", "Pages", "/terms"),
    "brand_detail": ("Company page", "Templates", "brands"), "product_detail": ("Product page", "Templates", "products"),
    "research_detail": ("Research paper", "Templates", "research"), "news_article": ("News article", "Templates", "news"),
    "job_detail": ("Job page", "Templates", "jobs"),
    "404": ("Page not found", "Messages", "/_message/404"), "403": ("Not permitted", "Messages", "/_message/403"),
    "500": ("Something went wrong", "Messages", "/_message/500"),
}

PRIVACY = """This page explains what {site} collects when you visit this site, and what we do with it. It is deliberately short, because we collect very little.

## What we collect

This site counts its own visits. Out of the box there is no advertising network and no third-party tracker. For each page view we record the path, the referring page, your device type, browser and operating system, and, where it is set up, an approximate country looked up on our own server.

Your IP address is hashed before it is written to our database. We never store it in a readable form.

## Cookies

We ask before we set anything. If you accept cookies from the banner shown on your first visit, we set two first-party cookies: one identifies your browser so we can tell a returning visitor from a new one, and the other groups your page views into a single session. If you choose "Necessary only," neither is set and no visit is recorded. Either way, nothing is shared with anyone, and nothing is used for advertising. Your theme preference is stored locally in your browser and never sent to us regardless of your cookie choice.

## Information you send us

If you use the contact form or apply for a role, we store what you send so we can reply. We do not sell it or pass it to third parties.

## Your rights

You can ask what we hold about you, ask us to correct it, or ask us to delete it. Write to [{email}](mailto:{email}) and a person will answer."""

TERMS = """By using this site you agree to use it lawfully and not to attempt to disrupt it or gain unauthorised access to it.

## Content

The content of this site belongs to {site} unless stated otherwise. You may quote and link to it with attribution.

## No warranty

The content here is provided as it is, for general information.

## Contact

Questions about these terms go to [{email}](mailto:{email})."""

HIRING = [("Application", "Send us your details."), ("Conversation", "A short call about you and the role."), ("Decision", "We tell you either way.")]
rows = lambda pairs: [{"title": t, "body": x} for t, x in pairs]
buttons = lambda *items: [{"link": dict(L(t, u), look="solid" if i == 0 else "quiet")} for i, (t, u) in enumerate(items)]


def B(kind, section=None, **props):
    return {"type": kind, "props": props, "section": section or {}}


def bound(ref):
    """A field that shares its text with Site settings."""
    return {"$bind": ref}


CONTACT_CTA = lambda: B("cta", text="Have a question?", size="title")
FEATURES = [("First", "Say what makes this worth someone's time."), ("Second", "One idea in each, in plain words."), ("Third", "Three is usually enough.")]

LAYOUTS = {
    "home": lambda: [
        B("hero", eyebrow="", heading="Welcome to {site}.", intro="Say in one or two sentences what this site is for."),
        B("feature_grid", {"bg": "sunken"}, eyebrow="", heading="What you will find here.", items=rows(FEATURES)),
        B("news_latest"), CONTACT_CTA(),
    ],
    "brands": lambda: [B("page_hero", eyebrow="", heading="Companies"), B("brands_list")],
    "products": lambda: [B("page_hero", {"motif": "5"}, eyebrow="", heading="Products"), B("products_list")],
    "research": lambda: [B("page_hero", {"motif": "2"}, eyebrow="", heading="Research"), B("research_list")],
    "news": lambda: [B("page_hero", {"motif": "3"}, eyebrow="", heading="News"), B("news_list")],
    "company": lambda: [
        B("page_hero", {"motif": "4"}, eyebrow="", heading="About {site}"),
        B("text_split", {"pad_top": "m", "pad_bottom": "m"}, eyebrow="", heading="Our story.", body="Say who you are, how it started and what you care about."),
        B("timeline"), B("leadership", eyebrow="", heading="The team."), CONTACT_CTA(),
    ],
    "careers": lambda: [
        B("page_hero", {"motif": "5"}, eyebrow="", heading="Careers"), B("jobs_list"),
        B("steps", {"bg": "sunken"}, eyebrow="", heading="How we hire.", items=rows(HIRING)),
    ],
    "contact": lambda: [B("page_hero", {"motif": "0"}, eyebrow="", heading="Contact"), B("contact_form")],
    "search": lambda: [B("search")],
    "privacy": lambda: [B("page_hero", {"motif": "2", "pad_bottom": "s"}, eyebrow="Legal", heading="Privacy", size="title"), B("rich_text", content=PRIVACY)],
    "terms": lambda: [B("page_hero", {"motif": "3", "pad_bottom": "s"}, eyebrow="Legal", heading="Terms of use", size="title"), B("rich_text", content=TERMS)],
    "brand_detail": lambda: [
        B("brand_hero"), B("brand_identity"), B("record_gallery"), B("brand_statement", {"motif": "2"}),
        B("brand_overview", {"motif": "3", "motif_pos": "bl"}), B("products_latest", scope="company", head_size="heading"),
        B("research_latest", eyebrow="", heading="Research", scope="company", head_size="heading", featured=False),
        B("news_latest", eyebrow="", heading="Latest", scope="company", head_size="heading", layout="grid", count=3, link=L()),
        B("jobs_latest", {"bg": "sunken"}, eyebrow="", scope="company", head_size="heading", note="Positions within {name}.", count=3, link=L()),
        B("brand_index", eyebrow="", heading="Other companies", note="", scope="others", head_size="heading", compact=True, preview=False),
    ],
    "product_detail": lambda: [
        B("product_hero"), B("product_media"), B("product_summary"), B("record_gallery"), B("product_features"), B("product_body"),
        B("products_latest", {"bg": "sunken"}, heading="More from {company}", scope="others", head_size="heading", layout="index", link=L()),
    ],
    "research_detail": lambda: [
        B("paper_hero"), B("paper_body"),
        B("research_latest", {"bg": "sunken"}, eyebrow="", heading="Related research", head_size="heading", featured=False, scope="others", link=L()),
    ],
    "news_article": lambda: [B("article_hero", {"pad_bottom": "s"}), B("article_media"), B("article_body"), B("article_nav")],
    "job_detail": lambda: [
        B("job_hero"), B("job_body"),
        B("jobs_latest", {"bg": "sunken"}, eyebrow="", heading="Other open roles", head_size="heading", note="", count=3, scope="others", link=L()),
    ],
    "404": lambda: [B("page_hero", {"motif": "5", "pad_bottom": "xl"}, eyebrow="404", heading="This page is not here.", size="display",
                      note="The address may be mistyped, or the page may have moved. These are the places worth trying.",
                      buttons=buttons(("Home", "/"), ("Search", "/search")))],
    "403": lambda: [B("page_hero", {"motif": "4", "pad_bottom": "xl"}, eyebrow="403", heading="You do not have access to this.", size="display",
                      note="If you believe you should have access, ask an administrator to check your role.",
                      buttons=buttons(("Home", "/"), ("Search", "/search")))],
    "500": lambda: [B("page_hero", {"motif": "1", "pad_bottom": "xl"}, eyebrow="500", heading="Something broke on our side.", size="display",
                      note="The error has been recorded. If it keeps happening, tell us what you were doing and we will look at it directly.",
                      buttons=buttons(("Home", "/"), ("Report it", "mailto:{email}")))],
}
META = {
    "brands": ("Companies", ""), "products": ("Products", ""), "research": ("Research", ""), "news": ("News", ""), "company": ("About", ""),
    "careers": ("Careers", ""), "contact": ("Contact", ""),
    "privacy": ("Privacy", ""), "terms": ("Terms", ""), "404": ("Page not found", ""), "403": ("Not permitted", ""),
    "500": ("Something went wrong", ""),
}

# Starting points offered when a new page is created.
STARTERS = {
    "standard": ("Standard page", lambda t: [B("page_hero", eyebrow="", heading=t, note="A short introduction."), B("text_split"), B("feature_grid"), B("cta")]),
    "article": ("Text page", lambda t: [B("page_hero", {"pad_bottom": "s"}, eyebrow="", heading=t, size="title"), B("rich_text")]),
    "landing": ("Landing page", lambda t: [B("hero", heading=t, eyebrow="", intro="A short introduction."), B("clients"), B("feature_grid", look="cards"),
                                           B("metrics"), B("faq"), B("cta")]),
    "blank": ("Empty page", lambda t: [B("page_hero", eyebrow="", heading=t)]),
}


def of_type(key):
    """(content type, is the item page) for a page that belongs to a type made
    in the dashboard: "x_events" and "x_events_detail"."""
    from app.admin.registry import all_types
    name, detail = (key[:-7], True) if key.endswith("_detail") else (key, False)
    found = all_types().get(name) if key.startswith("x_") else None
    return (found, detail) if found and found.custom and found.custom.has_pages else None


def inside(kind, *kids, **props):
    return {"type": kind, "props": props, "styles": {}, "blocks": list(kids)}


def item(kind, **props):
    return {"type": kind, "props": props, "styles": {}}


def free(section, *kids, **props):
    return dict(inside("free", *kids, **props), section=section)


def type_layout(content_type, detail):
    """Ordinary free layouts made from the type's fields: a starting point,
    every part of which can be moved, changed or removed in the editor."""
    fields = [f for f in content_type.fields if f.name.startswith("f_")]
    first = lambda *kinds: next((f.name for f in fields if f.kind in kinds), None)
    image, dated, words = first("image"), first("date", "moment"), first("textarea")
    if not detail:
        card = [item("el_field", field=image, link=True)] if image else []
        card += [item("el_field", field=dated, look="label")] if dated else []
        card += [item("el_field", field="title", look="subhead", level="h2", link=True)]
        card += [item("el_field", field=words, look="small", trim=140)] if words else []
        return [B("page_hero", eyebrow="", heading=content_type.plural, note=content_type.description),
                free({"pad_top": "s"}, inside("repeat", *card, source=content_type.key, columns=3 if image else 2, count=24, paging=True,
                                              empty="Nothing here yet."))]
    top = [item("el_field", field=dated, look="label")] if dated else []
    top += [item("el_field", field="title", look="title", level="h1")]
    top += [item("el_field", field=words, look="large")] if words else []
    out = [free({"pad_top": "page", "pad_bottom": "s"}, *top, gap=22)]
    if image:
        out.append(free({"pad_top": "none", "pad_bottom": "s"}, item("el_field", field=image)))
    main = [item("el_field", field=f.name) for f in fields if f.kind in ("richtext", "gallery") or (f.kind in ("textarea", "image") and f.name not in (words, image))]
    facts = inside("column", item("el_details"), share=1)
    out.append(free({"pad_top": "s"}, inside("row", inside("column", *main, share=2, gap=30), facts, gap=60) if main else item("el_details")))
    out.append(free({"bg": "sunken", "pad_top": "m", "pad_bottom": "m"}, item("el_heading", text="More " + content_type.plural.lower(), size="heading"),
                    inside("repeat", item("el_field", field="title", look="subhead", level="h3", link=True), *([item("el_field", field=dated, look="small")] if dated else []),
                           source=content_type.key, scope="others", count=3, columns=3)))
    return out


def with_ids(blocks):
    """Stable ids, so styles and links to a default section keep working."""
    seen = {}
    for item in walk(blocks):
        kind = item["type"]
        seen[kind] = seen.get(kind, 0) + 1
        item["id"] = "%s-%d" % (kind.replace("_", "-"), seen[kind])
        assert kind in BLOCKS, kind
    return blocks


def default_page(key):
    if key[:1] == "p" and key[1:].isdigit():
        # A page made in the content list, not opened in the editor yet.
        from app.extensions import db
        from app.models import Page
        page = db.session.get(Page, int(key[1:]))
        return {"meta": {}, "blocks": with_ids([B("page_hero", eyebrow="", heading=page.title if page else "",
                                                  note=(page.summary if page else "") or "")])}
    if of_type(key):
        content_type, detail = of_type(key)
        return {"meta": {} if detail else {"title": content_type.plural, "description": content_type.description},
                "blocks": with_ids(type_layout(content_type, detail))}
    blocks = with_ids(LAYOUTS[key]()) if key in LAYOUTS else []
    title, description = META.get(key, ("", ""))
    return {"meta": {"title": title, "description": description}, "blocks": blocks}


def starter(name, title):
    return {"meta": {}, "blocks": with_ids(STARTERS.get(name, STARTERS["standard"])[1](title))}
