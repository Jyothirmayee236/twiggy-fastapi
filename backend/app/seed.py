from __future__ import annotations

import json

from sqlalchemy.orm import Session

from .config import DATA_DIR
from .models import DishRow, RestaurantRow


def seed_catalog(db: Session) -> None:
    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    db.add_all(
        [
            RestaurantRow(
                id=row["id"],
                name=row["name"],
                city=row["city"],
                cuisine=row["cuisine"],
                description=row["description"],
                lat=row["lat"],
                lng=row["lng"],
                rating=row["rating"],
                open_hours=row["open_hours"],
                is_open=row["is_open"],
                price_band=row["price_band"],
            )
            for row in restaurants
        ]
    )
    db.add_all(
        [
            DishRow(
                id=row["id"],
                restaurant_id=row["restaurant_id"],
                name=row["name"],
                veg_type=row["veg_type"],
                jain_friendly=row["jain_friendly"],
                spice_level=row["spice_level"],
                allergens=row.get("allergens") or [],
                price=row["price"],
                prep_minutes=row["prep_minutes"],
                rating=row["rating"],
            )
            for row in dishes
        ]
    )
