from __future__ import annotations

import os

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ..auth import SESSION_COOKIE, SESSION_DAYS, create_user, get_session_user, login_user, profile_dict
from ..types import CITIES, DIETS

router = APIRouter()


def _set_cookie(response: Response, session_id: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        session_id,
        httponly=True,
        samesite="lax",
        secure=bool(os.getenv("RENDER") or os.getenv("COOKIE_SECURE")),
        path="/",
        max_age=SESSION_DAYS * 24 * 60 * 60,
    )


@router.post("/api/auth/signup")
async def signup(request: Request):
    body = await request.json()
    email = str(body.get("email") or "").strip()
    password = str(body.get("password") or "")
    name = str(body.get("name") or "Twiggy user").strip()
    diet = body.get("diet")
    city = str(body.get("city") or "")
    if not email or len(password) < 6:
        return JSONResponse({"error": "Email and a password of at least 6 characters are required."}, status_code=400)
    if diet not in DIETS or city not in CITIES:
        return JSONResponse({"error": "Valid diet and city are required."}, status_code=400)
    try:
        created = create_user(
            {
                "email": email,
                "password": password,
                "name": name,
                "diet": diet,
                "allergens": [str(item) for item in body.get("allergens") or []],
                "city": city,
                "address": body.get("address"),
                "budget": int(body.get("budget") or 500),
            }
        )
    except Exception as error:
        message = str(error)
        return JSONResponse({"error": "Email already registered." if "UNIQUE" in message.upper() or "unique" in message else message}, status_code=400)
    response = JSONResponse({"user": profile_dict(created["user"])})
    _set_cookie(response, created["sessionId"])
    return response


@router.post("/api/auth/login")
async def login(request: Request):
    body = await request.json()
    result = login_user(str(body.get("email") or ""), str(body.get("password") or ""))
    if not result:
        return JSONResponse({"error": "Invalid email or password."}, status_code=401)
    response = JSONResponse({"user": profile_dict(result["user"])})
    _set_cookie(response, result["sessionId"])
    return response


@router.post("/api/auth/logout")
async def logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/api/auth/me")
async def me(request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"user": None}, status_code=401)
    return {"user": profile_dict(session_user["user"])}
