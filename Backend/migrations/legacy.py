"""Verified import of the journal used before Alembic; no application data is rewritten."""

import hashlib
from pathlib import Path

from alembic import context, op
from alembic.script import ScriptDirectory
from sqlalchemy import MetaData, Table, inspect, select

ROOT = Path(__file__).resolve().parent
LEGACY = (
    (
        "0001",
        "001_schema.sql",
        "45b2521ef40184bc5ca445627bc060b7a09e27dbc272e4956b048b8364e1a47f",
    ),
    (
        "0002",
        "002_booking_logic.sql",
        "007acbf1d3aafa38dc30b57ccd0fbc47d2b88ebd5e732da8902ea7516f6aaa7f",
    ),
    (
        "0003",
        "003_reports.sql",
        "6703d6df5bf3668eb3a93f446e9639a1450773503020b45c24283da86733d1ba",
    ),
    (
        "0004",
        "004_application.sql",
        "34dd5d39152d9346e86997f1d49117b876ed97bf7535e50beca9a41ccdd9d141",
    ),
    (
        "0005",
        "005_reference_data.sql",
        "769982bef4bd4dcdde30f24f5c8bf917aba0a9176bb17ff4f0bb55bc750a2c52",
    ),
    (
        "0006",
        "006_notification_delivery.sql",
        "80c85f477ec73beb17011c762287e2bb38d5fe8761b80b6d7db14e09ff8ada3a",
    ),
    (
        "0007",
        "007_login_limits.sql",
        "8b493958f967a072ed49df3740e848430d7a69586eb3b551206d4816736ea344",
    ),
)


def sql_source(name):
    path = ROOT / name
    expected = next(
        (checksum for _, filename, checksum in LEGACY if filename == name), None
    )
    if expected and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError(f"Historical migration was modified: {name}")
    return path.read_text(encoding="utf8")


def execute_sql(sql):
    if context.is_offline_mode():
        # Emit raw SQL: text() would interpret JSON fragments such as :2 as binds.
        context.static_output(sql.strip().rstrip(";") + ";")
    else:
        # Keep PostgreSQL function bodies intact; do not split on semicolons.
        op.get_bind().exec_driver_sql(sql, execution_options={"no_parameters": True})
        op.get_bind().exec_driver_sql("SET search_path TO public")


def apply_sql(name):
    execute_sql(sql_source(name))


def legacy_downgrade():
    raise RuntimeError(
        "Revisions 0001–0007 import the historical schema and are not reversible. "
        "Restore a database backup to return to a version before that baseline."
    )


def adopt_legacy(connection, config):
    inspector = inspect(connection)
    if inspector.has_table("alembic_version", schema="public"):
        versions = (
            connection.exec_driver_sql("SELECT version_num FROM public.alembic_version")
            .scalars()
            .all()
        )
        if versions:
            return
    if not inspector.has_schema("hotel"):
        return
    if not inspector.has_table("th_schema_migrations", schema="public"):
        raise RuntimeError(
            "Schema hotel exists without a recognized migration history; refusing to adopt it."
        )
    enabled = (
        config.attributes.get("adopt_legacy")
        or context.get_x_argument(as_dictionary=True).get("adopt_legacy") == "true"
    )
    if not enabled:
        raise RuntimeError(
            "For the initial transition run python -m app.cli migrate, or alembic -x adopt_legacy=true upgrade head."
        )
    journal = Table(
        "th_schema_migrations", MetaData(), schema="public", autoload_with=connection
    )
    applied = dict(
        connection.execute(select(journal.c.version, journal.c.checksum)).tuples().all()
    )
    names = [name for _, name, _ in LEGACY]
    if not applied or set(applied) != set(names[: len(applied)]):
        raise RuntimeError(
            "The legacy migration journal is not a recognized contiguous prefix."
        )
    for _, name, checksum in LEGACY[: len(applied)]:
        sql_source(name)
        if applied[name] != checksum:
            raise RuntimeError(f"Legacy checksum mismatch: {name}")
    context.get_context().stamp(
        ScriptDirectory.from_config(config), LEGACY[len(applied) - 1][0]
    )
