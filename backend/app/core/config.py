"""Application settings loaded from backend/.env via pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BASE_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "FreshKart Supermarket API"
    APP_VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"

    # MySQL 8.0 configuration
    MYSQL_HOST: str = "127.0.0.1"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "root"
    MYSQL_PASSWORD: str = ""
    MYSQL_DB: str = "freshkart_db"

    # Optional override (used only for custom connection URLs such as tests)
    DATABASE_URL: str | None = None

    # Auth / JWT
    JWT_SECRET: str = "freshkart-local-dev-secret-change-in-env-2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720

    # Auth / OTP (disabled by default in production — customers use Phone + Password)
    DEV_MOCK_OTP: bool = False
    OTP_EXPIRE_MINUTES: int = 5
    OTP_MAX_ATTEMPTS: int = 5
    OTP_PEPPER: str = "freshkart-otp-salt-pepper-2026"

    # Razorpay Test Mode / Mock
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = "freshkart_local_webhook_secret_2026"

    # CORS
    CORS_ORIGINS: str = (
        "http://127.0.0.1:5500,http://localhost:5500,"
        "http://127.0.0.1:8000,http://localhost:8000"
    )

    @property
    def sqlalchemy_database_uri(self) -> str:
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            # Strip trailing CR/LF (common when piping secrets from Windows PowerShell)
            return self.DATABASE_URL.strip()
        encoded_password = quote_plus(self.MYSQL_PASSWORD.strip())
        encoded_user = quote_plus(self.MYSQL_USER.strip())
        return (
            f"mysql+pymysql://{encoded_user}:{encoded_password}"
            f"@{self.MYSQL_HOST.strip()}:{self.MYSQL_PORT}/{self.MYSQL_DB.strip()}?charset=utf8mb4"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def razorpay_live_configured(self) -> bool:
        return bool(self.RAZORPAY_KEY_ID.strip() and self.RAZORPAY_KEY_SECRET.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
