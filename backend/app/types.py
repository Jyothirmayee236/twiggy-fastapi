from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
VegType = Literal["veg", "egg", "nonveg"]
OrderStatus = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]
ChatLanguage = Literal["en", "hi", "hinglish"]

CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
DIETS = ["veg", "jain", "eggetarian", "nonveg"]
HIGH_VALUE_LIMIT = 2000
PREVIEW_TTL_MS = 10 * 60 * 1000

CITY_CENTERS = {
    "Bengaluru": {"lat": 12.9716, "lng": 77.5946, "address": "MG Road, Bengaluru"},
    "Mumbai": {"lat": 19.076, "lng": 72.8777, "address": "Fort, Mumbai"},
    "Delhi": {"lat": 28.6139, "lng": 77.209, "address": "Connaught Place, Delhi"},
    "Hyderabad": {"lat": 17.385, "lng": 78.4867, "address": "Banjara Hills, Hyderabad"},
    "Chennai": {"lat": 13.0827, "lng": 80.2707, "address": "T Nagar, Chennai"},
    "Pune": {"lat": 18.5204, "lng": 73.8567, "address": "FC Road, Pune"},
}


@dataclass
class UserProfile:
    id: str
    email: str
    name: str
    diet: str
    allergens: list[str]
    city: str
    address: str
    lat: float
    lng: float
    budget: int
    language: str


@dataclass
class Restaurant:
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


@dataclass
class Dish:
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
