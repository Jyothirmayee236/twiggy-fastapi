from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .crypto import hash_cart, new_id
from .db import session
from .eta import delivery_eta_minutes, travel_minutes
from .guardrails import GuardrailError, allergen_conflict, assert_dish_allowed, diet_allows, sanitize_untrusted_text
from .models import Cart, CartItem, DishRow, Order, OrderItem, OrderPreview, PreferenceMemory, RestaurantRow
from .simulator import can_cancel, simulated_status
from .types import HIGH_VALUE_LIMIT, PREVIEW_TTL_MS, Dish, Restaurant, UserProfile

KNOWN_CUISINES = [
    "south indian",
    "north indian",
    "chinese",
    "biryani",
    "street food",
    "healthy",
    "desserts",
    "seafood",
]
VEG_WORDS = {"veg", "vegetarian", "veggie", "jain"}
SPICY_WORDS = {"spicy", "spice", "hot"}
HEALTHY_WORDS = {"healthy", "haelthy", "helathy", "health", "tasty"}
SEARCH_STOP_WORDS = {
    "a", "an", "the", "and", "or", "for", "with", "under", "below", "from", "show", "me", "want",
    "please", "some", "any", "food", "options", "option", "dish", "dishes", "restaurant", "restaurants",
    "rupees", "rs", "inr", "minutes", "mins", "arrive", "delivery", "order", "lunch", "dinner",
    "breakfast", "snack", "meal", "meals", "light", "quick", "hungry", "today", "tonight", "get",
    "need", "allowed", "safe",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def map_restaurant(row: RestaurantRow) -> Restaurant:
    return Restaurant(
        id=row.id,
        name=row.name,
        city=row.city,
        cuisine=row.cuisine,
        description=row.description,
        lat=row.lat,
        lng=row.lng,
        rating=row.rating,
        open_hours=row.open_hours,
        is_open=row.is_open,
        price_band=row.price_band,
    )


def map_dish(row: DishRow) -> Dish:
    return Dish(
        id=row.id,
        restaurant_id=row.restaurant_id,
        name=row.name,
        veg_type=row.veg_type,
        jain_friendly=row.jain_friendly,
        spice_level=row.spice_level,
        allergens=row.allergens or [],
        price=row.price,
        prep_minutes=row.prep_minutes,
        rating=row.rating,
    )


def get_restaurant(restaurant_id: str) -> Restaurant | None:
    db = session()
    try:
        row = db.get(RestaurantRow, restaurant_id)
        return map_restaurant(row) if row else None
    finally:
        db.close()


def get_dish(dish_id: str) -> Dish | None:
    db = session()
    try:
        row = db.get(DishRow, dish_id)
        return map_dish(row) if row else None
    finally:
        db.close()


def pad_catalog_id(value: str, prefix: str, width: int) -> str:
    trimmed = value.strip()
    if re.match(rf"^{prefix}\d+$", trimmed, re.I):
        return f"{prefix}{trimmed[1:].zfill(width)}"
    if re.match(r"^\d+$", trimmed):
        return f"{prefix}{trimmed.zfill(width)}"
    return trimmed


def resolve_restaurant(user: UserProfile, restaurant_id_or_name: str) -> Restaurant | None:
    raw = restaurant_id_or_name.strip()
    padded = pad_catalog_id(raw, "R", 3)
    direct = get_restaurant(raw) or (get_restaurant(padded) if padded != raw else None)
    if direct:
        return direct if direct.city == user.city else None
    db = session()
    try:
        rows = db.scalars(select(RestaurantRow).where(RestaurantRow.city == user.city)).all()
        needle = re.sub(rf"\b{re.escape(user.city.lower())}\b", " ", raw.lower())
        needle = re.sub(r"\s+", " ", needle).strip()
        if not needle:
            return None
        match = next((row for row in rows if row.name.lower() == needle), None) or next(
            (row for row in rows if needle in row.name.lower() or row.name.lower() in needle),
            None,
        )
        if not match:
            stem = re.sub(r"\s+\d+$", "", needle).strip()
            if stem and stem != needle:
                match = next((row for row in rows if row.name.lower().startswith(stem)), None)
        if not match:
            number = re.search(r"(\d+)$", needle)
            if number:
                numbered = [row for row in rows if row.name.endswith(f" {number.group(1)}")]
                match = next((row for row in numbered if row.is_open), None) or (numbered[0] if numbered else None)
        return map_restaurant(match) if match else None
    finally:
        db.close()


def _dish_name_rank(name: str, needle: str) -> int:
    lowered = name.lower()
    if lowered == needle:
        return 0
    if lowered.startswith(needle):
        return 1
    if needle in lowered:
        return 2
    return 9


def resolve_dish(user: UserProfile, dish_id_or_name: str, restaurant_id: str | None = None) -> Dish | None:
    raw = dish_id_or_name.strip()
    padded = pad_catalog_id(raw, "D", 4)
    direct = get_dish(raw) or (get_dish(padded) if padded != raw else None)
    if direct:
        if restaurant_id and direct.restaurant_id != restaurant_id:
            return resolve_dish(user, direct.name, restaurant_id)
        return direct
    db = session()
    try:
        restaurant_rows = db.scalars(select(RestaurantRow).where(RestaurantRow.city == user.city)).all()
        if restaurant_id:
            allowed_ids = {row.id for row in restaurant_rows if row.id == restaurant_id}
        else:
            allowed_ids = {row.id for row in restaurant_rows if row.is_open}
        dish_rows = db.scalars(select(DishRow)).all()
        needle = raw.lower()
        matches = [
            map_dish(row)
            for row in dish_rows
            if row.restaurant_id in allowed_ids and needle in row.name.lower() and diet_allows(user.diet, map_dish(row))
        ]
        matches.sort(key=lambda dish: (_dish_name_rank(dish.name, needle), -dish.rating, dish.price))
        return matches[0] if matches else None
    finally:
        db.close()


def resolve_cart_dish(user: UserProfile, dish_id_or_name: str) -> Dish | None:
    raw = dish_id_or_name.strip()
    padded = pad_catalog_id(raw, "D", 4)
    cart = view_cart(user)
    for item in cart["items"]:
        if item["dish_id"] in {raw, padded} or item["name"].lower() == raw.lower() or raw.lower() in item["name"].lower():
            return get_dish(item["dish_id"])
    return None


def interpret_search_filters(filters: dict) -> dict:
    query = (filters.get("query") or "").strip()
    cuisine = (filters.get("cuisine") or "").strip()
    veg = bool(filters.get("veg"))
    min_spice = None
    cuisine_key = cuisine.lower()
    if cuisine_key in VEG_WORDS:
        veg = True
        cuisine = ""
    elif cuisine_key in SPICY_WORDS:
        min_spice = 2
        cuisine = ""
    elif cuisine_key in HEALTHY_WORDS:
        cuisine = ""
    elif cuisine and cuisine_key not in KNOWN_CUISINES:
        query = " ".join(part for part in [query, cuisine] if part)
        cuisine = ""
    tokens = [token for token in re.split(r"[^a-z0-9]+", f"{query} {cuisine}".lower()) if token]
    if any(token in VEG_WORDS for token in tokens):
        veg = True
    if any(token in SPICY_WORDS for token in tokens):
        min_spice = 2
    query_tokens = [
        token
        for token in re.split(r"[^a-z0-9]+", query.lower())
        if token
        and token not in SEARCH_STOP_WORDS
        and token not in VEG_WORDS
        and token not in SPICY_WORDS
        and token not in HEALTHY_WORDS
        and not token.isdigit()
    ]
    if cuisine.lower() == "healthy" and query_tokens:
        cuisine = ""
    return {
        "query": " ".join(query_tokens),
        "cuisine": cuisine.lower() if cuisine else "",
        "veg": veg,
        "minSpice": min_spice,
        "maxPrice": filters.get("maxPrice"),
        "minRating": filters.get("minRating"),
        "maxEtaMinutes": filters.get("maxEtaMinutes"),
        "openOnly": filters.get("openOnly"),
    }


def normalize_search_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def text_matches(haystack: str, query: str) -> bool:
    if not query:
        return True
    hay = normalize_search_text(haystack)
    needle = normalize_search_text(query)
    if not needle:
        return True
    if needle in hay:
        return True
    tokens = [token for token in needle.split() if token]
    return bool(tokens) and all(token in hay for token in tokens)


def search_restaurants(user: UserProfile, filters: dict | None = None) -> dict:
    filters = filters or {}
    db = session()
    try:
        restaurant_rows = db.scalars(select(RestaurantRow).where(RestaurantRow.city == user.city)).all()
        dish_rows = db.scalars(select(DishRow)).all()
    finally:
        db.close()
    dishes_by_restaurant: dict[str, list[Dish]] = {}
    for row in dish_rows:
        dish = map_dish(row)
        dishes_by_restaurant.setdefault(dish.restaurant_id, []).append(dish)

    interpreted = interpret_search_filters(filters)
    results = []
    for row in restaurant_rows:
        restaurant = map_restaurant(row)
        if interpreted["openOnly"] is not False and not restaurant.is_open:
            named_match = bool(interpreted["query"]) and text_matches(restaurant.name.lower(), interpreted["query"])
            if not named_match:
                continue
        if interpreted["cuisine"] and restaurant.cuisine.lower() != interpreted["cuisine"]:
            continue
        if interpreted["minRating"] and restaurant.rating < interpreted["minRating"]:
            continue
        full_menu = dishes_by_restaurant.get(restaurant.id, [])
        menu = []
        for dish in full_menu:
            if not diet_allows(user.diet, dish):
                continue
            if allergen_conflict(user.allergens, dish.allergens):
                continue
            if interpreted["veg"] and dish.veg_type != "veg":
                continue
            if interpreted["maxPrice"] and dish.price > interpreted["maxPrice"]:
                continue
            if interpreted["minSpice"] and dish.spice_level < interpreted["minSpice"]:
                continue
            menu.append(dish)
        if not menu:
            continue
        dish_text = " ".join(dish.name for dish in full_menu)
        haystack = f"{restaurant.name} {restaurant.cuisine} {dish_text}".lower()
        if not text_matches(haystack, interpreted["query"]):
            continue
        matching_menu = (
            [
                dish
                for dish in menu
                if text_matches(dish.name.lower(), interpreted["query"])
                or text_matches(f"{restaurant.name} {restaurant.cuisine}".lower(), interpreted["query"])
            ]
            if interpreted["query"]
            else menu
        )
        blocked_matches = (
            [
                dish
                for dish in full_menu
                if text_matches(dish.name.lower(), interpreted["query"]) and not any(allowed.id == dish.id for allowed in menu)
            ]
            if interpreted["query"]
            else []
        )
        visible_menu = matching_menu or menu
        fastest_prep = min(dish.prep_minutes for dish in visible_menu)
        eta = delivery_eta_minutes(fastest_prep, restaurant.lat, restaurant.lng, user.lat, user.lng)
        if interpreted["maxEtaMinutes"] and eta > interpreted["maxEtaMinutes"]:
            continue
        results.append(
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": restaurant.rating,
                "is_open": restaurant.is_open,
                "price_band": restaurant.price_band,
                "eta_minutes": eta,
                "travel_minutes": travel_minutes(restaurant.lat, restaurant.lng, user.lat, user.lng),
                "matching_dishes": len(visible_menu),
                "blocked_matches": [dish.name for dish in blocked_matches[:5]],
                "sample_dishes": [
                    {
                        "id": dish.id,
                        "name": dish.name,
                        "price": dish.price,
                        "spice_level": dish.spice_level,
                        "veg_type": dish.veg_type,
                    }
                    for dish in visible_menu[:5]
                ],
                "description": sanitize_untrusted_text(restaurant.description),
                "description_untrusted": True,
            }
        )
    results.sort(key=lambda item: (-item["rating"], item["eta_minutes"]))
    if not results and interpreted["cuisine"] and (filters.get("query") or interpreted["query"]):
        retry = dict(filters)
        retry["cuisine"] = None
        return search_restaurants(user, retry)
    if not results and interpreted["maxPrice"]:
        retry = dict(filters)
        retry["maxPrice"] = None
        return search_restaurants(user, retry)
    return {"city": user.city, "count": len(results), "restaurants": results[:20]}


