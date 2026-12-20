import logging
import math
import os
from pathlib import Path
import subprocess
import time
from uuid import uuid4
from fastapi import HTTPException
from app.backups import repositories as repo
from app.core.config import settings
from app.core.db import build_engine, database_url, run

log = logging.getLogger(__name__)


def command(program, url, *args):
    binary = Path(settings().pg_bin) / program
    if os.name == "nt":
        binary = binary.with_suffix(".exe")
    connection_url = database_url(url)
    params = {
        "host": connection_url.host,
        "port": connection_url.port,
        "dbname": connection_url.database,
        "user": connection_url.username,
        "password": connection_url.password,
        **connection_url.query,
    }
    env = os.environ.copy()
    for key in [
        "PGHOST",
        "PGPORT",
        "PGDATABASE",
        "PGUSER",
        "PGPASSWORD",
        "PGSERVICE",
        "PGOPTIONS",
    ]:
        env.pop(key, None)
    for source, target in [
        ("host", "PGHOST"),
        ("port", "PGPORT"),
        ("dbname", "PGDATABASE"),
        ("user", "PGUSER"),
        ("password", "PGPASSWORD"),
        ("sslmode", "PGSSLMODE"),
    ]:
        if params.get(source) is not None:
            env[target] = str(params[source])
    # Password is passed only through the child environment, never through argv or logs.
    subprocess.run(
        [str(binary), "--no-password", *args],
        env=env,
        check=True,
        capture_output=True,
        timeout=3600,
    )


def start(actor):
    config = settings()
    if not config.backup_directory or not config.backup_database_url:
        raise HTTPException(
            503, "Для копирования настройте BACKUP_DIRECTORY и BACKUP_DATABASE_URL"
        )
    directory = Path(config.backup_directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"taganrog-{uuid4().hex}.dump"

    def operation(c):
        record = repo.create(c, path)
        repo.audit(c, actor, record.id, "BACKUP_STARTED")
        return record

    return run(operation, actor.id)


def execute(backup_id):
    backup = run(lambda c: repo.get(c, backup_id))
    try:
        command(
            "pg_dump",
            settings().backup_database_url,
            "--format=custom",
            "--file",
            backup.storage_key,
        )
        if Path(backup.storage_key).stat().st_size == 0:
            raise RuntimeError("Empty backup")
    except Exception as exc:
        log.warning(
            "Backup failed: backup_id=%s error=%s", backup_id, type(exc).__name__
        )
        run(lambda c: repo.finish(c, backup_id, False))
        return
    run(lambda c: repo.finish(c, backup_id, True))


def check_request(actor, backup_id):
    config = settings()
    if not config.restore_check_database_url:
        raise HTTPException(
            503, "Для проверки настройте RESTORE_CHECK_DATABASE_URL с правом CREATEDB"
        )
    record = run(lambda c: repo.get(c, backup_id))
    if record.status != "succeeded":
        raise HTTPException(409, "Проверить можно только завершённую копию")
    if not config.backup_directory or not Path(
        record.storage_key
    ).resolve().is_relative_to(Path(config.backup_directory).resolve()):
        raise HTTPException(409, "Копия находится вне настроенного каталога")
    run(lambda c: repo.audit(c, actor, backup_id, "RESTORE_CHECK_STARTED"), actor.id)
    run(lambda c: repo.reset_check(c, backup_id), actor.id)
    return record


def verify(backup_id, actor):
    record = run(lambda session: repo.get(session, backup_id))
    maintenance = build_engine(settings().restore_check_database_url)
    target = "th_restore_" + uuid4().hex
    quoted = maintenance.dialect.identifier_preparer.quote_identifier(target)
    created = False
    target_engine = None
    started = time.monotonic()
    try:
        with maintenance.connect().execution_options(
            isolation_level="AUTOCOMMIT"
        ) as connection:
            connection.exec_driver_sql(f"CREATE DATABASE {quoted} TEMPLATE template0")
            created = True
        target_url = database_url(settings().restore_check_database_url).set(
            database=target
        )
        command(
            "pg_restore",
            target_url,
            "--exit-on-error",
            "--no-owner",
            "--no-acl",
            "--dbname",
            target,
            record.storage_key,
        )
        target_engine = build_engine(target_url)
        with target_engine.connect() as connection:
            repo.validate_restored(connection)
        run(
            lambda session: repo.verified(
                session, backup_id, math.ceil(time.monotonic() - started)
            )
        )
        run(
            lambda session: repo.audit(
                session, actor, backup_id, "RESTORE_CHECK_SUCCEEDED"
            ),
            actor.id,
        )
    except Exception as exc:
        log.warning(
            "Restore verification failed: backup_id=%s error=%s",
            backup_id,
            type(exc).__name__,
        )
        run(
            lambda session: repo.audit(
                session, actor, backup_id, "RESTORE_CHECK_FAILED"
            ),
            actor.id,
        )
    finally:
        if target_engine is not None:
            target_engine.dispose()
        if created:
            # Only the fresh database created by this operation can be removed here.
            with maintenance.connect().execution_options(
                isolation_level="AUTOCOMMIT"
            ) as connection:
                connection.exec_driver_sql(f"DROP DATABASE {quoted}")
        maintenance.dispose()
