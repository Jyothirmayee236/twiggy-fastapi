from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from .crypto import new_id
from .db import session
from .models import ChatMessage, ChatThread


def get_or_create_thread(user_id: str) -> ChatThread:
    db = session()
    try:
        existing = db.scalars(
            select(ChatThread).where(ChatThread.user_id == user_id).order_by(ChatThread.updated_at.desc())
        ).first()
        if existing:
            db.expunge(existing)
            return existing
        thread = ChatThread(id=new_id("thr_"), user_id=user_id, updated_at=datetime.now(timezone.utc))
        db.add(thread)
        db.commit()
        db.refresh(thread)
        db.expunge(thread)
        return thread
    finally:
        db.close()


def list_messages(thread_id: str) -> list[dict]:
    db = session()
    try:
        rows = db.scalars(select(ChatMessage).where(ChatMessage.thread_id == thread_id).order_by(ChatMessage.created_at)).all()
        return [
            {
                "id": row.id,
                "threadId": row.thread_id,
                "role": row.role,
                "content": row.content,
                "toolTrace": row.tool_trace,
            }
            for row in rows
        ]
    finally:
        db.close()


def add_message(thread_id: str, role: str, content: str, tool_trace=None) -> None:
    db = session()
    try:
        db.add(
            ChatMessage(
                id=new_id("msg_"),
                thread_id=thread_id,
                role=role,
                content=content,
                tool_trace=tool_trace,
            )
        )
        thread = db.get(ChatThread, thread_id)
        if thread:
            thread.updated_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


def set_pending_confirmation(thread_id: str, confirmation_id: str | None, awaiting_high_value: bool = False) -> None:
    db = session()
    try:
        thread = db.get(ChatThread, thread_id)
        if thread:
            thread.pending_confirmation_id = confirmation_id
            thread.awaiting_high_value = awaiting_high_value
            thread.updated_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def get_thread(thread_id: str) -> ChatThread | None:
    db = session()
    try:
        thread = db.get(ChatThread, thread_id)
        if thread:
            db.expunge(thread)
        return thread
    finally:
        db.close()