def get_menu(user: UserProfile, restaurant_id: str) -> dict:
    restaurant = resolve_restaurant(user, restaurant_id)
    if not restaurant:
        raise GuardrailError("NOT_FOUND", f"Restaurant {restaurant_id} was not found.")
    db = session()
    try:
        rows = db.scalars(select(DishRow).where(DishRow.restaurant_id == restaurant.id)).all()
    finally:
        db.close()
    menu = []
    for row in rows:
        dish = map_dish(row)
        diet_ok = diet_allows(user.diet, dish)
        allergen_hits = allergen_conflict(user.allergens, dish.allergens)
        menu.append(
            {
                "id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "price": dish.price,
                "prep_minutes": dish.prep_minutes,
                "rating": dish.rating,
                "allowed": diet_ok and not allergen_hits,
                "blocked_reason": None
                if diet_ok and not allergen_hits
                else (f"Does not match {user.diet} diet" if not diet_ok else f"Contains {', '.join(allergen_hits)}"),
            }
        )
    prep_values = [item["prep_minutes"] for item in menu] or [30]
    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": restaurant.rating,
            "is_open": restaurant.is_open,
            "open_hours": restaurant.open_hours,
            "eta_minutes": delivery_eta_minutes(min(prep_values), restaurant.lat, restaurant.lng, user.lat, user.lng),
            "description": sanitize_untrusted_text(restaurant.description),
            "description_untrusted": True,
        },
        "dishes": menu,
    }


