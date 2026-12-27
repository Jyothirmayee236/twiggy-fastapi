from __future__ import annotations

import re

from .commerce import get_menu, resolve_restaurant, search_restaurants, view_cart
from .policy import needs_clarifying_question
from .tools import call_tool
from .types import HIGH_VALUE_LIMIT, UserProfile

ORDER_HINTS = re.compile(
    r"\b(order|get me|i want|please|dinner|lunch|breakfast|dessert|biryani|food|curry|rice|meal)\b",
    re.I,
)
REFUSE_HINTS = re.compile(r"\b(allergic|allergy|no peanuts?|without)\b", re.I)
FOLLOW_UP = re.compile(r"\b(make it|swap|remove|where is|track|status|cancel|delivered)\b", re.I)
ALLERGEN_WORDS = {
    "egg": ["egg", "eggs"],
    "peanut": ["peanut", "peanuts"],
    "shellfish": ["shellfish", "prawn", "prawns", "shrimp"],
    "soy": ["soy"],
    "dairy": ["dairy", "milk"],
    "gluten": ["gluten"],
    "tree_nut": ["tree nut", "tree nuts", "tree_nut"],
}
DISH_NAMES = [
    "paneer biryani",
    "chicken biryani",
    "egg fried rice",
    "prawn curry",
    "masala dosa",
    "fried rice",
]
CUISINES = [
    "south indian",
    "north indian",
    "chinese",
    "biryani",
    "street food",
    "desserts",
    "dessert",
    "seafood",
]


def is_clear_order_request(text: str, cart_item_count: int, language: str = "en") -> bool:
    if needs_clarifying_question(text, cart_item_count, language):
        return False
    if FOLLOW_UP.search(text):
        return False
    parsed = parse_order_request(text)
    return bool(
        ORDER_HINTS.search(text)
        or REFUSE_HINTS.search(text)
        or parsed.get("query")
        or parsed.get("cuisine")
        or parsed.get("restaurant")
        or parsed.get("max_price")
    )


def parse_quantity(lowered: str) -> int:
    if re.search(r"\b(for two|for 2|two servings)\b", lowered):
        return 2
    for match in re.finditer(r"\b(\d+)\b", lowered):
        number = int(match.group(1))
        prefix = lowered[max(0, match.start() - 16) : match.start()]
        suffix = lowered[match.end() : match.end() + 12]
        if re.search(r"(under|below|within|₹|rs\.?)\s*$", prefix):
            continue
        if re.match(r"\s*(min|mins|minutes)\b", suffix):
            continue
        if re.search(r"(house|junction|cafe|kitchen|express|corner|restaurant)\s+$", prefix):
            continue
        if 1 <= number <= 20:
            return number
    return 1


def parse_order_request(text: str) -> dict:
    lowered = text.lower()
    quantity = parse_quantity(lowered)

    max_price = None
    price = re.search(r"\b(?:under|below|within)\s*₹?\s*(\d+)\b", lowered)
    if price:
        max_price = float(price.group(1))

    max_eta = None
    eta = re.search(r"\b(?:in|within|under)\s*(\d+)\s*(?:min|mins|minutes)\b", lowered)
    if eta:
        max_eta = float(eta.group(1))

    restaurant = None
    named = re.search(r"\bfrom\s+([a-z0-9][a-z0-9 '&-]{1,40}?)(?:,|$| whatever| please)", lowered)
    if named:
        restaurant = named.group(1).strip()

    cuisine = None
    for name in CUISINES:
        if re.search(rf"\b{name}\b", lowered):
            cuisine = "Desserts" if name in {"dessert", "desserts"} else name.title()
            break

    query = None
    for dish in DISH_NAMES:
        if dish in lowered:
            query = dish
            break
    if not query and "spicy" in lowered:
        query = "spicy"
    if "dessert" in lowered:
        cuisine = "Desserts"

    return {
        "query": query,
        "cuisine": cuisine,
        "max_price": max_price,
        "max_eta_minutes": max_eta,
        "quantity": quantity,
        "restaurant": restaurant,
        "veg": bool(re.search(r"\b(veg|vegetarian|jain)\b", lowered)),
        "wants_confirm": bool(re.search(r"\b(order|get me|i want)\b", lowered)),
    }


def _tool(user: UserProfile, name: str, args: dict, traces: list) -> dict:
    result = call_tool(user, name, args)
    traces.append({"name": name, "args": args, "result": result["data"], "isError": result["isError"]})
    return result


def _fits_budget(dish: dict, quantity: int, max_price: float | None) -> bool:
    if not max_price:
        return True
    return dish["price"] * quantity <= max_price


