import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from tools.filesystem import WORKSPACE
from tools.file_edits import apply_file_edit, prepare_file_edit


DEFAULT_DATABASE = WORKSPACE / "assistant_state.db"


class SharedState:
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
                CREATE TABLE IF NOT EXISTS conversations (
                    owner_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    messages TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (owner_id, conversation_id)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interface_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    request TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                )
                """
            )

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS file_edits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    path TEXT NOT NULL,
                    original_hash TEXT NOT NULL,
                    content BLOB NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                )
                """
            )

    def propose_file_edit(self, owner_id: str, conversation_id: str, /,
                          path: str, old_text: str, new_text: str) -> dict:
        path, original_hash, content, diff = prepare_file_edit(path, old_text, new_text)
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO file_edits (owner_id, conversation_id, path, original_hash, content)
                VALUES (?, ?, ?, ?, ?)
                """,
                (owner_id, conversation_id, path, original_hash, content),
            )
        return {"edit_id": cursor.lastrowid, "path": path, "status": "pending", "diff": diff}

    def resolve_file_edit(self, owner_id: str, conversation_id: str, edit_id: int,
                          *, approve: bool) -> str:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            edit = connection.execute(
                """
                SELECT path, original_hash, content, status FROM file_edits
                WHERE id = ? AND owner_id = ? AND conversation_id = ?
                """,
                (edit_id, owner_id, conversation_id),
            ).fetchone()
            if edit is None:
                return f"Правка #{edit_id} не найдена в этом диалоге."
            if edit["status"] != "pending":
                return f"Правка #{edit_id} уже обработана."

            if not approve:
                status, response = "rejected", f"Правка #{edit_id} отклонена."
            elif apply_file_edit(edit["path"], edit["original_hash"], edit["content"]):
                status, response = "applied", f"Правка #{edit_id} применена к {edit['path']}."
            else:
                status, response = "stale", f"Файл изменился после предложения правки #{edit_id}. Попроси подготовить новую правку."

            connection.execute(
                "UPDATE file_edits SET status = ?, content = X'' WHERE id = ?",
                (status, edit_id),
            )
        return response

    def load_messages(self, owner_id: str, conversation_id: str):
        with self._connection() as connection:
            row = connection.execute(
                "SELECT messages FROM conversations WHERE owner_id = ? AND conversation_id = ?",
                (owner_id, conversation_id),
            ).fetchone()
        if row is None:
            return []
        return json.loads(row["messages"])

    def save_messages(self, owner_id: str, conversation_id: str, messages):
        now = datetime.now().isoformat(timespec="seconds")
        serialized = json.dumps(messages, ensure_ascii=False, default=str)
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO conversations (owner_id, conversation_id, messages, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(owner_id, conversation_id) DO UPDATE SET
                    messages = excluded.messages,
                    updated_at = excluded.updated_at
                """,
                (owner_id, conversation_id, serialized, now),
            )

    def clear_messages(self, owner_id: str, conversation_id: str):
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM conversations WHERE owner_id = ? AND conversation_id = ?",
                (owner_id, conversation_id),
            )

    def start_interface_task(
        self,
        owner_id: str,
        conversation_id: str,
        source: str,
        request: str,
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO interface_tasks
                    (owner_id, conversation_id, source, request, status, created_at)
                VALUES (?, ?, ?, ?, 'in_progress', ?)
                """,
                (owner_id, conversation_id, source, request, now),
            )
        return cursor.lastrowid

    def finish_interface_task(self, task_id: int, result: str):
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE interface_tasks
                SET status = 'completed', result = ?, completed_at = ?
                WHERE id = ?
                """,
                (result, datetime.now().isoformat(timespec="seconds"), task_id),
            )

    def list_interface_tasks(self, owner_id: str, limit: int = 20):
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, conversation_id, source, request, status, result, created_at
                FROM interface_tasks
                WHERE owner_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (owner_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]


_store = SharedState()


def list_interface_tasks(limit: int = 20):
    from tools.reminders import CURRENT_OWNER

    return _store.list_interface_tasks(CURRENT_OWNER.get(), limit)
