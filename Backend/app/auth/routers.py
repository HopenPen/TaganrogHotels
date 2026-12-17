from fastapi import APIRouter, Depends, Request, Response
from app.auth import repositories as repo, services
from app.auth.schemas import Actor
from app.auth.schemas import Login, Profile, Register, User
from app.core.config import settings
from app.core.db import run

router = APIRouter(prefix="/auth", tags=["Аутентификация"])


def set_session(response, token):
    response.set_cookie(
        services.COOKIE,
        token,
        httponly=True,
        secure=settings().cookie_secure,
        samesite="lax",
        max_age=settings().session_hours * 3600,
        path="/",
    )


@router.post("/register", response_model=User, status_code=201)
def register(data: Register, response: Response, request: Request):
    services.throttle(request.client.host if request.client else None)
    user, token = services.register(data)
    set_session(response, token)
    return user


@router.post("/login", response_model=User)
def login(data: Login, response: Response, request: Request):
    services.throttle(request.client.host if request.client else None, data.email)
    user, token = services.login(data)
    set_session(response, token)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(services.COOKIE)
    if token:
        run(lambda conn: repo.logout(conn, services.digest(token)))
    response.delete_cookie(
        services.COOKIE,
        path="/",
        secure=settings().cookie_secure,
        httponly=True,
        samesite="lax",
    )


@router.get("/me", response_model=User)
def me(actor: Actor = Depends(services.current_actor)):
    return run(lambda conn: repo.profile(conn, actor.id))


@router.patch("/me", response_model=User)
def update_me(data: Profile, actor: Actor = Depends(services.current_actor)):
    return run(lambda conn: repo.update_profile(conn, actor, data), actor.id)
