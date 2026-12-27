from __future__ import annotations

import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ["DATA_DIR"] = str(ROOT / "data")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(tempfile.mkdtemp()) / 'test.db'}"
os.environ.setdefault("OPENAI_API_KEY", "")

from app.db import init_db, reset_engine  # noqa: E402

reset_engine()
init_db()
