from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from ..auth import get_session_user, profile_dict, to_profile
from ..db import session
from ..language import is_chat_language, normalize_language
from ..models import User
from ..types import CITY_CENTERS, DIETS

router = APIRouter()


@router.get("/api/profile")
async def get_profile(request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    return {"user": profile_dict(session_user["user"])}


@router.patch("/api/profile")
async def patch_profile(request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    body = await request.json()
    user = session_user["user"]
    diet = body.get("diet") or user.diet
    if diet not in DIETS:
        return JSONResponse({"error": "Invalid diet"}, status_code=400)
    city = str(body.get("city") or user.city)
    if city not in CITY_CENTERS:
        return JSONResponse({"error": "Valid city is required."}, status_code=400)
    if body.get("language") is not None and not is_chat_language(str(body.get("language"))):
        return JSONResponse({"error": "Language must be English, Hindi, or Hinglish."}, status_code=400)
    language = normalize_language(body.get("language") if body.get("language") is not None else user.language)
    center = CITY_CENTERS[city]
    db = session()
    try:
        row = db.get(User, user.id)
        if not row:
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        row.name = str(body.get("name") or user.name)
        row.diet = diet
        row.allergens = [str(item) for item in body["allergens"]] if isinstance(body.get("allergens"), list) else user.allergens
        row.city = city
        incoming_address = str(body.get("address") if body.get("address") is not None else user.address)
        row.address = center["address"] if city != user.city and incoming_address == user.address else incoming_address
        row.lat = user.lat if city == user.city else center["lat"]
        row.lng = user.lng if city == user.city else center["lng"]
        row.budget = int(body.get("budget") if body.get("budget") is not None else user.budget)
        row.language = language
        db.commit()
        db.refresh(row)
        return {"user": profile_dict(to_profile(row))}
    finally:
        db.close()
