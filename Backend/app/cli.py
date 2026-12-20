"""Local administration. Run from Backend: python -m app.cli --help."""

import argparse
from getpass import getpass
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import Text, column, select, table
from sqlalchemy.orm import Session
from app.auth.schemas import Register
from app.auth.services import hasher
from app.auth.repositories import add_account
from app.bookings.repositories import expire_holds
from app.catalog.models import (
    Feature,
    Hotel,
    HotelFeature,
    Room,
    RoomCategory,
    RoomFeature,
    Tariff,
)
from app.core.config import settings
from app.core.db import build_engine

ROOT = Path(__file__).resolve().parents[1]


def migrate(connection=None):
    """Alembic upgrade, with verified adoption of the previous migration journal."""
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["adopt_legacy"] = True
    if connection is not None:
        config.attributes["connection"] = connection
    command.upgrade(config, "head")


def grant_app(connection, role):
    roles = table("pg_roles", column("rolname", Text))
    if not connection.scalar(select(roles.c.rolname).where(roles.c.rolname == role)):
        raise RuntimeError(
            "Create a dedicated LOGIN first; this command never creates or prints passwords."
        )
    ident = connection.dialect.identifier_preparer.quote_identifier(role)
    connection.exec_driver_sql(f"GRANT USAGE ON SCHEMA hotel TO {ident}")
    readable = [
        "accounts",
        "clients",
        "hotels",
        "staff_hotels",
        "room_categories",
        "rooms",
        "tariffs",
        "features",
        "hotel_features",
        "room_features",
        "media",
        "landmarks",
        "comparison_rules",
        "bookings",
        "room_closures",
        "room_occupancies",
        "outbox",
        "audit_events",
        "backup_runs",
        "auth_sessions",
        "auth_rate_limits",
        "payments",
        "payment_events",
        "refunds",
    ]
    writable = [
        "accounts",
        "clients",
        "hotels",
        "staff_hotels",
        "room_categories",
        "rooms",
        "tariffs",
        "features",
        "hotel_features",
        "room_features",
        "media",
        "landmarks",
        "comparison_rules",
        "auth_sessions",
        "auth_rate_limits",
        "backup_runs",
    ]
    for name in readable:
        connection.exec_driver_sql(f"GRANT SELECT ON hotel.{name} TO {ident}")
    for name in writable:
        connection.exec_driver_sql(f"GRANT INSERT,UPDATE ON hotel.{name} TO {ident}")
    connection.exec_driver_sql(
        f"GRANT DELETE ON hotel.auth_sessions,hotel.auth_rate_limits,hotel.staff_hotels,hotel.media TO {ident}"
    )
    connection.exec_driver_sql(f"GRANT INSERT ON hotel.audit_events TO {ident}")
    connection.exec_driver_sql(f"GRANT UPDATE ON hotel.outbox TO {ident}")
    connection.exec_driver_sql(
        f"GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA hotel TO {ident}"
    )
    functions = [
        "actor_role(bigint)",
        "can_manage(bigint,bigint)",
        "can_read_booking(bigint,bigint)",
        "create_booking(bigint,bigint,bigint,bigint,date,date,integer,text,uuid,numeric,text)",
        "find_offers(date,date,integer)",
        "quote_price(bigint,date,date)",
        "cancel_booking(bigint,bigint)",
        "add_closure(bigint,bigint,date,date,text)",
        "cancel_closure(bigint,bigint)",
        "set_stay_status(bigint,bigint,text)",
        "archive_client(bigint,bigint)",
        "my_bookings(bigint)",
        "hotel_bookings(bigint,bigint)",
        "occupancy_report(bigint,bigint,date,date)",
        "expire_holds()",
        "start_payment(bigint,bigint,uuid,boolean,text)",
        "apply_payment(bigint,text,text,text,timestamp with time zone)",
        "claim_payment(bigint)",
        "claim_refund(bigint)",
        "processing_error(text,bigint,text,boolean)",
        "pause_processing(text,bigint)",
        "apply_refund(bigint,text,text,timestamp with time zone)",
    ]
    for function in functions:
        connection.exec_driver_sql(
            f"GRANT EXECUTE ON FUNCTION hotel.{function} TO {ident}"
        )


def seed_demo(session: Session):
    if session.scalar(select(Hotel.id).limit(1)):
        raise RuntimeError("Demo seed requires an empty catalog")
    categories = {c.code: c.id for c in session.scalars(select(RoomCategory))}
    features = {f.code: f.id for f in session.scalars(select(Feature))}
    names = [
        "Приморская",
        "У Чеховской",
        "Старый город",
        "Маяк",
        "Петровская",
        "Южный двор",
    ]
    prices = [3200, 2800, 3600, 4200, 3000, 2600]
    coords = [
        (47.207, 38.938),
        (47.214, 38.919),
        (47.211, 38.928),
        (47.203, 38.945),
        (47.215, 38.924),
        (47.228, 38.912),
    ]
    for i, name in enumerate(names):
        hotel = Hotel(
            name=name,
            address=f"Таганрог, учебный адрес {i + 1}",
            description="Вымышленная гостиница для учебной демонстрации.",
            latitude=coords[i][0],
            longitude=coords[i][1],
            email=f"hotel{i + 1}@example.com",
        )
        session.add(hotel)
        session.flush()
        session.add(
            HotelFeature(
                hotel_id=hotel.id,
                feature_id=features["parking"],
                bool_value=[True, None, False, True, False, True][i],
            )
        )
        for number, category, capacity, price in [
            ("101", "standard", 2, prices[i]),
            ("102", "family", 4, prices[i] + 1600),
        ]:
            room = Room(
                hotel_id=hotel.id,
                category_id=categories[category],
                number=number,
                capacity=capacity,
            )
            session.add(room)
            session.flush()
            session.add(
                Tariff(
                    room_id=room.id,
                    name="Гибкий",
                    nightly_price=price,
                    meal_plan="С завтраком" if capacity == 4 else "Без питания",
                    terms="Полная предоплата; бесплатная отмена за 24 часа до дня заезда",
                    cancel_hours=24,
                )
            )
            session.add(
                RoomFeature(
                    room_id=room.id,
                    feature_id=features["area"],
                    number_value=32 if capacity == 4 else 20,
                )
            )
    session.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    grant = commands.add_parser("grant-app")
    grant.add_argument("--role", required=True)
    create = commands.add_parser("create-admin")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--phone", required=True)
    commands.add_parser("seed-demo")
    commands.add_parser("expire-holds")
    args = parser.parse_args()
    if args.command == "migrate":
        migrate()
        return
    url = (
        settings().database_url
        if args.command == "expire-holds"
        else (settings().migration_database_url or settings().database_url)
    )
    engine = build_engine(url)
    try:
        if args.command == "grant-app":
            with engine.begin() as connection:
                grant_app(connection, args.role)
            return
        with Session(engine, expire_on_commit=False) as session, session.begin():
            if args.command == "create-admin":
                password = getpass("Admin password (at least 8 characters): ")
                if password != getpass("Repeat password: "):
                    raise RuntimeError("Passwords do not match")
                data = Register(
                    email=args.email,
                    name=args.name,
                    phone=args.phone,
                    password=password,
                )
                aid = add_account(session, data, hasher.hash(data.password), "admin")
                print(f"Administrator created: {aid}")
            elif args.command == "seed-demo":
                seed_demo(session)
            elif args.command == "expire-holds":
                print(expire_holds(session))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
