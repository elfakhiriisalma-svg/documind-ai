"""Protect configuration precedence and database password handling."""

from backend.app.core.config import Settings


def test_environment_overrides_dotenv(monkeypatch, tmp_path):
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text("APP_NAME=From file\nAPP_ENV=development\n", encoding="utf-8")
    monkeypatch.setenv("APP_NAME", "From environment")

    settings = Settings(_env_file=dotenv_file)

    assert settings.app_name == "From environment"


def test_database_url_preserves_special_characters_and_masks_password():
    password = "test-only:p@ss/word?#"
    settings = Settings(_env_file=None, postgres_password=password)

    assert settings.database_url.password == password
    assert settings.database_url.drivername == "postgresql+psycopg"
    assert password not in repr(settings)
    assert password not in str(settings.database_url)
