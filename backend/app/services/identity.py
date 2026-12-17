"""Server sessions and query scoping. No authentication bypass exists at runtime."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, event, select
from sqlalchemy.orm import Session, with_loader_criteria

from backend.app.db.session import get_db
from backend.app.models.automation import AutomationEvent, AutomationJob
from backend.app.models.document import Document
from backend.app.models.identity import AuthSession, SecurityEvent, User
from backend.app.models.review import DocumentReview, ReviewEvent

PASSWORDS = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(32))
COOKIE = "documind_session"
CSRF_COOKIE = "documind_csrf"


def now():
    return datetime.now(timezone.utc)


def aware(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def hashed(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verify_password(password, stored):
    try:
        return PASSWORDS.verify(stored or DUMMY_HASH, password)
    except VerificationError:
        return False


def audit(db, actor, action, target=None):
    db.add(
        SecurityEvent(actor_id=actor, action=action, target=str(target)[:100] if target else None)
    )


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE, "")
    session = db.get(AuthSession, hashed(token)) if token else None
    if session is None or aware(session.expires_at) <= now():
        raise HTTPException(401, "Sign in to continue.")
    user = db.get(User, session.user_id)
    if user is None or not user.active:
        raise HTTPException(401, "Session unavailable. Sign in again.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf = request.headers.get("X-CSRF-Token", "")
        if not csrf or not secrets.compare_digest(hashed(csrf), session.csrf_hash):
            raise HTTPException(403, "Security token invalid. Refresh and retry.")
    db.info["owner_id"] = user.id
    db.info["actor_id"] = user.id
    request.state.user = user
    request.state.auth_session = session
    return user


def require_admin(user: User = Depends(require_user)):
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


@event.listens_for(Session, "do_orm_execute")
def scope_owned_queries(state):
    """All authenticated ORM reads, including counts and direct primary-key reads.

    The trusted worker is a separate capability router, with no user session.
    Never let browser input enable or disable these criteria.
    """
    owner = state.session.info.get("owner_id")
    if owner is None or not state.is_select:
        return
    document_scope = Document.owner_id == owner
    if not state.session.info.get("include_archived"):
        document_scope = document_scope & Document.archived_at.is_(None)
    owned = select(Document.id).where(document_scope)
    jobs = select(AutomationJob.id).where(AutomationJob.document_id.in_(owned))
    state.statement = state.statement.options(
        with_loader_criteria(Document, document_scope, include_aliases=True),
        with_loader_criteria(
            DocumentReview, DocumentReview.document_id.in_(owned), include_aliases=True
        ),
        with_loader_criteria(ReviewEvent, ReviewEvent.document_id.in_(owned), include_aliases=True),
        with_loader_criteria(
            AutomationJob, AutomationJob.document_id.in_(owned), include_aliases=True
        ),
        with_loader_criteria(
            AutomationEvent, AutomationEvent.job_id.in_(jobs), include_aliases=True
        ),
    )


def create_session(db, user, response, settings):
    token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            id=hashed(token),
            user_id=user.id,
            csrf_hash=hashed(csrf),
            created_at=now(),
            expires_at=now() + timedelta(hours=settings.session_hours),
        )
    )
    options = dict(
        secure=settings.session_secure,
        samesite="strict",
        path="/",
        max_age=settings.session_hours * 3600,
    )
    response.set_cookie(COOKIE, token, httponly=True, **options)
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, **options)
    return csrf


def revoke_sessions(db, user_id):
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
