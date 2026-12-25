import os
import threading

_reader = None
_reader_lock = threading.Lock()
_tried_load = False


def _load_reader(app):
    global _reader, _tried_load
    if _tried_load:
        return _reader
    with _reader_lock:
        if _tried_load:
            return _reader
        _tried_load = True
        db_path = app.config.get("GEOIP_DB_PATH")
        if db_path and os.path.exists(db_path):
            try:
                import geoip2.database
                _reader = geoip2.database.Reader(db_path)
            except Exception:
                _reader = None
        return _reader


def lookup(app, ip_address):
    """Return (country, city) for an IP, or ('', '') if unavailable.

    Uses a local MaxMind GeoLite2 database (no data leaves the server).
    If the database file isn't present, geo data is simply left blank
    rather than calling out to a third-party API.
    """
    if not ip_address or ip_address in ("127.0.0.1", "::1", "localhost"):
        return "", ""

    reader = _load_reader(app)
    if not reader:
        return "", ""

    try:
        result = reader.city(ip_address)
        country = result.country.name or ""
        city = result.city.name or ""
        return country, city
    except Exception:
        return "", ""
