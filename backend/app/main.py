from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import init_db
from .mcp_server import build_mcp_app, mcp
from .routers import auth, catalog, chat, eval, orders, profile


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS") or "http://localhost:5173,http://127.0.0.1:5173"
    return [item.strip() for item in raw.split(",") if item.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(catalog.router)
app.include_router(orders.router)
app.include_router(chat.router)
app.include_router(eval.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/")
def root():
    return {"name": "Twiggy Genie", "mcp": "/mcp", "docs": "/docs"}


app.mount("/", build_mcp_app())
