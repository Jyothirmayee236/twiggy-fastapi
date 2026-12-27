from __future__ import annotations

from datetime import datetime, timezone

STEPS = [
    ("PLACED", 0),
    ("ACCEPTED", 1),
    ("PREPARING", 3),
    ("OUT_FOR_DELIVERY", 8),
    ("DELIVERED", 15),
]


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def simulated_status(placed_at: datetime, cancelled_at: datetime | None, now: datetime | None = None) -> str:
    if cancelled_at:
        return "CANCELLED"
    current_now = _aware(now or datetime.now(timezone.utc))
    elapsed = (current_now - _aware(placed_at)).total_seconds() / 60
    current = "PLACED"
    for status, after_minutes in STEPS:
        if elapsed >= after_minutes:
            current = status
    return current


def can_cancel(status: str) -> bool:
    return status in {"PLACED", "ACCEPTED", "PREPARING"}
