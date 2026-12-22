from datetime import datetime, timezone
from typing import Iterable, Optional

from yana.database import Database


VALID_PRIORITIES = {"low", "medium", "high", "urgent"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def create_task(
    database: Database,
    title: str,
    deadline: Optional[str] = None,
    priority: str = "medium",
) -> int:
    title = title.strip()
    if not title:
        raise ValueError("Task title cannot be empty.")
    if priority not in VALID_PRIORITIES:
        raise ValueError("Priority must be low, medium, high or urgent.")

    connection = database.connect()
    try:
        cursor = connection.execute(
            """
            INSERT INTO tasks (title, deadline, priority, status, created_at)
            VALUES (?, ?, ?, 'open', ?)
            """,
            (title, deadline, priority, utc_now_iso()),
        )
        connection.commit()
        return int(cursor.lastrowid)
    finally:
        connection.close()


def list_tasks(database: Database, status: str = "open") -> list[dict]:
    if status not in {"open", "completed", "cancelled", "all"}:
        raise ValueError("Status must be open, completed, cancelled or all.")

    sql = """
        SELECT id, title, deadline, priority, status, created_at, completed_at
        FROM tasks
    """
    params: Iterable[object]
    if status == "all":
        sql += " ORDER BY status = 'open' DESC, deadline IS NULL, deadline, priority DESC, id"
        params = ()
    else:
        sql += " WHERE status = ? ORDER BY deadline IS NULL, deadline, priority DESC, id"
        params = (status,)

    rows = database.fetchall(sql, params)
    return [dict(row) for row in rows]


def update_task(database: Database, task_id: int, **changes: object) -> bool:
    allowed = {"title", "deadline", "priority", "status"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValueError(f"Unknown task field(s): {', '.join(sorted(unknown))}")
    if not changes:
        return False

    if "priority" in changes and changes["priority"] not in VALID_PRIORITIES:
        raise ValueError("Priority must be low, medium, high or urgent.")
    if "status" in changes and changes["status"] not in {"open", "completed", "cancelled"}:
        raise ValueError("Status must be open, completed or cancelled.")
    if "title" in changes and not str(changes["title"]).strip():
        raise ValueError("Task title cannot be empty.")

    assignments = []
    params: list[object] = []
    for key, value in changes.items():
        assignments.append(f"{key} = ?")
        params.append(str(value).strip() if isinstance(value, str) else value)

    if "status" in changes:
        assignments.append("completed_at = ?")
        params.append(utc_now_iso() if changes["status"] in {"completed", "cancelled"} else None)

    params.append(task_id)
    connection = database.connect()
    try:
        cursor = connection.execute(
            f"UPDATE tasks SET {', '.join(assignments)} WHERE id = ?",
            params,
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def complete_task(database: Database, task_id: int) -> bool:
    return update_task(database, task_id, status="completed")

