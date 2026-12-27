from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND / ".env")
load_dotenv(ROOT / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR") or (ROOT / "data"))
LOCAL_DB = BACKEND / ".data" / "twiggy.db"


def database_url() -> str:
    raw = (os.getenv("DATABASE_URL") or "").strip()
    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://") :]
    elif raw.startswith("postgresql://") and "+psycopg" not in raw:
        raw = "postgresql+psycopg://" + raw[len("postgresql://") :]
    if raw.startswith("postgresql") or raw.startswith("sqlite"):
        if "USER:PASSWORD" in raw or "@HOST/" in raw:
            raw = ""
        else:
            return raw
    LOCAL_DB.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{LOCAL_DB.as_posix()}"


def openai_model() -> str:
    return os.getenv("OPENAI_MODEL") or "gpt-4.1-mini"


def openai_key() -> str:
    return (os.getenv("OPENAI_API_KEY") or "").strip()
