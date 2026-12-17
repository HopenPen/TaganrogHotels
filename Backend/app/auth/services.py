import hashlib
import secrets
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from app.auth import repositories as repo
from app.auth.schemas import Actor
from app.core.config import settings
from app.core.db import run

hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
COOKIE = "th_session"


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def throttle(ip, email=None):
    buckets = ["ip:" + digest(ip or "unknown")]
    if email:
        buckets.append("email:" + digest(str(email).lower()))
    counts = run(lambda c: repo.rate_limits(c, buckets))
    if any(
        count > (60 if bucket.startswith("ip:") else 20) for bucket, count in counts
    ):
        raise HTTPException(
            429,
            "Слишком много попыток. Повторите через 5 минут",
            headers={"Retry-After": "300"},
        )


def current_actor(request: Request) -> Actor:
    token = request.cookies.get(COOKIE)
    actor = (
        run(lambda session: repo.session_actor(session, digest(token)))
        if token
        else None
    )
    if actor is None:
        raise HTTPException(401, "Необходим вход в систему")
    return actor


def staff_actor(actor: Actor = Depends(current_actor)) -> Actor:
    if actor.role not in ("staff", "admin"):
        raise HTTPException(403, "Необходим служебный доступ")
    return actor


def admin_actor(actor: Actor = Depends(current_actor)) -> Actor:
    if actor.role != "admin":
        raise HTTPException(403, "Необходим доступ администратора")
    return actor


def establish(session, account_id):
    token = secrets.token_urlsafe(32)
    repo.add_session(session, account_id, digest(token), settings().session_hours)
    return repo.profile(session, account_id), token


def register(data):
    password_hash = hasher.hash(data.password)
    return run(
        lambda session: establish(
            session, repo.add_account(session, data, password_hash)
        )
    )


def login(data):
    account = run(lambda session: repo.find_account(session, str(data.email).lower()))
    try:
        valid = hasher.verify(
            account.password_hash if account else dummy_hash, data.password
        )
    except (InvalidHashError, VerificationError):
        valid = False
    if not valid or not account or not account.is_active:
        raise HTTPException(401, "Неверная почта или пароль")

    def operation(session):
        # Recheck under lock so an account disabled during password verification cannot sign in.
        row = repo.lock_account_state(session, account.id)
        if not row or not row["is_active"] or row["archived_at"] is not None:
            raise HTTPException(401, "Учётная запись недоступна")
        return establish(session, account.id)

    return run(operation, account.id)
