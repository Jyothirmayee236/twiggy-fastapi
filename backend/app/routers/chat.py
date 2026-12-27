from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..agent import run_genie_turn
from ..fulfill import complete_clear_order
from ..auth import resolve_auth
from ..chat_store import add_message, get_or_create_thread, get_thread, list_messages, set_pending_confirmation
from ..commerce import list_orders, view_cart
from ..config import openai_key
from ..language import chat_copy
from ..policy import asks_to_confirm_order, is_confirmation, needs_clarifying_question
from ..tools import call_tool

router = APIRouter()


@router.get("/api/chat")
async def get_chat(request: Request):
    try:
        auth = resolve_auth(request)
        if not auth:
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        thread = get_or_create_thread(auth["user"].id)
        messages = list_messages(thread.id)
        cart = view_cart(auth["user"])
        orders = list_orders(auth["user"])
        active_orders = [order for order in orders if order["status"] not in {"DELIVERED", "CANCELLED"}]
        return {
            "thread_id": thread.id,
            "messages": messages,
            "cart": cart,
            "active_order": active_orders[0] if active_orders else None,
            "active_orders": active_orders,
            "language": auth["user"].language,
        }
    except Exception as error:
        return JSONResponse({"error": str(error) or "Could not load chat"}, status_code=500)


@router.post("/api/chat")
@router.post("/api/eval/chat")
async def post_chat(request: Request):
    try:
        return await handle_chat_post(request)
    except Exception as error:
        copy = chat_copy("en")
        message = str(error) or copy["chatFailed"]
        return JSONResponse({"error": message, "reply": message}, status_code=500)


async def handle_chat_post(request: Request):
    auth = resolve_auth(request)
    if not auth:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    body = await request.json()
    text = str(body.get("message") or "").strip()
    if not text:
        return JSONResponse({"error": "message is required"}, status_code=400)

    user = auth["user"]
    thread = get_or_create_thread(user.id)
    add_message(thread.id, "user", text)
    history = [
        {"role": row["role"], "content": row["content"]}
        for row in list_messages(thread.id)
        if row["role"] in {"user", "assistant"}
    ]
    cart = view_cart(user)
    stream = body.get("stream") is not False and not body.get("eval")
    copy = chat_copy(user.language)
    thread = get_thread(thread.id) or thread

    clarify = needs_clarifying_question(text, cart["item_count"], user.language)
    if clarify:
        add_message(thread.id, "assistant", clarify)
        return {"reply": clarify, "traces": [], "cart": cart, "asked_clarifying_question": True}

    last_assistant = next((row["content"] for row in reversed(history[:-1]) if row["role"] == "assistant"), "")
    if thread.pending_confirmation_id and is_confirmation(text) and asks_to_confirm_order(last_assistant):
        if thread.awaiting_high_value:
            reply = copy["highValueAgain"]
            set_pending_confirmation(thread.id, thread.pending_confirmation_id, False)
            add_message(thread.id, "assistant", reply)
            return {"reply": reply, "traces": [], "cart": cart}
        placed = call_tool(
            user,
            "place_order",
            {"confirmation_id": thread.pending_confirmation_id, "confirm_high_value": True},
        )
        set_pending_confirmation(thread.id, None, False)
        placed_data = placed["data"] if isinstance(placed["data"], dict) else {}
        fail_detail = placed_data.get("message") if isinstance(placed_data, dict) else placed["text"]
        reply = copy["orderFailed"](fail_detail or placed["text"]) if placed["isError"] else copy["orderPlaced"](
            placed_data.get("order_id") or "order",
            placed_data.get("status") or "PLACED",
        )
        traces = [
            {
                "name": "place_order",
                "args": {"confirmation_id": thread.pending_confirmation_id},
                "result": placed["data"],
                "isError": placed["isError"],
            }
        ]
        add_message(thread.id, "assistant", reply, traces)
        return {"reply": reply, "traces": traces, "cart": view_cart(user), "order": placed["data"]}

    if not openai_key():
        reply = copy["missingKey"]
        add_message(thread.id, "assistant", reply)
        return JSONResponse({"reply": reply, "traces": [], "cart": cart}, status_code=503)

    if not stream:
        result = complete_clear_order(user, text, await run_genie_turn(user, history, False))
        persist_preview(thread.id, result["traces"])
        add_message(thread.id, "assistant", result["text"], result["traces"])
        return {
            "reply": result["text"],
            "traces": result["traces"],
            "cart": result["cart"],
            "usage": result["usage"],
            "order": placed_order_from_traces(result["traces"]),
        }

    async def event_stream():
        try:
            result = complete_clear_order(user, text, await run_genie_turn(user, history, False))
            for trace in result["traces"]:
                yield f"data: {json.dumps({'type': 'tool-call', 'name': trace['name'], 'args': trace['args']})}\n\n"
                yield f"data: {json.dumps({'type': 'tool-result', 'name': trace['name'], 'result': trace['result']})}\n\n"
                yield f"data: {json.dumps({'type': 'cart', 'cart': view_cart(user)})}\n\n"
            yield f"data: {json.dumps({'type': 'text', 'delta': result['text']})}\n\n"
            persist_preview(thread.id, result["traces"])
            add_message(thread.id, "assistant", result["text"], result["traces"])
            yield f"data: {json.dumps({'type': 'done', 'reply': result['text'], 'traces': result['traces'], 'cart': view_cart(user), 'usage': result['usage'], 'order': placed_order_from_traces(result['traces'])})}\n\n"
        except Exception as error:
            yield f"data: {json.dumps({'type': 'error', 'error': str(error) or copy['chatFailed']})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform"})


def placed_order_from_traces(traces: list) -> dict | None:
    for trace in reversed(traces):
        result = trace.get("result")
        if trace.get("name") == "place_order" and not trace.get("isError") and isinstance(result, dict) and result.get("order_id"):
            return result
    return None


def persist_preview(thread_id: str, traces: list) -> None:
    if placed_order_from_traces(traces):
        set_pending_confirmation(thread_id, None, False)
        return
    last_cart_event = next(
        (
            trace
            for trace in reversed(traces)
            if trace.get("name") in {"add_to_cart", "preview_order"} and not trace.get("isError")
        ),
        None,
    )
    if last_cart_event and last_cart_event.get("name") == "add_to_cart":
        set_pending_confirmation(thread_id, None, False)
        return
    preview = last_cart_event if last_cart_event and last_cart_event.get("name") == "preview_order" else None
    result = preview.get("result") if preview else None
    if isinstance(result, dict) and result.get("confirmation_id"):
        cart = result.get("cart") or {}
        set_pending_confirmation(thread_id, result["confirmation_id"], bool(cart.get("needs_high_value_confirm")))
