"""Dedicated local automation capability; not end-user authentication."""

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException

from backend.app.core.config import Settings, get_settings


def require_automation_auth(
    settings: Annotated[Settings, Depends(get_settings)],
    supplied: Annotated[str | None, Header(alias="X-Automation-Token")] = None,
) -> None:
    expected = settings.automation_token.get_secret_value()
    if len(expected) < 32:
        raise HTTPException(
            503, "Automation is not configured. Set a strong private AUTOMATION_TOKEN."
        )
    if supplied is None or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(401, "Invalid automation credentials.")