def _load_cart_rows(user_id: str):
    db = session()
    try:
        cart = db.get(Cart, user_id)
        items = db.scalars(select(CartItem).where(CartItem.user_id == user_id)).all()
        return cart, items
    finally:
        db.close()


def view_cart(user: UserProfile) -> dict:
    cart, items = _load_cart_rows(user.id)
    detailed = []
    total = 0
    max_prep = 0
    for item in items:
        dish = get_dish(item.dish_id)
        if not dish:
            continue
        line = dish.price * item.quantity
        total += line
        max_prep = max(max_prep, dish.prep_minutes)
        detailed.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": item.quantity,
                "unit_price": dish.price,
                "line_total": line,
                "veg_type": dish.veg_type,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
            }
        )
    item_restaurant_id = get_dish(items[0].dish_id).restaurant_id if items and get_dish(items[0].dish_id) else None
    if item_restaurant_id and (not cart or cart.restaurant_id != item_restaurant_id):
        db = session()
        try:
            row = db.get(Cart, user.id)
            if row:
                row.restaurant_id = item_restaurant_id
                row.updated_at = _now()
                db.commit()
        finally:
            db.close()
        cart, items = _load_cart_rows(user.id)
    restaurant = get_restaurant(item_restaurant_id) if item_restaurant_id else (get_restaurant(cart.restaurant_id) if cart and cart.restaurant_id else None)
    if restaurant and restaurant.city != user.city:
        clear_cart(user.id)
        return view_cart(user)
    eta = (
        delivery_eta_minutes(max_prep, restaurant.lat, restaurant.lng, user.lat, user.lng)
        if restaurant and detailed
        else None
    )
    return {
        "restaurant": {"id": restaurant.id, "name": restaurant.name, "is_open": restaurant.is_open} if restaurant else None,
        "items": detailed,
        "item_count": sum(item["quantity"] for item in detailed),
        "total": total,
        "eta_minutes": eta,
        "address": user.address,
        "budget": user.budget,
        "over_budget": total > user.budget,
        "needs_high_value_confirm": total > HIGH_VALUE_LIMIT,
    }


