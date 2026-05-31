from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path


class MemoryStore:
    """Persistent memory with SQLite fallback and Mem0-ready interface."""

    def __init__(self, db_path: str | Path | None = None):
        self.db_path = Path(db_path or os.getenv("MEMORY_DB_PATH", "artifacts/agent_memory.sqlite"))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    fact TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )

    def save(self, user_id: str, fact: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO memories(user_id, fact, created_at) VALUES (?, ?, ?)",
                (user_id, fact, time.time()),
            )
            return int(cur.lastrowid)

    def fetch(self, user_id: str, query: str = "", limit: int = 5) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT fact FROM memories WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit * 3),
            ).fetchall()
        facts = [row[0] for row in rows]
        if not query:
            return facts[:limit]
        terms = {term.lower() for term in query.split() if len(term) > 2}
        scored = []
        for fact in facts:
            score = sum(1 for term in terms if term in fact.lower())
            scored.append((score, fact))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [fact for score, fact in scored[:limit] if score > 0] or facts[:limit]


class Mem0Adapter:
    """Adapter placeholder for production Mem0 usage.

    Local tests use SQLite because Mem0 requires external dependencies and provider keys.
    """

    def __init__(self) -> None:
        try:
            from mem0 import Memory  # type: ignore

            self.client = Memory()
        except Exception as exc:
            raise RuntimeError("Mem0 is not configured; use MemoryStore locally.") from exc
