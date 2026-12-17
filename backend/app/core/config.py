"""Load settings from the environment and the project-root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # The same .env also contains frontend and Docker settings.
    )

    app_name: str = "DocuMind AI"
    app_env: Literal["development", "test", "production"] = "development"
    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "documind"
    postgres_user: str = "documind"
    postgres_password: SecretStr = SecretStr("")
    uploads_dir: Path = Path("uploads")
    tesseract_cmd: str = "tesseract"
    ocr_language: str = Field(
        default="eng", pattern=r"^[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+)*$", max_length=64
    )
    ocr_additional_language: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_]+$")
    ocr_tessdata_dir: Path | None = None
    ocr_timeout_seconds: int = Field(default=20, ge=1, le=120)
    extraction_timeout_seconds: int = Field(default=120, ge=1, le=600)
    pdf_max_pages: int = Field(default=20, ge=1, le=200)
    pdf_render_dpi: int = Field(default=150, ge=72, le=300)
    max_image_pixels: int = Field(default=12_000_000, ge=100, le=50_000_000)
    max_extracted_characters: int = Field(default=1_000_000, ge=100, le=10_000_000)
    classification_model_dir: Path = Path("models")
    # Unset uses the threshold selected on synthetic validation data by the trainer.
    classification_confidence_threshold: float | None = Field(default=None, gt=0, le=1)
    automation_token: SecretStr = SecretStr("")
    automation_max_attempts: int = Field(default=3, ge=1, le=10)
    automation_lease_seconds: int = Field(default=900, ge=30, le=3600)
    automation_retry_seconds: int = Field(default=15, ge=1, le=300)
    automation_poll_seconds: int = Field(default=5, ge=5, le=300)
    session_secure: bool = False  # True behind HTTPS; loopback HTTP development only.
    session_hours: int = Field(default=8, ge=1, le=24)
    public_base_url: str = "http://127.0.0.1:8000"
    frontend_build_dir: Path = Path("web/dist")
    integration_credentials_dir: Path = Path("data/private-integrations")

    @field_validator("public_base_url")
    @classmethod
    def valid_public_url(cls, value):
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise ValueError(
                "PUBLIC_BASE_URL must be an HTTP(S) origin without credentials or a path."
            )
        return value.rstrip("/")

    @field_validator("ocr_additional_language", "ocr_tessdata_dir", mode="before")
    @classmethod
    def empty_optional_ocr_setting(cls, value):
        """Empty optional entries in .env.example mean use the default engine data."""
        return None if value == "" else value

    @property
    def model_directory(self) -> Path:
        path = self.classification_model_dir
        return (PROJECT_ROOT / path).resolve() if not path.is_absolute() else path.resolve()

    @property
    def upload_directory(self) -> Path:
        """Resolve relative storage paths from the project root, not the shell."""
        path = self.uploads_dir
        return (PROJECT_ROOT / path).resolve() if not path.is_absolute() else path.resolve()

    @property
    def database_url(self) -> URL:
        # URL.create safely handles special characters in database passwords.
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    """Read configuration once per process; restart after changing .env."""
    return Settings()