def add_to_cart(
    user: UserProfile,
    dish_id: str,
    quantity: int,
    replace_cart: bool = False,
    restaurant_id: str | None = None,
) -> dict:
    if not isinstance(quantity, int) or quantity < 0 or quantity > 20:
        raise GuardrailError("INVALID_QUANTITY", "Quantity must be an integer from 0 to 20.")
    cart_snapshot = view_cart(user)
    cart_restaurant_id = cart_snapshot["restaurant"]["id"] if cart_snapshot.get("restaurant") else None
    named_restaurant = resolve_restaurant(user, restaurant_id) if restaurant_id else None
    if restaurant_id and not named_restaurant:
        raise GuardrailError("NOT_FOUND", f"Restaurant {restaurant_id} was not found in {user.city}.")
    scope_restaurant_id = named_restaurant.id if named_restaurant else cart_restaurant_id
    if quantity == 0:
        dish = resolve_cart_dish(user, dish_id) or get_dish(dish_id) or resolve_dish(user, dish_id, scope_restaurant_id)
        if not dish or not any(item["dish_id"] == dish.id for item in cart_snapshot["items"]):
            raise GuardrailError("NOT_IN_CART", f"{dish_id} is not in your cart.")
    else:
        padded = pad_catalog_id(dish_id, "D", 4)
        dish = get_dish(dish_id) or get_dish(padded) or resolve_dish(user, dish_id, scope_restaurant_id)
        if dish and named_restaurant and dish.restaurant_id != named_restaurant.id:
            dish = resolve_dish(user, dish.name, named_restaurant.id)
    if not dish:
        raise GuardrailError("NOT_FOUND", f"Dish {dish_id} was not found.")
    restaurant = get_restaurant(dish.restaurant_id)
    if not restaurant:
        raise GuardrailError("NOT_FOUND", "Restaurant was not found.")
    if restaurant.city != user.city:
        local_dish = resolve_dish(user, dish.name)
        local_restaurant = get_restaurant(local_dish.restaurant_id) if local_dish else None
        if not local_dish or not local_restaurant or local_restaurant.city != user.city:
            raise GuardrailError(
                "CITY_MISMATCH",
                f"{restaurant.name} is in {restaurant.city}, but your profile city is {user.city}.",
            )
        dish = local_dish
        restaurant = local_restaurant
    if not restaurant.is_open:
        raise GuardrailError("RESTAURANT_CLOSED", f"{restaurant.name} is closed and cannot take orders.")
    if quantity > 0:
        assert_dish_allowed(user, dish)

    cart, items = _load_cart_rows(user.id)
    db = session()
    try:
        items = list(db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all())
        cart = db.get(Cart, user.id)
        if quantity > 0 and replace_cart and cart and cart.restaurant_id and cart.restaurant_id != restaurant.id and items:
            for item in items:
                db.delete(item)
            items = []
        elif quantity > 0 and cart and cart.restaurant_id and cart.restaurant_id != restaurant.id and items:
            raise GuardrailError(
                "CART_RESTAURANT_MISMATCH",
                f"Your cart already has items from another restaurant. Clear it or set replace_cart=true before ordering from {restaurant.name}.",
            )
        existing = next((item for item in items if item.dish_id == dish.id), None)
        if quantity == 0:
            if existing:
                db.delete(existing)
        elif existing:
            existing.quantity = quantity
        else:
            db.add(CartItem(id=new_id("ci_"), user_id=user.id, dish_id=dish.id, quantity=quantity))
        db.flush()
        remaining = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
        remaining_dish = get_dish(remaining[0].dish_id) if remaining else None
        next_restaurant_id = remaining_dish.restaurant_id if remaining_dish else None
        if not cart:
            db.add(Cart(user_id=user.id, restaurant_id=next_restaurant_id, updated_at=_now()))
        else:
            cart.restaurant_id = next_restaurant_id
            cart.updated_at = _now()
        db.commit()
    finally:
        db.close()
    return view_cart(user)


