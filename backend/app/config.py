from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_REVISION: str = "v1-local"
    AUTH_MODE: str = "dev"  # "dev" | "jwt" | "entra"
    DB_MODE: str = "local"  # "local" | "cosmos"
    STORAGE_MODE: str = "local"  # "local" | "azure"

    # OAuth2 / JWT Auth (when AUTH_MODE=jwt)
    JWT_SECRET_KEY: str = "dev-insecure-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    ADMIN_EMAILS: str = ""

    CORS_ORIGINS: str = "http://localhost:5173"
    MAX_UPLOAD_MB: int = 50
    SAS_EXPIRY_MINUTES: int = 15
    PUBLIC_API_BASE_URL: str = "http://localhost:8000"
    LOCAL_DATA_DIR: str = str(BASE_DIR / "data")

    # Microsoft Entra ID
    AZURE_ENTRA_TENANT_ID: str = ""
    AZURE_ENTRA_CLIENT_ID: str = ""

    # Azure Cosmos DB
    AZURE_COSMOS_ENDPOINT: str = ""
    AZURE_COSMOS_KEY: str = ""
    AZURE_COSMOS_DATABASE: str = "clipstream"

    # Azure Storage
    AZURE_STORAGE_CONNECTION_STRING: str = ""
    AZURE_STORAGE_ACCOUNT_NAME: str = ""
    AZURE_STORAGE_ACCOUNT_KEY: str = ""
    AZURE_BLOB_RAW_CONTAINER: str = "raw-videos"
    AZURE_BLOB_PROCESSED_CONTAINER: str = "processed-videos"
    AZURE_QUEUE_NAME: str = "video-jobs"
    ENABLE_ASYNC_WORKER: bool = False

    @property
    def cors_origin_list(self) -> List[str]:
        """Return configured CORS origins as a cleaned list."""
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        """Maximum allowed upload payload in bytes."""
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def admin_email_set(self) -> set:
        """Return lowercase set of configured Admin emails."""
        return {e.strip().lower() for e in self.ADMIN_EMAILS.split(",") if e.strip()}


@lru_cache()
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
