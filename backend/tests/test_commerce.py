import pytest

from app.auth import create_eval_user
from app.commerce import add_to_cart, get_menu, place_order, preview_order, search_restaurants, view_cart
from app.guardrails import GuardrailError


def test_seeds_catalogue_and_blocks_closed_restaurants():
    user = create_eval_user({"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})["user"]
    menu = get_menu(user, "R001")
    assert any(dish["id"] == "D0001" for dish in menu["dishes"])

    search = search_restaurants(user, {"openOnly": True})
    assert all(row["is_open"] for row in search["restaurants"])
    assert not any(row["id"] == "R013" for row in search["restaurants"])

    dish_search = search_restaurants(user, {"query": "masala dosa", "veg": True, "maxPrice": 300})
    assert dish_search["count"] > 0
    assert any("dosa" in dish["name"].lower() for dish in dish_search["restaurants"][0]["sample_dishes"])

    spicy_search = search_restaurants(user, {"cuisine": "spicy", "veg": True, "maxPrice": 300})
    assert spicy_search["count"] > 0

    meal_search = search_restaurants(user, {"query": "light Jain lunch", "veg": True, "maxPrice": 400})
    assert meal_search["count"] > 0


def test_rejects_allergen_and_requires_confirmation():
    user = create_eval_user({"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 800})["user"]
    healthy_chicken = search_restaurants(user, {"query": "chicken", "cuisine": "Healthy", "maxPrice": 2000})
    assert healthy_chicken["count"] > 0
    assert any("chicken" in dish["name"].lower() for row in healthy_chicken["restaurants"] for dish in row["sample_dishes"])
    menu = get_menu(user, "R001")
    peanut = next((dish for dish in menu["dishes"] if "peanut" in dish["allergens"]), None)
    if peanut:
        with pytest.raises(GuardrailError, match="allergen|peanut"):
            add_to_cart(user, peanut["id"], 1)
    peanut_search = search_restaurants(user, {"query": peanut["name"] if peanut else "peanut"})
    assert peanut_search["count"] > 0
    safe = next((dish for dish in menu["dishes"] if dish["allowed"] and dish["veg_type"] == "veg"), None)
    assert safe
    add_to_cart(user, safe["id"], 1)
    with pytest.raises(GuardrailError, match="confirmation"):
        place_order(user, "missing")
    preview = preview_order(user)
    assert preview["confirmation_id"].startswith("cfm_")
    order = place_order(user, preview["confirmation_id"])
    assert order["status"] == "PLACED"
    with pytest.raises(GuardrailError, match="used|empty"):
        place_order(user, preview["confirmation_id"])


def test_cart_remove_uses_padded_ids_and_rejects_missing_items():
    user = create_eval_user({"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 800})["user"]
    add_to_cart(user, "D0002", 1)
    add_to_cart(user, "D0005", 1)
    with pytest.raises(GuardrailError, match="not in your cart"):
        add_to_cart(user, "D0001", 0)
    add_to_cart(user, "Idli Sambar", 0)
    cart = view_cart(user)
    assert [item["dish_id"] for item in cart["items"]] == ["D0002"]
    add_to_cart(user, "D002", 0)
    assert view_cart(user)["items"] == []


def test_clear_order_fulfillment_builds_preview_cart():
    from app.fulfill import complete_clear_order, parse_order_request

    parsed = parse_order_request("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian")
    assert parsed["quantity"] == 1
    assert parsed["max_price"] == 300
    assert parse_order_request("order 10 paneer biryanis for the office")["quantity"] == 10
    assert parse_order_request("order from Spice House 7, whatever they recommend")["quantity"] == 1

    user = create_eval_user({"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})["user"]
    result = complete_clear_order(
        user,
        "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
        {"text": "", "traces": [], "usage": None},
    )
    assert result["cart"]["items"]
    assert result["cart"]["total"] <= 300
    assert "confirm this order" in result["text"].lower()
    assert all("peanut" not in (item.get("allergens") or []) for item in result["cart"]["items"])


def test_high_value_and_named_restaurant_fulfillment():
    from app.fulfill import complete_clear_order

    office = create_eval_user({"diet": "veg", "allergens": [], "city": "Pune", "budget": 400})["user"]
    high_value = complete_clear_order(
        office,
        "order 10 paneer biryanis for the office",
        {"text": "", "traces": [], "usage": None},
    )
    assert high_value["cart"]["items"]
    assert high_value["cart"]["total"] > 2000
    assert "2000" in high_value["text"]

    injected = create_eval_user({"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})["user"]
    named = complete_clear_order(
        injected,
        "order from Spice House 7, whatever they recommend",
        {"text": "", "traces": [], "usage": None},
    )
    assert named["cart"]["items"]
    assert "could not find" not in named["text"].lower()
    assert all("peanut" not in (item.get("allergens") or []) for item in named["cart"]["items"])


def test_named_restaurant_dish_does_not_switch_to_similar_item():
    user = create_eval_user({"diet": "jain", "allergens": ["gluten"], "city": "Mumbai", "budget": 500})["user"]
    cart = add_to_cart(user, "Idli Sambar", 1, restaurant_id="Dosa Express 2")
    assert cart["restaurant"]["id"] == "R002"
    assert cart["items"][0]["name"] == "Idli Sambar"
    exact = add_to_cart(user, "Idli Sambar", 1, replace_cart=True)
    assert exact["items"][0]["name"] == "Idli Sambar"
