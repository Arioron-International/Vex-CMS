from app.cms import store


def inject_site_settings():
    """Site-wide data available to every template. Lists of content come from
    `data` (app/cms/data.py), which only queries what a page actually uses."""
    return {"site": store.site()}