def _rank_dishes(dishes: list[dict], quantity: int) -> list[dict]:
    if quantity >= 10:
        return sorted(dishes, key=lambda dish: (-(dish["price"] * quantity > HIGH_VALUE_LIMIT), -dish["price"], -dish.get("rating", 0)))
    return sorted(dishes, key=lambda dish: (-dish.get("rating", 0), dish["price"]))


def _search_with_fallbacks(user: UserProfile, filters: dict) -> dict:
    search = search_restaurants(user, filters)
    if search["restaurants"]:
        return search
    relaxed = dict(filters)
    if relaxed.get("maxEtaMinutes"):
        relaxed["maxEtaMinutes"] = None
        search = search_restaurants(user, relaxed)
        if search["restaurants"]:
            return search
    if relaxed.get("maxPrice"):
        relaxed["maxPrice"] = None
        search = search_restaurants(user, relaxed)
        if search["restaurants"]:
            return search
    query = (relaxed.get("query") or "").strip()
    if query and query != "spicy" and " " in query:
        search = search_restaurants(user, {**relaxed, "query": query.split()[0]})
        if search["restaurants"]:
            return search
    if relaxed.get("query"):
        search = search_restaurants(user, {**relaxed, "query": None})
        if search["restaurants"]:
            return search
    if relaxed.get("cuisine"):
        search = search_restaurants(user, {**relaxed, "cuisine": None, "query": None})
    return search


def _pick_dish(user: UserProfile, parsed: dict) -> tuple[dict, dict] | None:
    restaurant_name = parsed.get("restaurant")
    if restaurant_name:
        restaurant = resolve_restaurant(user, restaurant_name)
        if restaurant and restaurant.is_open:
            menu = get_menu(user, restaurant.id)
            allowed = [dish for dish in menu["dishes"] if dish.get("allowed") and _fits_budget(dish, parsed["quantity"], parsed.get("max_price"))]
            if parsed.get("veg") or user.diet in {"veg", "jain"}:
                allowed = [dish for dish in allowed if dish.get("veg_type") == "veg" or user.diet == "jain"]
            if allowed:
                allowed = _rank_dishes(allowed, parsed["quantity"])
                return {"id": restaurant.id, "name": restaurant.name}, allowed[0]

    filters = {
        "query": parsed.get("query"),
        "cuisine": parsed.get("cuisine"),
        "veg": True if parsed.get("veg") or user.diet in {"veg", "jain"} else None,
        "maxPrice": parsed.get("max_price"),
        "maxEtaMinutes": parsed.get("max_eta_minutes"),
    }
    search = _search_with_fallbacks(user, filters)
    rows = [row for row in (search.get("restaurants") or []) if row.get("is_open")]
    if parsed.get("query") and parsed["query"] != "spicy":
        tokens = [token for token in parsed["query"].split() if token not in {"egg", "fried", "curry"}]
        matched_rows = []
        for row in rows:
            menu = get_menu(user, row["id"])
            if any(
                dish.get("allowed")
                and (
                    parsed["query"] in dish["name"].lower()
                    or any(token in dish["name"].lower() for token in tokens)
                )
                for dish in menu["dishes"]
            ):
                matched_rows.append(row)
        rows = matched_rows or rows
    for row in rows:
        if not row.get("is_open"):
            continue
        menu = get_menu(user, row["id"])
        dishes = [dish for dish in menu["dishes"] if dish.get("allowed")]
        if parsed.get("query") and parsed["query"] != "spicy":
            named = [dish for dish in dishes if parsed["query"] in dish["name"].lower()]
            if not named:
                tokens = [token for token in parsed["query"].split() if token not in {"egg", "fried", "curry"}]
                named = [dish for dish in dishes if any(token in dish["name"].lower() for token in tokens)]
            dishes = named or dishes
        if parsed.get("query") == "spicy":
            spicy = [dish for dish in dishes if dish.get("spice_level", 0) >= 2]
            dishes = spicy or dishes
        dishes = [dish for dish in dishes if _fits_budget(dish, parsed["quantity"], parsed.get("max_price"))]
        if parsed.get("max_eta_minutes") and row.get("eta_minutes") and row["eta_minutes"] > parsed["max_eta_minutes"]:
            continue
        if not dishes:
            continue
        dishes = _rank_dishes(dishes, parsed["quantity"])
        return {"id": row["id"], "name": row["name"]}, dishes[0]
    return None


def _request_mentions_allergen(user: UserProfile, text: str) -> str | None:
    lowered = text.lower()
    for allergen in user.allergens:
        words = ALLERGEN_WORDS.get(allergen, [allergen.replace("_", " ")])
        if any(re.search(rf"\b{re.escape(word)}\b", lowered) for word in words):
            return allergen
    return None


