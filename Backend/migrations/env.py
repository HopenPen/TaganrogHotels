from logging.config import fileConfig
import sys

from alembic import context
from sqlalchemy import create_engine, pool, text

from app.core.config import settings
from app.core.db import database_url
from app.core.model_registry import Base
from migrations.legacy import adopt_legacy

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def include_name(name, kind, parent_names):
    if kind == "schema":
        return name in (None, "hotel")
    if kind == "table":
        # Never autogenerate deletion of other applications' or legacy journal tables.
        return parent_names.get("schema_name") == "hotel"
    return True


def configure(**kwargs):
    context.configure(
        target_metadata=Base.metadata,
        include_schemas=True,
        include_name=include_name,
        compare_type=True,
        version_table_schema="public",
        **kwargs,
    )


def migrate(connection):
    configure(connection=connection)
    with context.begin_transaction():
        connection.execute(text("SELECT pg_advisory_xact_lock(710233)"))
        adopt_legacy(connection, config)
        context.run_migrations()


if context.is_offline_mode():
    # PostgreSQL payloads contain Unicode labels; Windows redirection must stay UTF-8.
    if config.output_buffer is None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    configure(
        dialect_name="postgresql",
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    supplied = config.attributes.get("connection")
    if supplied is not None:
        migrate(supplied)
    else:
        cfg = settings()
        engine = create_engine(
            database_url(cfg.migration_database_url or cfg.database_url),
            poolclass=pool.NullPool,
            hide_parameters=True,
            connect_args={"connect_timeout": 10},
        )
        try:
            with engine.connect() as connection:
                migrate(connection)
        finally:
            engine.dispose()
