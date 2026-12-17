"""Import models here so Alembic can discover their metadata."""

from backend.app.models.automation import AutomationEvent, AutomationJob
from backend.app.models.document import Document
from backend.app.models.identity import (  # noqa: F401
    AccessToken,
    AuthAttempt,
    AuthSession,
    IngressReceipt,
    SecurityEvent,
    User,
    WorkflowConfig,
)
from backend.app.models.review import DocumentReview, ReviewEvent

__all__ = ["Document", "DocumentReview", "ReviewEvent", "AutomationJob", "AutomationEvent"]
