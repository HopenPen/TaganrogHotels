import random
import time
from typing import Callable, TypeVar
from fastapi import HTTPException
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker
from app.core.config import settings
from app.core.model_registry import Base

T = TypeVar("T")


def database_url(value: str | URL) -> URL:
    url = make_url(value)
    if url.get_backend_name() != "postgresql":
        raise ValueError("This application requires PostgreSQL")
    return url.set(drivername="postgresql+psycopg")


def build_engine(url: str | URL, **kwargs):
    return create_engine(
        database_url(url),
        isolation_level="SERIALIZABLE",
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=7,
        pool_timeout=10,
        connect_args={"connect_timeout": 10},
        hide_parameters=True,
        **kwargs,
    )


engine = build_engine(settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def set_actor(session: Session, actor_id: int | None):
    session.execute(
        select(
            func.set_config("hotel.actor_id", str(actor_id) if actor_id else "", True)
        )
    )


def run(operation: Callable[[Session], T], actor_id: int | None = None) -> T:
    """A fresh Session and complete transaction (including commit) on every retry."""
    for attempt in range(3):
        try:
            with SessionLocal.begin() as session:
                set_actor(session, actor_id)
                return operation(session)
        except DBAPIError as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code in ("40001", "40P01"):
                if attempt == 2:
                    raise HTTPException(
                        409,
                        "Данные изменились одновременно. Повторите запрос с тем же requestId",
                    ) from None
                time.sleep(0.03 * (attempt + 1) + random.random() * 0.03)
                continue
            messages = {
                "23P01": (409, "Номер занят на выбранные даты"),
                "23505": (409, "Запись с такими данными уже существует"),
                "42501": (403, "Недостаточно прав"),
                "P0002": (404, "Запись не найдена или больше недоступна"),
            }
            if code in messages:
                status, detail = messages[code]
                raise HTTPException(status, detail) from None
            if code in ("23514", "22023", "P0001"):
                raise HTTPException(
                    409 if code == "P0001" else 422, exc.orig.diag.message_primary
                ) from None
            raise


def one(session, statement):
    row = session.execute(statement).mappings().first()
    if row is None:
        raise HTTPException(404, "Запись не найдена")
    return dict(row)


def rows(session, statement):
    return [dict(row) for row in session.execute(statement).mappings()]


def model_one(session, statement):
    model = session.scalars(statement).first()
    if model is None:
        raise HTTPException(404, "Запись не найдена")
    return model


def as_dict(model: Base):
    """Loaded table columns only; never lazy-load relationships during serialization."""
    return {
        attribute.columns[0].name: getattr(model, attribute.key)
        for attribute in inspect(type(model)).column_attrs
    }
