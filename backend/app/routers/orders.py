from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..auth import get_session_user
from ..commerce import cancel_order, list_orders, track_order
from ..guardrails import GuardrailError

router = APIRouter()


@router.get("/api/orders")
async def orders(request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    return {"orders": list_orders(session_user["user"])}


@router.get("/api/orders/{order_id}")
async def get_order(order_id: str, request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    try:
        return track_order(session_user["user"], order_id)
    except GuardrailError as error:
        return JSONResponse({"error": str(error)}, status_code=404)


@router.delete("/api/orders/{order_id}")
async def delete_order(order_id: str, request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    try:
        return cancel_order(session_user["user"], order_id)
    except GuardrailError as error:
        return JSONResponse({"error": str(error)}, status_code=400)


@router.get("/api/orders/{order_id}/events")
async def order_events(order_id: str, request: Request):
    session_user = get_session_user(request)
    if not session_user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    user = session_user["user"]

    async def stream():
        last_status = ""
        started = datetime.now(timezone.utc)
        try:
            while True:
                if await request.is_disconnected():
                    break
                order = track_order(user, order_id)
                if order["status"] != last_status:
                    last_status = order["status"]
                    yield f"data: {json.dumps(order)}\n\n"
                if order["status"] in {"DELIVERED", "CANCELLED"}:
                    break
                if (datetime.now(timezone.utc) - started).total_seconds() > 16 * 60:
                    break
                await asyncio.sleep(2)
        except Exception as error:
            yield f"data: {json.dumps({'error': str(error)})}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "Connection": "keep-alive"},
    )
