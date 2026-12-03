"""Lightweight fact memory: SQLite + FTS5 keyword search.

V1 stores durable user preferences and facts ("always paper", "risk: conservative",
watchlists) that the TurnRunner can inject into context. V2 will add ONNX embeddings
as an optional extra; until then we degrade to keyword search, matching the AgentOS
graceful-degradation approach.
"""
from __future__ import annotations

import sqlite3
import time

from remy.config import home_dir


class Memory:
    def __init__(self) -> None:
        self._db = sqlite3.connect(home_dir() / "memory.db", check_same_thread=False)
        self._fts = True
        try:
            self._db.executescript(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS facts USING fts5(text, kind, created);
                """
            )
        except sqlite3.OperationalError:
            # FTS5 not compiled in — fall back to a plain table + LIKE search.
            self._fts = False
            self._db.executescript(
                "CREATE TABLE IF NOT EXISTS facts (text TEXT, kind TEXT, created REAL);"
            )
        self._db.commit()

    def remember(self, text: str, kind: str = "fact") -> None:
        self._db.execute("INSERT INTO facts (text, kind, created) VALUES (?, ?, ?)", (text, kind, time.time()))
        self._db.commit()

    def search(self, query: str, limit: int = 5) -> list[str]:
        query = query.strip()
        if not query:
            return []
        if self._fts:
            try:
                rows = self._db.execute(
                    "SELECT text FROM facts WHERE facts MATCH ? ORDER BY rank LIMIT ?",
                    (_fts_query(query), limit),
                ).fetchall()
                return [r[0] for r in rows]
            except sqlite3.OperationalError:
                pass
        rows = self._db.execute(
            "SELECT text FROM facts WHERE text LIKE ? ORDER BY created DESC LIMIT ?",
            (f"%{query}%", limit),
        ).fetchall()
        return [r[0] for r in rows]

    def all(self, limit: int = 50) -> list[str]:
        rows = self._db.execute("SELECT text FROM facts ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [r[0] for r in rows]


def _fts_query(q: str) -> str:
    terms = [t for t in q.replace('"', " ").split() if t]
    return " OR ".join(terms) or q


memory = Memory()
