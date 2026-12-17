"""Shared declarative metadata. Database changes are applied by versioned migrations."""

from datetime import datetime
from sqlalchemy import BigInteger, DateTime, Identity, MetaData, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(schema="hotel")


class IdentityModel:
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)


class SchemaMigration(Base):
    __tablename__ = "th_schema_migrations"
    __table_args__ = {"schema": "public"}

    version: Mapped[str] = mapped_column(Text, primary_key=True)
    checksum: Mapped[str] = mapped_column(Text)
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
