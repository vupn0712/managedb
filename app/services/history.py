from collections import deque
from datetime import UTC, datetime
from typing import Any

MAX_HISTORY = 100
_history: deque[dict[str, Any]] = deque(maxlen=MAX_HISTORY)


def add_query_history(entry: dict[str, Any]) -> None:
    safe_entry = {
        "database": entry.get("database"),
        "collection": entry.get("collection"),
        "operation": entry.get("operation"),
        "query": entry.get("query"),
        "projection": entry.get("projection"),
        "sort": entry.get("sort"),
        "limit": entry.get("limit"),
        "execution_ms": entry.get("execution_ms"),
        "success": bool(entry.get("success")),
        "error": entry.get("error"),
        "created_at": datetime.now(UTC).isoformat(),
    }
    _history.appendleft(safe_entry)


def list_query_history() -> list[dict[str, Any]]:
    return list(_history)


def clear_query_history() -> None:
    _history.clear()