def clear_cart(user_id: str) -> None:
    db = session()
    try:
        for item in db.scalars(select(CartItem).where(CartItem.user_id == user_id)).all():
            db.delete(item)
        cart = db.get(Cart, user_id)
        if cart:
            cart.restaurant_id = None
            cart.updated_at = _now()
        db.commit()
    finally:
        db.close()


def preview_order(user: UserProfile, confirm_high_value: bool = False) -> dict:
    cart = view_cart(user)
    if not cart["items"] or not cart["restaurant"]:
        raise GuardrailError("EMPTY_CART", "Your cart is empty.")
    restaurant = get_restaurant(cart["restaurant"]["id"])
    if not restaurant or not restaurant.is_open:
        raise GuardrailError("RESTAURANT_CLOSED", "This restaurant is closed and cannot take orders.")
    if restaurant.city != user.city:
        raise GuardrailError("CITY_MISMATCH", f"{restaurant.name} is in {restaurant.city}, but your profile city is {user.city}.")
    for item in cart["items"]:
        dish = get_dish(item["dish_id"])
        if dish:
            assert_dish_allowed(user, dish)
    if cart["total"] > HIGH_VALUE_LIMIT and not confirm_high_value:
        raise GuardrailError(
            "HIGH_VALUE_CONFIRM_REQUIRED",
            f"This cart totals ₹{cart['total']}, which is above ₹{HIGH_VALUE_LIMIT}. Ask the user to confirm the high-value order, then call preview_order with confirm_high_value=true.",
        )
    confirmation_id = new_id("cfm_")
    cart_hash = hash_cart(
        [{"dishId": item["dish_id"], "quantity": item["quantity"], "price": item["unit_price"]} for item in cart["items"]],
        user.address,
    )
    db = session()
    try:
        db.add(
            OrderPreview(
                id=confirmation_id,
                user_id=user.id,
                cart_hash=cart_hash,
                total=cart["total"],
                high_value_confirmed=confirm_high_value if cart["total"] > HIGH_VALUE_LIMIT else True,
                expires_at=_now() + timedelta(milliseconds=PREVIEW_TTL_MS),
            )
        )
        db.commit()
    finally:
        db.close()
    return {
        "confirmation_id": confirmation_id,
        "expires_in_seconds": PREVIEW_TTL_MS / 1000,
        "cart": cart,
        "message": "Show this preview to the user and wait for an explicit yes before place_order.",
    }


