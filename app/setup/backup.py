"""The whole site in one zip file, and back again.

Each table is a file of JSON lines and each upload is a file of its own, so a
backup does not depend on the database it came from: one made on SQLite can be
restored on PostgreSQL. The secret key and .env are left out."""

import json
import os
import re
import secrets
import zipfile
from datetime import datetime

from sqlalchemy import DateTime, LargeBinary, func, insert, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db

FORMAT = 1
BATCH = 500


class BackupError(ValueError):
    pass


def _tables():
    from app import models  # noqa: F401 — fills db.metadata
    return db.metadata.sorted_tables


def _binary(table):
    return [c for c in table.columns if isinstance(c.type, LargeBinary)]


def _blob_name(table, column, row_id):
    return "files/%s/%s/%d" % (table.name, column.name, row_id)


def file_name():
    from app.models import SiteSetting
    name = re.sub(r"[^a-z0-9]+", "-", SiteSetting.get().site_name.lower()).strip("-")[:40]
    return "%s-%s.zip" % (name or "site", datetime.now().strftime("%Y-%m-%d-%H%M%S"))


# -- saving ------------------------------------------------------------------

def write(target):
    """Write a backup to an open file. Everything is read as it was at one moment."""
    connection = db.engine.connect()
    try:
        if db.engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN")  # Python does not start one for reading
        else:
            connection = connection.execution_options(isolation_level="REPEATABLE READ")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            counts = {table.name: _write_table(connection, archive, table) for table in _tables()}
            archive.writestr("manifest.json", json.dumps({
                "app": "Vex CMS", "format": FORMAT, "tables": counts,
                "created_at": datetime.utcnow().isoformat(timespec="seconds")}, indent=2))
    finally:
        connection.close()


def _write_table(connection, archive, table):
    binary, blobs, count = _binary(table), [], 0
    # Uploads can be large, so rows only say which ones exist.
    columns = [c.isnot(None).label(c.name) if c in binary else c for c in table.columns]
    rows = connection.execute(select(*columns).order_by(table.c.id).execution_options(yield_per=BATCH))
    with archive.open("tables/%s.jsonl" % table.name, "w", force_zip64=True) as out:
        for row in rows.mappings():
            row = {k: v.isoformat() if isinstance(v, datetime) else v for k, v in row.items()}
            for column in binary:
                row[column.name] = bool(row[column.name])
                if row[column.name]:
                    blobs.append((column, row["id"]))
            out.write(json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n")
            count += 1
    for column, row_id in blobs:
        data = connection.execute(select(column).where(table.c.id == row_id)).scalar_one()
        archive.writestr(_blob_name(table, column, row_id), data, zipfile.ZIP_STORED)
    return count


def save(path):
    """Write a backup that only this user can read. Never replaces a file."""
    path = os.path.abspath(path)
    if os.path.exists(path):
        raise BackupError("%s already exists." % path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    partial = "%s.%s.partial" % (path, secrets.token_hex(4))
    try:
        with os.fdopen(os.open(partial, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600), "w+b") as handle:
            write(handle)
        os.rename(partial, path)
    finally:
        if os.path.exists(partial):
            os.remove(partial)
    return path


# -- restoring ---------------------------------------------------------------

def _rows(archive, table):
    with archive.open("tables/%s.jsonl" % table.name) as lines:
        for line in lines:
            yield json.loads(line)


def _check(archive):
    """Read all of it before anything is changed."""
    try:
        manifest = json.loads(archive.read("manifest.json"))
        version, counts = manifest["format"], manifest["tables"]
    except (KeyError, TypeError, ValueError):
        raise BackupError("This is not a Vex CMS backup.")
    tables = {table.name: table for table in _tables()}
    newer = "This backup was made by a newer Vex CMS. Update this one first."
    if version != FORMAT or set(counts) - set(tables):
        raise BackupError(newer)
    damaged = archive.testzip()
    if damaged:
        raise BackupError("This backup is damaged (%s)." % damaged)
    names, owner = set(archive.namelist()), False
    for name, count in counts.items():
        table, seen = tables[name], 0
        if "tables/%s.jsonl" % name not in names:
            raise BackupError("This backup is incomplete (%s)." % name)
        for row in _rows(archive, table):
            seen += 1
            if set(row) - set(table.columns.keys()):
                raise BackupError(newer)
            if any(row.get(c.name) and _blob_name(table, c, row["id"]) not in names for c in _binary(table)):
                raise BackupError("This backup is incomplete (%s)." % name)
            owner = owner or (name == "admin_users" and row["role"] == "super_admin")
        if seen != count:
            raise BackupError("This backup is incomplete (%s)." % name)
    if not owner:
        raise BackupError("This backup has no owner account, so nobody could manage the site.")
    return manifest


def restore(path):
    """Replace everything in the database with a backup, or change nothing."""
    try:
        with zipfile.ZipFile(path) as archive:
            manifest = _check(archive)
            db.session.remove()
            with db.engine.begin() as connection:
                for table in reversed(_tables()):
                    connection.execute(table.delete())
                ids = {}
                for table in _tables():
                    ids[table.name] = set()
                    if table.name in manifest["tables"]:
                        _read_table(connection, archive, table, ids)
                    if table.name == "admin_users":
                        # Or a device signed out since the backup would be let back in.
                        for row_id in ids[table.name]:
                            connection.execute(table.update().where(table.c.id == row_id).values(session_stamp=secrets.token_hex(16)))
                    if connection.dialect.name == "postgresql":
                        # Rows arrive with their ids, so tell the counter where to go on from.
                        connection.execute(text("SELECT setval(pg_get_serial_sequence(:name, 'id'), :top, :used)"), {
                            "name": table.name, "top": max(ids[table.name], default=1), "used": bool(ids[table.name])})
    except (zipfile.BadZipFile, EOFError, UnicodeDecodeError):
        raise BackupError("This file is not a zip file, or it is damaged.")
    except OSError as problem:
        raise BackupError("Could not read the backup: %s" % problem)
    except SQLAlchemyError as problem:
        raise BackupError("The database refused the backup, so nothing was changed: %s" % getattr(problem, "orig", problem))
    return manifest


def _read_table(connection, archive, table, ids):
    binary = _binary(table)
    dates = [c.name for c in table.columns if isinstance(c.type, DateTime)]
    links = [(c, next(iter(c.foreign_keys)).column.table) for c in table.columns if c.foreign_keys]
    batch, parents = [], []
    for row in _rows(archive, table):
        for name in dates:
            if row.get(name):
                row[name] = datetime.fromisoformat(row[name])
        keep = True
        for column, target in links:
            value = row.get(column.name)
            if value is None:
                continue
            if target is table:  # the parent may come later in the file
                parents.append((row["id"], column, value))
                row[column.name] = None
            elif value not in ids[target.name]:
                # SQLite lets a row point at something deleted; PostgreSQL does not.
                row[column.name] = None
                keep = keep and column.nullable
        if not keep:
            continue
        ids[table.name].add(row["id"])
        has_file = False
        for column in binary:
            if column.name in row:
                has_file = has_file or row[column.name]
                row[column.name] = archive.read(_blob_name(table, column, row["id"])) if row[column.name] else None
        batch.append(row)
        if has_file or len(batch) >= BATCH:
            connection.execute(insert(table), batch)
            batch = []
    if batch:
        connection.execute(insert(table), batch)
    for row_id, column, value in parents:
        if value in ids[table.name]:
            connection.execute(table.update().where(table.c.id == row_id).values({column: value}))


def is_empty():
    return not db.session.execute(select(func.count()).select_from(db.metadata.tables["admin_users"])).scalar()
