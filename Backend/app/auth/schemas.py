from typing import Annotated, Literal
from pydantic import EmailStr, StringConstraints
from app.core.schemas import Contact, Schema

Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class Actor(Schema):
    id: int
    role: Literal["client", "staff", "admin"]
    client_id: int | None


class Register(Contact):
    password: Password


class Login(Schema):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Profile(Contact):
    pass


class User(Schema):
    id: int
    name: str
    email: str
    phone: str | None
    role: str