def place_order(user: UserProfile, confirmation_id: str, confirm_high_value: bool = False) -> dict:
    if not confirmation_id:
        raise GuardrailError("CONFIRMATION_REQUIRED", "place_order requires a confirmation_id from preview_order.")
    db = session()
    try:
        preview = db.get(OrderPreview, confirmation_id)
        if not preview or preview.user_id != user.id:
            raise GuardrailError("INVALID_CONFIRMATION", "Unknown confirmation_id. Call preview_order first.")
        if preview.used_at:
            raise GuardrailError("CONFIRMATION_USED", "This confirmation_id was already used.")
        if _aware(preview.expires_at) < _now():
            raise GuardrailError("CONFIRMATION_EXPIRED", "This confirmation_id has expired. Preview the cart again.")
        preview_hash = preview.cart_hash
        high_value_confirmed = preview.high_value_confirmed
    finally:
        db.close()

    cart = view_cart(user)
    if not cart["items"] or not cart["restaurant"]:
        raise GuardrailError("EMPTY_CART", "Your cart is empty.")
    current_hash = hash_cart(
        [{"dishId": item["dish_id"], "quantity": item["quantity"], "price": item["unit_price"]} for item in cart["items"]],
        user.address,
    )
    if current_hash != preview_hash:
        raise GuardrailError("CART_CHANGED", "The cart changed after preview. Call preview_order again.")
    if cart["total"] > HIGH_VALUE_LIMIT and not (high_value_confirmed or confirm_high_value):
        raise GuardrailError("HIGH_VALUE_CONFIRM_REQUIRED", f"Orders above ₹{HIGH_VALUE_LIMIT} need a second explicit confirmation.")
    restaurant = get_restaurant(cart["restaurant"]["id"])
    if not restaurant or not restaurant.is_open:
        raise GuardrailError("RESTAURANT_CLOSED", "This restaurant is closed and cannot take orders.")
    if restaurant.city != user.city:
        raise GuardrailError("CITY_MISMATCH", f"{restaurant.name} is in {restaurant.city}, but your profile city is {user.city}.")
    for item in cart["items"]:
        dish = get_dish(item["dish_id"])
        if dish:
            assert_dish_allowed(user, dish)

    order_id = new_id("ord_")
    db = session()
    try:
        db.add(
            Order(
                id=order_id,
                user_id=user.id,
                restaurant_id=restaurant.id,
                status="PLACED",
                total=cart["total"],
                address=user.address,
                placed_at=_now(),
            )
        )
        for item in cart["items"]:
            db.add(
                OrderItem(
                    id=new_id("oi_"),
                    order_id=order_id,
                    dish_id=item["dish_id"],
                    name=item["name"],
                    quantity=item["quantity"],
                    price=item["unit_price"],
                )
            )
        preview = db.get(OrderPreview, confirmation_id)
        if preview:
            preview.used_at = _now()
        db.commit()
    finally:
        db.close()
    clear_cart(user.id)
    remember_order(user.id, restaurant.id, restaurant.name, cart["items"])
    return track_order(user, order_id)


