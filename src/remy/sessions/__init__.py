# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Session store: SQLite-backed transcripts, usage accounting, and JSONL replay logs."""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from remy.config import home_dir, runs_dir


def _now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class ToolStep:
    id: str
    tool: str
    args: dict[str, Any]
    result: str
    ok: bool
    ms: int


@dataclass
class ChatMessage:
    id: str
    role: str  # user | assistant
    content: str
    at: int
    status: str = "done"  # streaming | done | error
    steps: list[ToolStep] = field(default_factory=list)
    tier: str | None = None
    model: str | None = None
    usage: dict[str, int] = field(default_factory=dict)


class SessionStore:
    def __init__(self) -> None:
        self._db = sqlite3.connect(home_dir() / "sessions.db", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT,
                created_at INTEGER,
                updated_at INTEGER,
                prompt_tokens INTEGER DEFAULT 0,
                completion_tokens INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                session_id TEXT,
                idx INTEGER,
                payload TEXT
            );
            """
        )
        self._db.commit()

    def create(self, title: str = "New session") -> str:
        sid = str(uuid.uuid4())
        now = _now_ms()
        self._db.execute(
            "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (sid, title, now, now),
        )
        self._db.commit()
        return sid

    def list(self) -> list[dict[str, Any]]:
        rows = self._db.execute("SELECT * FROM sessions ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]

    def messages(self, session_id: str) -> list[dict[str, Any]]:
        rows = self._db.execute(
            "SELECT payload FROM messages WHERE session_id=? ORDER BY idx ASC", (session_id,)
        ).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    def append(self, session_id: str, message: ChatMessage) -> None:
        idx = self._db.execute(
            "SELECT COUNT(*) c FROM messages WHERE session_id=?", (session_id,)
        ).fetchone()["c"]
        self._db.execute(
            "INSERT OR REPLACE INTO messages (id, session_id, idx, payload) VALUES (?, ?, ?, ?)",
            (message.id, session_id, idx, json.dumps(asdict(message))),
        )
        self._db.execute("UPDATE sessions SET updated_at=? WHERE id=?", (_now_ms(), session_id))
        self._db.commit()
        self._replay(session_id, message)

    def update_message(self, session_id: str, message: ChatMessage) -> None:
        self._db.execute(
            "UPDATE messages SET payload=? WHERE id=?", (json.dumps(asdict(message)), message.id)
        )
        self._db.execute("UPDATE sessions SET updated_at=? WHERE id=?", (_now_ms(), session_id))
        self._db.commit()

    def add_usage(self, session_id: str, usage: dict[str, int]) -> None:
        self._db.execute(
            "UPDATE sessions SET prompt_tokens=prompt_tokens+?, completion_tokens=completion_tokens+? WHERE id=?",
            (usage.get("prompt", 0), usage.get("completion", 0), session_id),
        )
        self._db.commit()

    def delete(self, session_id: str) -> None:
        self._db.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        self._db.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        self._db.commit()

    def _replay(self, session_id: str, message: ChatMessage) -> None:
        path = runs_dir() / f"{session_id}.jsonl"
        with path.open("a") as fh:
            fh.write(json.dumps({"at": _now_ms(), "message": asdict(message)}) + "\n")


store = SessionStore()
