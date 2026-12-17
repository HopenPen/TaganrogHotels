from sqlalchemy.orm import Session
from datetime import timedelta
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from app.auth.models import Account, AuthRateLimit, AuthSession, Client
from app.auth.schemas import Actor
from app.core.db import model_one, one, set_actor


def find_account(session: Session, email):
    return session.scalar(select(Account).where(Account.email == email))


def profile(session: Session, account_id):
    return one(
        session,
        select(
            Account.id,
            func.coalesce(Client.full_name, Account.email).label("name"),
            Account.email,
            Client.phone,
            Account.role,
        )
        .outerjoin(Client, Client.account_id == Account.id)
        .where(Account.id == account_id),
    )


def session_actor(session: Session, digest):
    row = (
        session.execute(
            select(Account.id, Account.role, Client.id.label("client_id"))
            .select_from(AuthSession)
            .join(Account)
            .outerjoin(Client, Client.account_id == Account.id)
            .where(
                AuthSession.token_hash == digest,
                AuthSession.expires_at > func.clock_timestamp(),
                Account.is_active,
                Client.archived_at.is_(None),
            )
        )
        .mappings()
        .first()
    )
    return Actor(**row) if row else None


def add_account(session: Session, data, password_hash, role="client"):
    account = Account(
        email=str(data.email).lower(), password_hash=password_hash, role=role
    )
    session.add(account)
    session.flush()
    set_actor(session, account.id)
    session.add(
        Client(
            account_id=account.id,
            full_name=data.name,
            email=str(data.email).lower(),
            phone=data.phone,
        )
    )
    session.flush()
    return account.id


def add_session(session: Session, account_id, digest, hours):
    session.add(
        AuthSession(
            token_hash=digest,
            account_id=account_id,
            expires_at=func.clock_timestamp() + timedelta(hours=hours),
        )
    )
    session.flush()


def update_profile(session: Session, actor, data):
    session.execute(
        update(Account)
        .where(Account.id == actor.id)
        .values(email=str(data.email).lower())
    )
    session.execute(
        update(Client)
        .where(Client.account_id == actor.id)
        .values(full_name=data.name, email=str(data.email).lower(), phone=data.phone)
    )
    return profile(session, actor.id)


def lock_account_state(session: Session, account_id):
    # Lock the account before checking its optional client card.
    account = model_one(
        session, select(Account).where(Account.id == account_id).with_for_update()
    )
    archived = session.scalar(
        select(Client.archived_at).where(Client.account_id == account_id)
    )
    return dict(is_active=account.is_active, archived_at=archived)


def logout(session: Session, digest):
    session.execute(delete(AuthSession).where(AuthSession.token_hash == digest))


def rate_limits(session: Session, buckets):
    counts = []
    expired = AuthRateLimit.window_start < func.clock_timestamp() - timedelta(minutes=5)
    for bucket in sorted(buckets):
        statement = (
            insert(AuthRateLimit)
            .values(bucket=bucket, attempts=1)
            .on_conflict_do_update(
                index_elements=[AuthRateLimit.bucket],
                set_={
                    "attempts": case((expired, 1), else_=AuthRateLimit.attempts + 1),
                    "window_start": case(
                        (expired, func.clock_timestamp()),
                        else_=AuthRateLimit.window_start,
                    ),
                },
            )
            .returning(AuthRateLimit.attempts)
        )
        counts.append((bucket, session.scalar(statement)))
    return counts


def clean_sessions(session: Session):
    session.execute(
        delete(AuthSession).where(AuthSession.expires_at <= func.clock_timestamp())
    )
    session.execute(
        delete(AuthRateLimit).where(
            AuthRateLimit.window_start < func.clock_timestamp() - timedelta(hours=1)
        )
    )