def remember_order(user_id: str, restaurant_id: str, restaurant_name: str, items: list[dict]) -> None:
    db = session()
    try:
        existing = db.get(PreferenceMemory, user_id)
        last_dish_ids = [item["dish_id"] for item in items]
        last_dish_names = [item["name"] for item in items]
        if not existing:
            db.add(
                PreferenceMemory(
                    user_id=user_id,
                    last_restaurant_id=restaurant_id,
                    last_restaurant_name=restaurant_name,
                    last_dish_ids=last_dish_ids,
                    last_dish_names=last_dish_names,
                    order_count=1,
                )
            )
        else:
            existing.last_restaurant_id = restaurant_id
            existing.last_restaurant_name = restaurant_name
            existing.last_dish_ids = last_dish_ids
            existing.last_dish_names = last_dish_names
            existing.order_count = existing.order_count + 1
        db.commit()
    finally:
        db.close()


def get_preference_memory(user_id: str):
    db = session()
    try:
        return db.get(PreferenceMemory, user_id)
    finally:
        db.close()


def track_order(user: UserProfile, order_id: str) -> dict:
    db = session()
    try:
        order = db.get(Order, order_id)
        if not order or order.user_id != user.id:
            raise GuardrailError("NOT_FOUND", "Order not found for this user.")
        items = db.scalars(select(OrderItem).where(OrderItem.order_id == order_id)).all()
        restaurant = get_restaurant(order.restaurant_id)
        status = simulated_status(order.placed_at, order.cancelled_at)
        if status != order.status and status != "CANCELLED":
            order.status = status
            db.commit()
        return {
            "order_id": order.id,
            "status": status,
            "restaurant": {"id": restaurant.id, "name": restaurant.name} if restaurant else None,
            "items": [
                {"dish_id": item.dish_id, "name": item.name, "quantity": item.quantity, "price": item.price}
                for item in items
            ],
            "total": order.total,
            "address": order.address,
            "placed_at": _aware(order.placed_at).isoformat(),
            "cancellable": can_cancel(status),
        }
    finally:
        db.close()


def cancel_order(user: UserProfile, order_id: str) -> dict:
    current = track_order(user, order_id)
    if not current["cancellable"]:
        raise GuardrailError("CANNOT_CANCEL", f"Order is {current['status']} and can no longer be cancelled.")
    db = session()
    try:
        order = db.get(Order, order_id)
        if order and order.user_id == user.id:
            order.status = "CANCELLED"
            order.cancelled_at = _now()
            db.commit()
    finally:
        db.close()
    return track_order(user, order_id)


def list_orders(user: UserProfile) -> list[dict]:
    db = session()
    try:
        rows = db.scalars(select(Order).where(Order.user_id == user.id)).all()
        ids = [row.id for row in rows]
    finally:
        db.close()
    result = [track_order(user, order_id) for order_id in ids]
    result.sort(key=lambda item: item["placed_at"], reverse=True)
    return result
