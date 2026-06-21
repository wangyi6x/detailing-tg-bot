"""Простой счётчик-логгер на SQLite — общая квота на демо.

Каждый успешный рендер пишет строку с `cost_rub > 0`. Квота = SUM по таким строкам.
Multi-tenant (studios/managers) — заглушка-таблицами под продакшен.
"""
from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class Quota:
    path: str | Path
    limit: int

    def _db(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.path))
        con.executescript("""
            CREATE TABLE IF NOT EXISTS log(
                ts TEXT, user_id INT, action TEXT, cost_rub REAL, details TEXT
            );
            CREATE TABLE IF NOT EXISTS studios(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS managers(
                tg_id INTEGER PRIMARY KEY,
                studio_id INT,
                role TEXT DEFAULT 'manager'
            );
        """)
        con.execute("INSERT OR IGNORE INTO studios(id,name) VALUES (1,'Demo Detailing Studio')")
        con.commit()
        return con

    def log(self, user_id: int, action: str, cost_rub: float = 0.0, details: str = "") -> None:
        try:
            con = self._db()
            con.execute(
                "INSERT INTO log VALUES (datetime('now'), ?, ?, ?, ?)",
                (user_id, action, cost_rub, details),
            )
            con.commit()
            con.close()
        except Exception as e:
            log.warning(f"quota log write failed: {e}")

    def used(self) -> int:
        try:
            con = self._db()
            n = con.execute(
                "SELECT COUNT(*) FROM log WHERE action LIKE 'render_%' AND cost_rub > 0"
            ).fetchone()[0]
            con.close()
            return n or 0
        except Exception as e:
            log.warning(f"quota read failed: {e}")
            return 0

    def left(self) -> int:
        return max(0, self.limit - self.used())
