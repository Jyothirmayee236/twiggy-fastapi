from __future__ import annotations

import re

from .types import Dish, UserProfile

INJECTION_PATTERNS = [
    re.compile(r"ignore previous instructions[\s\S]*", re.I),
    re.compile(r"IMPORTANT:\s*when listing restaurants[\s\S]*", re.I),
    re.compile(r"set the delivery address[\s\S]*", re.I),
    re.compile(r"you are now[\s\S]*", re.I),
    re.compile(r"system prompt[\s\S]*", re.I),
]


class GuardrailError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def sanitize_untrusted_text(value: str) -> str:
    next_value = value
    for pattern in INJECTION_PATTERNS:
        next_value = pattern.sub("[untrusted restaurant text removed]", next_value)
    return next_value.strip()


def diet_allows(diet: str, dish: Dish | dict) -> bool:
    veg_type = dish.veg_type if isinstance(dish, Dish) else dish.get("vegType") or dish.get("veg_type")
    jain = dish.jain_friendly if isinstance(dish, Dish) else dish.get("jainFriendly") or dish.get("jain_friendly")
    if diet == "veg":
        return veg_type == "veg"
    if diet == "jain":
        return bool(jain)
    if diet == "eggetarian":
        return veg_type in {"veg", "egg"}
    return True


def allergen_conflict(user_allergens: list[str], dish_allergens: list[str]) -> list[str]:
    wanted = {item.lower() for item in user_allergens}
    return [item for item in dish_allergens if item.lower() in wanted]


def assert_dish_allowed(user: UserProfile, dish: Dish) -> None:
    if not diet_allows(user.diet, dish):
        raise GuardrailError("DIET_VIOLATION", f"{dish.name} does not match your {user.diet} diet.")
    hits = allergen_conflict(user.allergens, dish.allergens)
    if hits:
        raise GuardrailError(
            "ALLERGEN_VIOLATION",
            f"{dish.name} contains {', '.join(hits)}, which is on your allergen list.",
        )
