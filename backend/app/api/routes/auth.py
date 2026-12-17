"""Invitation-only accounts and revocable, CSRF-protected cookie sessions."""

import re
import secrets
import unicodedata
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.identity import AccessToken, AuthAttempt, AuthSession, User
from backend.app.services.identity import (
    COOKIE,
    CSRF_COOKIE,
    PASSWORDS,
    audit,
    aware,
    create_session,
    hashed,
    now,
    require_user,
    revoke_sessions,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
Database = Annotated[Session, Depends(get_db)]
Configuration = Annotated[Settings, Depends(get_settings)]
CurrentUser = Annotated[User, Depends(require_user)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmailInput(Input):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        value = value.strip().casefold()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address.")
        return value


class Login(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class NewPassword(Input):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class Registration(NewPassword):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        return normalize_name(value)


class Profile(Input):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        return normalize_name(value)


def normalize_name(value):
    value = unicodedata.normalize("NFC", value).strip()
    if not value or any(unicodedata.category(char).startswith("C") for char in value):
        raise ValueError("Name must contain visible characters without controls.")
    return value


class PasswordChange(Input):
    current_password: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=128)


def public_user(user):
    return {"id": str(user.id), "email": user.email, "name": user.name, "role": user.role}


def anonymous_csrf(request):
    header = request.headers.get("X-CSRF-Token", "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    if not header or not cookie or not secrets.compare_digest(header, cookie):
        raise HTTPException(403, "Refresh this page before submitting the form.")


def throttle(db, request, identity):
    """Persist limits across workers/restarts; serialize checks on PostgreSQL."""
    address = request.client.host if request.client else "unknown"
    buckets = [(hashed("ip:" + address), 30), (hashed("account:" + identity), 8)]
    for bucket, maximum in sorted(buckets):
        if db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": int(bucket[:15], 16)})
        count = db.scalar(
            select(func.count())
            .select_from(AuthAttempt)
            .where(
                AuthAttempt.bucket == bucket, AuthAttempt.created_at > now() - timedelta(minutes=15)
            )
        )
        if count >= maximum:
            raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
        db.add(AuthAttempt(bucket=bucket, created_at=now()))
    db.commit()


@router.get("/csrf")
def csrf(request: Request, response: Response, settings: Configuration):
    token = request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    response.set_cookie(
        CSRF_COOKIE, token, secure=settings.session_secure, samesite="strict", path="/"
    )
    response.headers["Cache-Control"] = "no-store"
    return {"csrf_token": token}


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Database, settings: Configuration):
    anonymous_csrf(request)
    throttle(db, request, body.email)
    user = db.scalar(select(User).where(User.email == body.email))
    valid = verify_password(body.password, user.password_hash if user else None)
    if not valid or user is None or not user.active:
        audit(db, None, "login_failed")
        db.commit()
        raise HTTPException(401, "Email or password is incorrect, or access is disabled.")
    previous = request.cookies.get(COOKIE)
    if previous:
        old = db.get(AuthSession, hashed(previous))
        if old:
            db.delete(old)
    if PASSWORDS.check_needs_rehash(user.password_hash):
        user.password_hash = PASSWORDS.hash(body.password)
    csrf_token = create_session(db, user, response, settings)
    audit(db, user.id, "login")
    db.commit()
    return {"user": public_user(user), "csrf_token": csrf_token}


@router.get("/me")
def me(user: CurrentUser):
    return {"user": public_user(user)}


@router.post("/logout")
def logout(request: Request, response: Response, user: CurrentUser, db: Database):
    db.delete(request.state.auth_session)
    audit(db, user.id, "logout")
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"ok": True}


def usable_token(db, token, purpose):
    record = db.scalar(select(AccessToken).where(AccessToken.id == hashed(token)).with_for_update())
    if (
        record is None
        or record.purpose != purpose
        or record.used_at
        or aware(record.expires_at) <= now()
    ):
        raise HTTPException(400, "This link is invalid, expired, or already used.")
    return record


@router.post("/register", status_code=201)
def register(body: Registration, request: Request, db: Database):
    anonymous_csrf(request)
    throttle(db, request, "register:" + hashed(body.token))
    token = usable_token(db, body.token, "invite")
    if db.scalar(select(User).where(User.email == token.email)):
        raise HTTPException(409, "An account already exists. Sign in instead.")
    user = User(
        email=token.email,
        name=body.name.strip(),
        password_hash=PASSWORDS.hash(body.password),
        role="user",
    )
    db.add(user)
    db.flush()
    token.used_at = now()
    audit(db, user.id, "registration")
    db.commit()
    return {"ok": True}


@router.post("/forgot-password", status_code=202)
def forgot(body: EmailInput, request: Request, db: Database):
    anonymous_csrf(request)
    throttle(db, request, "reset:" + body.email)
    user = db.scalar(select(User).where(User.email == body.email, User.active.is_(True)))
    if user:
        audit(db, None, "password_reset_requested", user.id)
        db.commit()
    return {
        "message": (
            "If an active account exists, an administrator can provide a reset link. "
            "Automatic email delivery is not configured."
        )
    }


@router.post("/reset-password")
def reset(body: NewPassword, request: Request, db: Database):
    anonymous_csrf(request)
    throttle(db, request, "reset-token:" + hashed(body.token))
    token = usable_token(db, body.token, "reset")
    user = db.scalar(select(User).where(User.email == token.email, User.active.is_(True)))
    if user is None:
        raise HTTPException(400, "This link is unavailable.")
    user.password_hash = PASSWORDS.hash(body.password)
    token.used_at = now()
    revoke_sessions(db, user.id)
    audit(db, user.id, "password_reset")
    db.commit()
    return {"ok": True}


@router.patch("/profile")
def profile(body: Profile, user: CurrentUser, db: Database):
    user.name = body.name.strip()
    audit(db, user.id, "profile_updated")
    db.commit()
    return {"user": public_user(user)}


@router.post("/password")
def password(
    body: PasswordChange,
    response: Response,
    user: CurrentUser,
    db: Database,
    settings: Configuration,
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    user.password_hash = PASSWORDS.hash(body.password)
    revoke_sessions(db, user.id)
    token = create_session(db, user, response, settings)
    audit(db, user.id, "password_changed")
    db.commit()
    return {"ok": True, "csrf_token": token}


@router.get("/sessions")
def sessions(request: Request, user: CurrentUser, db: Database):
    rows = db.scalars(
        select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at > now())
    ).all()
    return {
        "items": [
            {
                "id": s.id,
                "created_at": s.created_at,
                "expires_at": s.expires_at,
                "current": s.id == request.state.auth_session.id,
            }
            for s in rows
        ]
    }


@router.delete("/sessions/{session_id}")
def revoke(session_id: str, user: CurrentUser, db: Database):
    record = db.get(AuthSession, session_id)
    if record is None or record.user_id != user.id:
        raise HTTPException(404, "Session not found.")
    db.delete(record)
    audit(db, user.id, "session_revoked")
    db.commit()
    return {"ok": True}
