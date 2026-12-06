import sqlite3
from contextlib import contextmanager
from pathlib import Path


class GatewayStatsStore:
    def __init__(self, db_path: str = "gateway_stats.db"):
        self.db_path = Path(db_path)

        self._initialize()

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.db_path)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self):
        with self._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS request_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    route TEXT,
                    model TEXT,
                    status TEXT NOT NULL,
                    prompt_tokens INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    error TEXT
                )
            """)

    def record_request(
        self,
        route: str,
        model: str,
        status: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        error: str | None = None,
    ):
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO request_logs (
                    route,
                    model,
                    status,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    route,
                    model,
                    status,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    error,
                ),
            )

    def get_recent_requests(self, limit: int = 20) -> list[dict]:
        with self._connection() as connection:
            connection.row_factory = sqlite3.Row

            rows = connection.execute(
                """
                SELECT *
                FROM request_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

            return [dict(row) for row in rows]

    def get_summary(self) -> dict:
        with self._connection() as connection:
            connection.row_factory = sqlite3.Row

            totals = connection.execute("""
                SELECT
                    COUNT(*) AS requests,
                    SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END)
                        AS successful_requests,
                    SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END)
                        AS errors,
                    SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END)
                        AS rejected_requests,
                    COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM request_logs
            """).fetchone()

            by_model = connection.execute("""
                SELECT
                    model,
                    COUNT(*) AS requests,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM request_logs
                GROUP BY model
            """).fetchall()

            by_route = connection.execute("""
                SELECT
                    route,
                    COUNT(*) AS requests,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM request_logs
                GROUP BY route
            """).fetchall()

            return {
                "totals": dict(totals),
                "by_model": [dict(row) for row in by_model],
                "by_route": [dict(row) for row in by_route],
            }
