from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..auth import create_eval_user
from ..types import DIETS

router = APIRouter()


@router.post("/api/eval/token")
async def eval_token(request: Request):
    body = await request.json()
    diet = body.get("diet")
    if diet not in DIETS or not body.get("city"):
        return JSONResponse({"error": "diet and city are required"}, status_code=400)
    created = create_eval_user(
        {
            "diet": diet,
            "allergens": [str(item) for item in body.get("allergens") or []],
            "city": str(body.get("city")),
            "budget": int(body.get("budget") or 500),
        }
    )
    return {"token": created["mcpToken"]}
