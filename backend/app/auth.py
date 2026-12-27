from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Request
from sqlalchemy import select

from .crypto import hash_token, new_id, new_token
from .db import session
from .language import normalize_language
from .models import McpToken, Session as SessionRow, User
from .types import CITY_CENTERS, UserProfile

SESSION_COOKIE = "twiggy_session"
SESSION_DAYS = 14


def to_profile(row: User) -> UserProfile:
    return UserProfile(
        id=row.id,
        email=row.email,
        name=row.name,
        diet=row.diet,
        allergens=row.allergens or [],
        city=row.city,
        address=row.address,
        lat=row.lat,
        lng=row.lng,
        budget=row.budget,
        language=normalize_language(row.language),
    )


def profile_dict(user: UserProfile) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "diet": user.diet,
        "allergens": user.allergens,
        "city": user.city,
        "address": user.address,
        "lat": user.lat,
        "lng": user.lng,
        "budget": user.budget,
        "language": user.language,
    }


def _now() -> datetime:
    return datetime.now(timezone.utc)


def issue_session(user_id: str) -> dict:
    db = session()
    try:
        session_id = new_token()
        mcp_token = new_token()
        expires_at = _now() + timedelta(days=SESSION_DAYS)
        db.add(SessionRow(id=session_id, user_id=user_id, mcp_token=mcp_token, expires_at=expires_at))
        db.add(McpToken(token_hash=hash_token(mcp_token), user_id=user_id, expires_at=expires_at))
        db.commit()
        row = db.get(User, user_id)
        return {"user": to_profile(row), "mcpToken": mcp_token, "sessionId": session_id}
    finally:
        db.close()


def create_user(payload: dict) -> dict:
    db = session()
    try:
        city = payload["city"]
        center = CITY_CENTERS.get(city) or CITY_CENTERS["Bengaluru"]
        user_id = new_id("usr_")
        password_hash = bcrypt.hashpw(payload["password"].encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")
        db.add(
            User(
                id=user_id,
                email=payload["email"].lower(),
                password_hash=password_hash,
                name=payload["name"],
                diet=payload["diet"],
                allergens=payload.get("allergens") or [],
                city=city,
                address=(payload.get("address") or "").strip() or center["address"],
                lat=center["lat"],
                lng=center["lng"],
                budget=int(payload.get("budget") or 500),
                language=normalize_language(payload.get("language")),
            )
        )
        db.commit()
    finally:
        db.close()
    return issue_session(user_id)


def login_user(email: str, password: str) -> dict | None:
    db = session()
    try:
        row = db.scalar(select(User).where(User.email == email.lower()))
        if not row:
            return None
        if not bcrypt.checkpw(password.encode("utf-8"), row.password_hash.encode("utf-8")):
            return None
        user_id = row.id
    finally:
        db.close()
    return issue_session(user_id)


def create_eval_user(payload: dict) -> dict:
    return create_user(
        {
            "email": f"eval-{new_id()}@twiggy.test",
            "password": new_token(),
            "name": "Eval User",
            "diet": payload["diet"],
            "allergens": payload.get("allergens") or [],
            "city": payload["city"],
            "budget": payload.get("budget") or 500,
        }
    )


def user_from_mcp_token(token: str | None) -> UserProfile | None:
    if not token:
        return None
    db = session()
    try:
        record = db.get(McpToken, hash_token(token))
        if not record:
            return None
        expires = record.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < _now():
            return None
        row = db.get(User, record.user_id)
        return to_profile(row) if row else None
    finally:
        db.close()


def get_session_user(request: Request) -> dict | None:
    session_id = request.cookies.get(SESSION_COOKIE)
    if not session_id:
        return None
    db = session()
    try:
        row = db.get(SessionRow, session_id)
        if not row:
            return None
        expires = row.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < _now():
            return None
        user = db.get(User, row.user_id)
        if not user:
            return None
        return {"user": to_profile(user), "mcpToken": row.mcp_token}
    finally:
        db.close()


def bearer_from(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    if not header.lower().startswith("bearer "):
        return None
    return header[7:].strip()


def resolve_auth(request: Request) -> dict | None:
    bearer = bearer_from(request)
    if bearer:
        user = user_from_mcp_token(bearer)
        if user:
            return {"user": user, "token": bearer}
    session_user = get_session_user(request)
    if session_user:
        return {"user": session_user["user"], "token": session_user["mcpToken"]}
    return None
