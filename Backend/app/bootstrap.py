"""One-shot Docker initialization, run as the schema owner before the API starts."""

import os

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.repositories import add_account
from app.auth.schemas import Register
from app.auth.services import hasher
from app.catalog.models import Hotel
from app.cli import grant_app, migrate, seed_demo
from app.core.config import settings
from app.core.db import build_engine


def main():
    password = os.environ["APP_DB_PASSWORD"]
    engine = build_engine(settings().database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                select(func.set_config("app.bootstrap_password", password, True))
            )
            connection.execute(
                text("""DO $$ BEGIN
                IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='th_app') THEN
                  CREATE ROLE th_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
                END IF;
                EXECUTE format('ALTER ROLE th_app PASSWORD %L', current_setting('app.bootstrap_password'));
                END $$""")
            )
            migrate(connection)
            grant_app(connection, "th_app")
        with Session(engine) as session, session.begin():
            if os.getenv("SEED_DEMO", "").lower() == "true" and not session.scalar(
                select(Hotel.id).limit(1)
            ):
                seed_demo(session)
            email = os.environ["ADMIN_EMAIL"].lower()
            if not session.scalar(select(Account.id).where(Account.email == email)):
                data = Register(
                    email=email,
                    name="Администратор",
                    phone="+70000000000",
                    password=os.environ["ADMIN_PASSWORD"],
                )
                add_account(session, data, hasher.hash(data.password), "admin")
        print("Database initialized; administrator account is ready.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
