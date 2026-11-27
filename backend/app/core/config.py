from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AJX TRADEPRO"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True

    DATABASE_URL: str = Field(..., description="PostgreSQL connection string")

    # ---------------------------------------------------------------
    # M-Pesa (Phase M1)
    # ---------------------------------------------------------------
    # Public base URL used to build the callback URL Daraja will POST to.
    # In production: https://api.ajxtradepro.com
    # In dev with ngrok: https://abc123.ngrok.io
    MPESA_PUBLIC_BASE_URL: str = ""

    # Legacy static callback URL (kept for backward compatibility —
    # if set, it wins over MPESA_PUBLIC_BASE_URL/callback derivation).
    MPESA_CALLBACK_URL: str = ""

    # Fernet key for encrypting per-branch consumer_secret / passkey.
    # Generate once: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    MPESA_CREDENTIALS_KEY: str = ""

    # Platform-level fallback Daraja credentials — used only when a
    # branch has no credentials configured. All four must be set for
    # the fallback to be considered present.
    MPESA_PLATFORM_CONSUMER_KEY: str = ""
    MPESA_PLATFORM_CONSUMER_SECRET: str = ""
    MPESA_PLATFORM_PASSKEY: str = ""
    MPESA_PLATFORM_SHORTCODE: str = ""
    MPESA_PLATFORM_ENV: str = "sandbox"   # sandbox | production

    # ---------------------------------------------------------------
    # Auth
    # ---------------------------------------------------------------
    JWT_SECRET_KEY: str = Field(..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # ---------------------------------------------------------------
    # CORS
    # ---------------------------------------------------------------
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()