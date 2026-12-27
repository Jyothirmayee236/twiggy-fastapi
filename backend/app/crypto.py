from __future__ import annotations

import hashlib
import json
import secrets
import uuid


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4()}"


def new_token() -> str:
    return secrets.token_hex(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_cart(items: list[dict], address: str) -> str:
    payload = json.dumps(
        {
            "address": address,
            "items": sorted(items, key=lambda item: item["dishId"]),
        },
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
