"""Storage adapters: in-memory (default, great for demos/tests) and SQLite
(file-backed, survives restarts). Both implement the same interface."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from typing import Dict, Optional

from .base import Code, Session, StorageAdapter


class MemoryStorage(StorageAdapter):
    name = "memory"

    def __init__(self) -> None:
        self._sessions: Dict[str, Session] = {}
        self._codes: Dict[str, Code] = {}

    async def save_session(self, session: Session) -> None:
        self._sessions[session.id] = session

    async def get_session(self, session_id: str) -> Optional[Session]:
        return self._sessions.get(session_id)

    async def save_code(self, code: Code) -> None:
        self._codes[code.code] = code

    async def get_code(self, code: str) -> Optional[Code]:
        return self._codes.get(code)

    async def mark_code_used(self, code: str) -> None:
        if code in self._codes:
            self._codes[code].used = True


class SqliteStorage(StorageAdapter):
    name = "sqlite"

    def __init__(self, path: str = "gated-access.db") -> None:
        self.path = path
        self._lock = asyncio.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, data TEXT)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS codes (code TEXT PRIMARY KEY, data TEXT)"
        )
        self._conn.commit()

    async def save_session(self, session: Session) -> None:
        async with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO sessions (id, data) VALUES (?, ?)",
                (session.id, session.model_dump_json()),
            )
            self._conn.commit()

    async def get_session(self, session_id: str) -> Optional[Session]:
        async with self._lock:
            row = self._conn.execute(
                "SELECT data FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        return Session(**json.loads(row["data"])) if row else None

    async def save_code(self, code: Code) -> None:
        async with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO codes (code, data) VALUES (?, ?)",
                (code.code, code.model_dump_json()),
            )
            self._conn.commit()

    async def get_code(self, code: str) -> Optional[Code]:
        async with self._lock:
            row = self._conn.execute(
                "SELECT data FROM codes WHERE code = ?", (code,)
            ).fetchone()
        return Code(**json.loads(row["data"])) if row else None

    async def mark_code_used(self, code: str) -> None:
        async with self._lock:
            row = self._conn.execute(
                "SELECT data FROM codes WHERE code = ?", (code,)
            ).fetchone()
            if row:
                rec = Code(**json.loads(row["data"]))
                rec.used = True
                self._conn.execute(
                    "UPDATE codes SET data = ? WHERE code = ?",
                    (rec.model_dump_json(), code),
                )
                self._conn.commit()

    async def close(self) -> None:
        self._conn.close()