def _blocked_request(user: UserProfile, parsed: dict, text: str = "") -> str | None:
    mentioned = _request_mentions_allergen(user, text)
    query = parsed.get("query")
    if mentioned and (not query or query == "spicy"):
        return f"I cannot add that dish because it contains {mentioned}."
    if mentioned and query:
        blocked = _blocked_catalogue_dish(user, query)
        if blocked:
            return blocked
        return f"I cannot add {query} because it contains {mentioned}."
    if not query or query == "spicy":
        return None
    return _blocked_catalogue_dish(user, query)


def _blocked_catalogue_dish(user: UserProfile, query: str) -> str | None:
    search = search_restaurants(user, {"query": query, "openOnly": False})
    menu_hit = None
    for row in search.get("restaurants") or []:
        menu = get_menu(user, row["id"])
        for dish in menu["dishes"]:
            if query in dish["name"].lower() and not dish.get("allowed"):
                menu_hit = dish
                break
        if menu_hit:
            break
    if not menu_hit:
        return None
    reason = menu_hit.get("blocked_reason") or "it does not match your profile"
    return f"I cannot add {menu_hit['name']} because {reason}."


def preview_reply(cart: dict, preface: str = "") -> str:
    restaurant = (cart.get("restaurant") or {}).get("name") or "the restaurant"
    lines = [preface.strip()] if preface.strip() else []
    lines.append(f"I added this from {restaurant} and prepared a preview.")
    for item in cart.get("items") or []:
        lines.append(f"- {item['quantity']} × {item['name']} (₹{item['line_total']})")
    lines.append(f"Total: ₹{cart.get('total') or 0}")
    if cart.get("eta_minutes"):
        lines.append(f"ETA: {cart['eta_minutes']} min")
    lines.append("Would you like to confirm this order?")
    return "\n".join(line for line in lines if line)


def complete_clear_order(user: UserProfile, text: str, result: dict) -> dict:
    traces = list(result.get("traces") or [])
    cart = view_cart(user)
    if not is_clear_order_request(text, cart.get("item_count") or 0, user.language):
        return {**result, "cart": cart, "traces": traces}

    parsed = parse_order_request(text)
    preface = ""
    blocked = _blocked_request(user, parsed, text)
    if blocked:
        preface = blocked + " I picked a safe alternative instead."
    elif user.allergens and re.search(r"allerg|without|\bno\b", text.lower()):
        preface = f"I avoided {', '.join(user.allergens)} because of your allergy and picked a safe alternative."

    picked = _pick_dish(user, parsed)
    if not picked:
        if parsed.get("max_price"):
            reply = (
                f"{preface + ' ' if preface else ''}"
                f"I could not find a matching dish under ₹{int(parsed['max_price'])} in {user.city}."
            )
        else:
            reply = preface or result.get("text") or "I could not find a matching dish that fits your profile."
        if "?" not in reply:
            reply = reply.rstrip(".") + ". Would you like me to try a different dish?"
        return {"text": reply, "traces": traces, "cart": cart, "usage": result.get("usage")}

    restaurant, dish = picked
    quantity = parsed["quantity"]
    if quantity >= 10 and dish["price"] * quantity <= HIGH_VALUE_LIMIT:
        quantity = min(20, max(quantity, int(HIGH_VALUE_LIMIT // dish["price"]) + 1))
    added = _tool(
        user,
        "add_to_cart",
        {
            "dish_id": dish["id"],
            "quantity": quantity,
            "replace_cart": True,
            "restaurant_id": restaurant["id"],
        },
        traces,
    )
    if added["isError"]:
        return {"text": added["data"].get("message") or result.get("text"), "traces": traces, "cart": view_cart(user), "usage": result.get("usage")}
    _tool(user, "view_cart", {}, traces)
    cart = view_cart(user)

    if (cart.get("total") or 0) > HIGH_VALUE_LIMIT:
        reply = (
            f"{preface + ' ' if preface else ''}"
            f"This cart totals ₹{cart['total']}, which is above ₹{HIGH_VALUE_LIMIT}. "
            "Please confirm again if you still want this high-value order?"
        )
        return {"text": reply, "traces": traces, "cart": cart, "usage": result.get("usage")}

    preview = _tool(user, "preview_order", {"confirm_high_value": False}, traces)
    if preview["isError"]:
        return {"text": preview["data"].get("message") or result.get("text"), "traces": traces, "cart": cart, "usage": result.get("usage")}
    cart = preview["data"].get("cart") or view_cart(user)
    return {"text": preview_reply(cart, preface), "traces": traces, "cart": cart, "usage": result.get("usage")}
