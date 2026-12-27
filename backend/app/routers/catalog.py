from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..auth import get_session_user
from ..commerce import add_to_cart, get_menu, search_restaurants, view_cart
from ..guardrails import GuardrailError

router = APIRouter()


@router.get("/api/restaurants")
async def restaurants(request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    params = request.query_params
    return search_restaurants(
        session_user["user"],
        {
            "query": params.get("query"),
            "cuisine": params.get("cuisine"),
            "veg": params.get("veg") == "true",
            "maxPrice": float(params["max_price"]) if params.get("max_price") else None,
            "minRating": float(params["min_rating"]) if params.get("min_rating") else None,
            "maxEtaMinutes": float(params["max_eta"]) if params.get("max_eta") else None,
        },
    )


@router.get("/api/restaurants/{restaurant_id}/menu")
async def menu(restaurant_id: str, request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    try:
        return get_menu(session_user["user"], restaurant_id)
    except GuardrailError as error:
        return JSONResponse({"error": str(error)}, status_code=404)


@router.get("/api/cart")
async def get_cart(request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    return view_cart(session_user["user"])


@router.post("/api/cart")
async def post_cart(request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    body = await request.json()
    try:
        return add_to_cart(
            session_user["user"],
            str(body.get("dish_id")),
            int(body.get("quantity") if body.get("quantity") is not None else 1),
            bool(body.get("replace_cart")),
        )
    except GuardrailError as error:
        return JSONResponse({"error": str(error)}, status_code=400)
    except Exception as error:
        return JSONResponse({"error": str(error)}, status_code=500)
