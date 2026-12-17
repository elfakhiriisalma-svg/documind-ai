"""Generate missing private automation secrets without changing existing values."""

import secrets

from dotenv import dotenv_values, set_key

from backend.app.core.config import PROJECT_ROOT


def configure() -> None:
    path = PROJECT_ROOT / ".env"
    if not path.exists():
        raise RuntimeError("Configure the existing private .env before enabling automation.")
    values = dotenv_values(path)
    for key in (
        "AUTOMATION_TOKEN",
        "N8N_ENCRYPTION_KEY",
        "N8N_OWNER_PASSWORD",
        "N8N_RUNNERS_AUTH_TOKEN",
    ):
        if not values.get(key):
            set_key(str(path), key, secrets.token_urlsafe(48))
    print(
        "Private automation settings initialized; existing credentials preserved. Restart the API."
    )


if __name__ == "__main__":
    configure()
