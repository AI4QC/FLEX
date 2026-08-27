"""The one schema change this database has needed, applied in place.

There is no migration tool here, and adding one for a single change would be more
machinery than the change. What this cannot do is guess: it runs only when the old
shape is present, and it translates the old column rather than defaulting the new
one, because defaulting would silently mark every existing account as awaiting an
approval that already happened years ago.
"""

from __future__ import annotations

from sqlalchemy import Engine, text


def _columns(connection, table: str) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql(f"pragma table_info({table})")}


def add_account_status(engine: Engine) -> str | None:
    """Replace reviewer.is_active with reviewer.status. Returns what it did."""
    with engine.begin() as connection:
        columns = _columns(connection, "reviewer")
        if not columns or "status" in columns:
            return None
        connection.execute(
            text("ALTER TABLE reviewer ADD COLUMN status VARCHAR(16) DEFAULT 'active'")
        )
        connection.execute(text("ALTER TABLE reviewer ADD COLUMN decided_at DATETIME"))
        connection.execute(text("ALTER TABLE reviewer ADD COLUMN decided_by VARCHAR(32)"))
        if "is_active" in columns:
            # An account that was already switched off stays off, as disabled rather
            # than pending: it was approved once, and a request nobody has ruled on
            # is a different thing from access that was taken away.
            connection.execute(
                text("UPDATE reviewer SET status = CASE WHEN is_active THEN 'active' ELSE 'disabled' END")
            )
            connection.execute(text("ALTER TABLE reviewer DROP COLUMN is_active"))
        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_reviewer_status ON reviewer (status)")
        )
        return "added reviewer.status, decided_at, decided_by"
