# -*- coding: utf-8 -*-
"""会话历史：JSON 文件存储（零配置，后续可替换为 SQLite/Postgres）。"""
import json
import threading
import time
import uuid

from .config import SESSIONS_FILE

_lock = threading.Lock()


def _load() -> dict:
    if SESSIONS_FILE.exists():
        try:
            return json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"sessions": {}}


def _save(data: dict) -> None:
    SESSIONS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _summary(sid: str, s: dict) -> dict:
    return {
        "id": sid,
        "title": s.get("title", "新会话"),
        "model": s.get("model", ""),
        "created_at": s.get("created_at"),
        "updated_at": s.get("updated_at"),
        "message_count": len(s.get("messages", [])),
    }


def list_sessions() -> list:
    with _lock:
        data = _load()
    items = [_summary(sid, s) for sid, s in data["sessions"].items()]
    items.sort(key=lambda x: x["updated_at"] or 0, reverse=True)
    return items


def get_session(sid: str) -> dict | None:
    with _lock:
        data = _load()
    s = data["sessions"].get(sid)
    if s is None:
        return None
    return {"id": sid, **s}


def create_session(model: str = "") -> dict:
    sid = uuid.uuid4().hex
    now = time.time()
    with _lock:
        data = _load()
        data["sessions"][sid] = {
            "title": "新会话",
            "model": model,
            "messages": [],
            "created_at": now,
            "updated_at": now,
        }
        _save(data)
    return get_session(sid)


def update_session(sid: str, *, title=None, model=None, messages=None) -> dict | None:
    with _lock:
        data = _load()
        s = data["sessions"].get(sid)
        if s is None:
            return None
        if title is not None:
            s["title"] = title
        if model is not None:
            s["model"] = model
        if messages is not None:
            s["messages"] = messages
        s["updated_at"] = time.time()
        _save(data)
    return get_session(sid)


def delete_session(sid: str) -> bool:
    with _lock:
        data = _load()
        if sid not in data["sessions"]:
            return False
        del data["sessions"][sid]
        _save(data)
    return True
