import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from tools.filesystem import WORKSPACE


DEFAULT_DATABASE = WORKSPACE / "calendar.db"


def _parse_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(
            "Date and time must be ISO 8601, for example 2026-12-07T15:00:00"
        ) from error

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)

    return parsed


class CalendarStore:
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
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    start_at TEXT NOT NULL,
                    end_at TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )

    def create(
        self,
        title: str,
        start_at: str,
        end_at: str,
        description: str = "",
    ) -> dict:
        title = title.strip()
        if not title:
            raise ValueError("Event title cannot be empty")

        start = _parse_datetime(start_at)
        end = _parse_datetime(end_at)
        if end <= start:
            raise ValueError("Event end must be after its start")

        normalized_start = start.isoformat(timespec="seconds")
        normalized_end = end.isoformat(timespec="seconds")

        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO events (title, start_at, end_at, description, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    title,
                    normalized_start,
                    normalized_end,
                    description.strip(),
                    datetime.now().isoformat(),
                ),
            )

        return {
            "id": cursor.lastrowid,
            "title": title,
            "start_at": normalized_start,
            "end_at": normalized_end,
            "description": description.strip(),
            "status": "scheduled",
        }

    def get_all(self, date: str | None = None) -> list[dict]:
        query = "SELECT id, title, start_at, end_at, description FROM events"
        parameters = []

        if date:
            _parse_datetime(f"{date}T00:00:00")
            query += " WHERE start_at LIKE ?"
            parameters.append(f"{date}%")

        query += " ORDER BY start_at"

        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()

        return [dict(row) for row in rows]

    def delete(self, event_id: int) -> dict:
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM events WHERE id = ?",
                (event_id,),
            )

        if cursor.rowcount == 0:
            raise ValueError(f"Calendar event not found: {event_id}")

        return {"id": event_id, "status": "deleted"}


_store = CalendarStore()


def create_calendar_event(
    title: str,
    start_at: str,
    end_at: str,
    description: str = "",
) -> dict:
    return _store.create(title, start_at, end_at, description)


def list_calendar_events(date: str | None = None) -> list[dict]:
    return _store.get_all(date)


def delete_calendar_event(
    event_id: int | None = None,
    reminder_id: int | None = None,
) -> dict:
    selected_id = event_id if event_id is not None else reminder_id

    if selected_id is None:
        raise ValueError("Calendar event id is required")

    return _store.delete(selected_id)
