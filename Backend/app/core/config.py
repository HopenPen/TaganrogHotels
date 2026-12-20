from functools import lru_cache
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql://th_app:CHANGE_ME@127.0.0.1:5432/taganrog_hotels"
    migration_database_url: str | None = None
    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]
    cookie_secure: bool = False
    public_base_url: str = "http://127.0.0.1:5173"
    root_path: str = ""
    yookassa_shop_id: str | None = None
    yookassa_secret_key: SecretStr | None = None
    yookassa_test_mode: bool = True
    session_hours: int = Field(default=12, ge=1, le=168)
    hold_sweep_seconds: int = Field(default=60, ge=5, le=60)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "noreply@example.com"
    smtp_starttls: bool = True
    pg_bin: str = "C:/Program Files/PostgreSQL/17/bin"
    backup_directory: str | None = None
    backup_database_url: str | None = None
    restore_check_database_url: str | None = None


@lru_cache
def settings() -> Settings:
    return Settings()
