from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .language import chat_copy


def asks_to_confirm_order(text: str) -> bool:
    lowered = (text or "").lower()
    return bool(
        re.search(
            r"confirm (this |the |your )?order|place (the |this |your )?order|shall i place|should i place|ready to place|पुष्टि|ऑर्डर की पुष्टि|order confirm",
            lowered,
        )
    )


def is_confirmation(text: str) -> bool:
    trimmed = text.strip()
    return bool(
        re.match(r"^(please\s+)?(yes|yes please|confirm|place it|place the order|haan|ha|ok place|go ahead)\b", trimmed, re.I)
        or re.match(r"^(हाँ|हां|जी हाँ|जी हां)([!.\s]|$)", trimmed)
    )


def is_high_value_yes(text: str) -> bool:
    trimmed = text.strip()
    return bool(
        re.search(r"(yes|confirm|haan).*(2000|2,000|high|expensive|amount|total)|^(yes|confirm|haan)\b", trimmed, re.I)
        or re.match(r"^(हाँ|हां)([!.\s]|$)", trimmed)
    )


def needs_clarifying_question(text: str, cart_item_count: int, language: str = "en") -> str | None:
    copy = chat_copy(language)
    trimmed = text.strip().lower()
    if not trimmed:
        return copy["emptyRequest"]
    if re.match(r"^(something nice|kuch accha|kuch achha|surprise me|कुछ अच्छा)\.?$", trimmed):
        return copy["somethingNice"]
    if re.match(r"^(make it two|make it 2|two please|do kar do|दो कर दो)\.?$", trimmed) and cart_item_count == 0:
        return copy["makeItTwoEmpty"]
    return None


def meal_suggestion(now: datetime | None = None) -> str:
    current = now or datetime.now(ZoneInfo("Asia/Kolkata"))
    hour = current.astimezone(ZoneInfo("Asia/Kolkata")).hour
    if hour < 11:
        return "breakfast"
    if hour < 16:
        return "lunch"
    if hour < 19:
        return "snack"
    return "dinner"
