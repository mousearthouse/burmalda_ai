import sqlite3
import threading
import time
from contextvars import ContextVar
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable

from tools.filesystem import WORKSPACE


DEFAULT_DATABASE = WORKSPACE / "reminders.db"
CURRENT_OWNER = ContextVar("reminder_owner", default="local")


@contextmanager
def reminder_owner(owner_id: str):
    token = CURRENT_OWNER.set(str(owner_id))
    try:
        yield
    finally:
        CURRENT_OWNER.reset(token)


def _parse_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(
            "remind_at must be ISO 8601, for example 2026-12-06T18:30:00"
        ) from error

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)

    return parsed


class ReminderStore:
    def __init__(self, database_path: Path = DEFAULT_DATABASE):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self):
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    delivered INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(reminders)")
            }
            if "owner_id" not in columns:
                connection.execute(
                    "ALTER TABLE reminders ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'local'"
                )

    def create(self, text: str, remind_at: str, owner_id: str | None = None) -> dict:
        text = text.strip()
        if not text:
            raise ValueError("Reminder text cannot be empty")

        parsed_time = _parse_datetime(remind_at)
        if parsed_time <= datetime.now():
            raise ValueError("Reminder time must be in the future")

        normalized_time = parsed_time.isoformat(timespec="seconds")

        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO reminders (text, remind_at, created_at, owner_id) VALUES (?, ?, ?, ?)",
                (
                    text,
                    normalized_time,
                    datetime.now().isoformat(),
                    owner_id or CURRENT_OWNER.get(),
                ),
            )

        return {
            "id": cursor.lastrowid,
            "text": text,
            "remind_at": normalized_time,
            "status": "scheduled",
        }

    def get_all(self, owner_id: str | None = None) -> list[dict]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, text, remind_at FROM reminders WHERE delivered = 0 AND owner_id = ? ORDER BY remind_at",
                (owner_id or CURRENT_OWNER.get(),),
            ).fetchall()

        return [
            {
                "id": row["id"],
                "text": row["text"],
                "remind_at": row["remind_at"],
                "status": "scheduled",
            }
            for row in rows
        ]

    def delete(self, reminder_id: int, owner_id: str | None = None) -> dict:
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM reminders WHERE id = ? AND delivered = 0 AND owner_id = ?",
                (reminder_id, owner_id or CURRENT_OWNER.get()),
            )

        if cursor.rowcount == 0:
            raise ValueError(f"Reminder not found: {reminder_id}")

        return {"id": reminder_id, "status": "deleted"}

    def take_due(self) -> list[dict]:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = datetime.now().isoformat(timespec="seconds")
            rows = connection.execute(
                "SELECT id, text, remind_at, owner_id FROM reminders WHERE delivered = 0 AND remind_at <= ? ORDER BY remind_at",
                (now,),
            ).fetchall()
            connection.executemany(
                "UPDATE reminders SET delivered = 1 WHERE id = ?",
                [(row["id"],) for row in rows],
            )

        return [dict(row) for row in rows]


_store = ReminderStore()


def create_reminder(text: str, remind_at: str) -> dict:
    return _store.create(text, remind_at)


def list_reminders() -> list[dict]:
    return _store.get_all()


def delete_reminder(reminder_id: int) -> dict:
    return _store.delete(reminder_id)


class ReminderScheduler:
    def __init__(self, callback: Callable[[dict], None], interval: int = 2):
        self.callback = callback
        self.interval = interval
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="reminder-scheduler",
            daemon=True,
        )

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        self._thread.join(timeout=self.interval + 1)

    def _run(self):
        while not self._stop_event.is_set():
            for reminder in _store.take_due():
                self.callback(reminder)
            self._stop_event.wait(self.interval)
