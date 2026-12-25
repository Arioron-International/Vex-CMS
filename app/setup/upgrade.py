"""Additive schema sync.

`db.create_all()` creates missing tables but never alters existing ones. This
adds any column present on a model but missing in the database. It only ever
adds: nothing is dropped or rewritten."""

from sqlalchemy import inspect, text

from app.extensions import db

TYPE_SQL = {
    "VARCHAR": "VARCHAR",
    "TEXT": "TEXT",
    "INTEGER": "INTEGER",
    "BOOLEAN": "BOOLEAN",
    "DATETIME": "TIMESTAMP WITHOUT TIME ZONE",
    "FLOAT": "DOUBLE PRECISION",
    "JSON": "JSONB",
    "JSONB": "JSONB",
    "BLOB": "BYTEA",
}


def column_sql(column):
    compiled = str(column.type)
    base = compiled.split("(")[0].upper()
    sql_type = TYPE_SQL.get(base)
    if sql_type == "VARCHAR" and "(" in compiled:
        sql_type = compiled  # keep the declared length
    if not sql_type:
        sql_type = compiled
    return sql_type


def upgrade():
    from app import create_app
    from config import Config

    class UpgradeConfig(Config):
        SKIP_BOOTSTRAP = True

    app, added = create_app(UpgradeConfig), []
    with app.app_context():
        db.create_all()
        inspector = inspect(db.engine)
        for table in db.metadata.sorted_tables:
            present = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in present:
                    with db.engine.begin() as connection:
                        connection.execute(text('ALTER TABLE "%s" ADD COLUMN "%s" %s' % (table.name, column.name, column_sql(column))))
                    added.append("%s.%s" % (table.name, column.name))
    return added
