"""Shared declarative metadata. Database changes are applied by versioned migrations."""

from sqlalchemy import BigInteger, Identity, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(schema="hotel")


class IdentityModel:
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
