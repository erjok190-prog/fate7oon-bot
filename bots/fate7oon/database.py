# -*- coding: utf-8 -*-

import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Optional, List

from models import Account

DATA_DIR = Path(__file__).parent / "data"
DB_PATH = DATA_DIR / "fate7oon.db"


class Database:
    def __init__(self, db_path=None):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path or str(DB_PATH)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._create_tables()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.conn.rollback()
        self.conn.close()
        return False

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                server TEXT NOT NULL DEFAULT '',
                level INTEGER DEFAULT 1,
                power INTEGER DEFAULT 0,
                credentials_encrypted TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                last_login TEXT
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT,
                status TEXT DEFAULT 'running',
                error_message TEXT DEFAULT '',
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS resource_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL,
                session_id INTEGER,
                resource_type TEXT NOT NULL,
                amount INTEGER DEFAULT 0,
                collected_at TEXT NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS battle_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL,
                session_id INTEGER,
                boss_name TEXT NOT NULL,
                result TEXT NOT NULL,
                rewards TEXT DEFAULT '',
                fought_at TEXT NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS event_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL,
                session_id INTEGER,
                event_name TEXT NOT NULL,
                completed INTEGER DEFAULT 0,
                rewards TEXT DEFAULT '',
                participated_at TEXT NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS bot_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER,
                session_id INTEGER,
                level TEXT DEFAULT 'INFO',
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        self.conn.commit()

    # ---- Accounts ----

    def commit(self):
        self.conn.commit()

    def add_account(self, name: str, server: str = "", credentials: str = "") -> int:
        now = datetime.now().isoformat()
        cur = self.conn.execute(
            "INSERT INTO accounts (name, server, credentials_encrypted, created_at) VALUES (?, ?, ?, ?)",
            (name, server, credentials, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_accounts(self) -> List[Account]:
        rows = self.conn.execute("SELECT * FROM accounts").fetchall()
        return [self._row_to_account(r) for r in rows]

    def get_active_accounts(self) -> List[Account]:
        rows = self.conn.execute("SELECT * FROM accounts WHERE is_active = 1").fetchall()
        return [self._row_to_account(r) for r in rows]

    def get_account(self, account_id: int) -> Optional[Account]:
        row = self.conn.execute(
            "SELECT * FROM accounts WHERE id = ?", (account_id,)
        ).fetchone()
        return self._row_to_account(row) if row else None

    def update_account(self, account_id: int, **kwargs) -> bool:
        allowed = {"name", "server", "level", "power", "credentials_encrypted",
                   "is_active", "notes", "last_login"}
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return False
        if "last_login" in updates and isinstance(updates["last_login"], datetime):
            updates["last_login"] = updates["last_login"].isoformat()
        if "is_active" in updates:
            updates["is_active"] = 1 if updates["is_active"] else 0
        cols = ", ".join(f"{k} = ?" for k in updates)
        vals = list(updates.values()) + [account_id]
        cur = self.conn.execute(f"UPDATE accounts SET {cols} WHERE id = ?", vals)
        self.conn.commit()
        return cur.rowcount > 0

    def delete_account(self, account_id: int) -> bool:
        cur = self.conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        self.conn.commit()
        return cur.rowcount > 0

    # ---- Sessions ----

    def start_session(self, account_id: int) -> int:
        now = datetime.now().isoformat()
        cur = self.conn.execute(
            "INSERT INTO sessions (account_id, start_time) VALUES (?, ?)",
            (account_id, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def end_session(self, session_id: int, status: str = "completed", error: str = ""):
        now = datetime.now().isoformat()
        self.conn.execute(
            "UPDATE sessions SET end_time = ?, status = ?, error_message = ? WHERE id = ?",
            (now, status, error, session_id),
        )
        self.conn.commit()

    # ---- Resource Logs ----

    def log_resource(self, account_id: int, session_id: int, resource_type: str, amount: int):
        now = datetime.now().isoformat()
        self.conn.execute(
            "INSERT INTO resource_logs (account_id, session_id, resource_type, amount, collected_at) VALUES (?, ?, ?, ?, ?)",
            (account_id, session_id, resource_type, amount, now),
        )
        self.conn.commit()

    # ---- Battle Logs ----

    def log_battle(self, account_id: int, session_id: int, boss_name: str, result: str, rewards: str = ""):
        now = datetime.now().isoformat()
        self.conn.execute(
            "INSERT INTO battle_logs (account_id, session_id, boss_name, result, rewards, fought_at) VALUES (?, ?, ?, ?, ?, ?)",
            (account_id, session_id, boss_name, result, rewards, now),
        )
        self.conn.commit()

    # ---- Event Logs ----

    def log_event(self, account_id: int, session_id: int, event_name: str, completed: bool, rewards: str = ""):
        now = datetime.now().isoformat()
        self.conn.execute(
            "INSERT INTO event_logs (account_id, session_id, event_name, completed, rewards, participated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (account_id, session_id, event_name, 1 if completed else 0, rewards, now),
        )
        self.conn.commit()

    # ---- Queries ----

    def get_daily_stats(self, account_id: int, target_date: date) -> dict:
        start = datetime(target_date.year, target_date.month, target_date.day).isoformat()
        end = datetime(target_date.year, target_date.month, target_date.day, 23, 59, 59).isoformat()

        resources = {}
        for row in self.conn.execute(
            "SELECT resource_type, SUM(amount) as total FROM resource_logs WHERE account_id = ? AND collected_at BETWEEN ? AND ? GROUP BY resource_type",
            (account_id, start, end),
        ):
            resources[row["resource_type"]] = row["total"]

        battles = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM battle_logs WHERE account_id = ? AND fought_at BETWEEN ? AND ?",
            (account_id, start, end),
        ).fetchone()["cnt"]

        events = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM event_logs WHERE account_id = ? AND participated_at BETWEEN ? AND ?",
            (account_id, start, end),
        ).fetchone()["cnt"]

        sessions = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM sessions WHERE account_id = ? AND start_time BETWEEN ? AND ?",
            (account_id, start, end),
        ).fetchone()["cnt"]

        return {
            "resources": resources,
            "battles": battles,
            "events": events,
            "sessions": sessions,
        }

    def get_session_summary(self, session_id: int) -> dict:
        session_row = self.conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not session_row:
            return {}
        session = dict(session_row)

        resources = [
            dict(r) for r in self.conn.execute(
                "SELECT * FROM resource_logs WHERE session_id = ?", (session_id,)
            ).fetchall()
        ]
        battles = [
            dict(b) for b in self.conn.execute(
                "SELECT * FROM battle_logs WHERE session_id = ?", (session_id,)
            ).fetchall()
        ]
        events = [
            dict(e) for e in self.conn.execute(
                "SELECT * FROM event_logs WHERE session_id = ?", (session_id,)
            ).fetchall()
        ]

        return {
            "session": session,
            "resources": resources,
            "battles": battles,
            "events": events,
        }

    # ---- Helpers ----

    @staticmethod
    def _row_to_account(row: sqlite3.Row) -> Account:
        return Account(
            id=row["id"],
            name=row["name"],
            server=row["server"],
            level=row["level"],
            power=row["power"],
            credentials_encrypted=row["credentials_encrypted"],
            is_active=bool(row["is_active"]),
            notes=row["notes"],
            created_at=datetime.fromisoformat(row["created_at"]),
            last_login=datetime.fromisoformat(row["last_login"]) if row["last_login"] else None,
        )

    def close(self):
        self.conn.close()
