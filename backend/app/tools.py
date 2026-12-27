from __future__ import annotations

from contextvars import ContextVar

from .commerce import (
    add_to_cart,
    cancel_order,
    get_menu,
    place_order,
    preview_order,
    search_restaurants,
    track_order,
    view_cart,
)
from .guardrails import GuardrailError
from .types import UserProfile

current_user: ContextVar[UserProfile | None] = ContextVar("current_user", default=None)
current_traces: ContextVar[list | None] = ContextVar("current_traces", default=None)


def require_user() -> UserProfile:
    user = current_user.get()
    if not user:
        raise GuardrailError("UNAUTHORIZED", "Valid bearer token required.")
    return user


def execute_tool(user: UserProfile, name: str, args: dict) -> dict:
    if name == "search_restaurants":
        return search_restaurants(
            user,
            {
                "query": args.get("query"),
                "cuisine": args.get("cuisine"),
                "veg": args.get("veg"),
                "maxPrice": args.get("max_price"),
                "minRating": args.get("min_rating"),
                "maxEtaMinutes": args.get("max_eta_minutes"),
            },
        )
    if name == "get_menu":
        return get_menu(user, str(args.get("restaurant_id")))
    if name == "add_to_cart":
        restaurant_id = args.get("restaurant_id")
        return add_to_cart(
            user,
            str(args.get("dish_id")),
            int(args.get("quantity") if args.get("quantity") is not None else 1),
            bool(args.get("replace_cart")),
            str(restaurant_id) if restaurant_id else None,
        )
    if name == "view_cart":
        return view_cart(user)
    if name == "preview_order":
        return preview_order(user, bool(args.get("confirm_high_value")))
    if name == "place_order":
        return place_order(user, str(args.get("confirmation_id")), bool(args.get("confirm_high_value")))
    if name == "track_order":
        return track_order(user, str(args.get("order_id")))
    if name == "cancel_order":
        return cancel_order(user, str(args.get("order_id")))
    raise GuardrailError("UNKNOWN_TOOL", f"Unknown tool {name}")


def call_tool(user: UserProfile, name: str, args: dict) -> dict:
    try:
        data = execute_tool(user, name, args)
        result = {"isError": False, "data": data, "text": str(data)}
    except Exception as error:
        message = str(error)
        code = error.code if isinstance(error, GuardrailError) else "ERROR"
        data = {"ok": False, "code": code, "message": message}
        result = {"isError": True, "data": data, "text": str(data)}
    traces = current_traces.get()
    if traces is not None:
        traces.append({"name": name, "args": args, "result": result["data"], "isError": result["isError"]})
    return result
