import json
from typing import Any

from app.config import get_settings
from app.exceptions import AppError

BLOCKED_OPERATORS = {"$where", "$function", "$accumulator", "$expr"}
BLOCKED_AGGREGATION_STAGES = {"$out", "$merge", "$lookup", "$graphLookup", "$unionWith"}
VALID_SORT_VALUES = {-1, 1}


def parse_json_object(raw: str | None, field_name: str, *, allow_empty: bool = True) -> dict[str, Any]:
    if raw is None or raw.strip() == "":
        if allow_empty:
            return {}
        raise AppError("INVALID_JSON", f"{field_name} không được rỗng")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AppError("INVALID_JSON", f"{field_name} JSON không hợp lệ") from exc
    if not isinstance(value, dict):
        raise AppError("INVALID_JSON", f"{field_name} phải là JSON object")
    reject_blocked_operators(value)
    return value


def parse_json_array(raw: str | None, field_name: str) -> list[dict[str, Any]]:
    if raw is None or raw.strip() == "":
        return []
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AppError("INVALID_JSON", f"{field_name} JSON không hợp lệ") from exc
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise AppError("INVALID_JSON", f"{field_name} phải là JSON array object")
    for item in value:
        reject_blocked_operators(item)
    return value


def reject_blocked_operators(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in BLOCKED_OPERATORS:
                raise AppError("UNSAFE_QUERY", f"Không hỗ trợ operator nguy hiểm: {key}")
            reject_blocked_operators(item)
    elif isinstance(value, list):
        for item in value:
            reject_blocked_operators(item)


def validate_pipeline(pipeline: list[dict[str, Any]]) -> None:
    for stage in pipeline:
        for key in stage:
            if key in BLOCKED_AGGREGATION_STAGES:
                raise AppError("UNSAFE_QUERY", f"Không hỗ trợ aggregation stage: {key}")
        reject_blocked_operators(stage)


def clamp_limit(limit: int | str | None, default: int = 20) -> int:
    try:
        parsed = int(limit) if limit is not None else default
    except (TypeError, ValueError) as exc:
        raise AppError("INVALID_LIMIT", "Limit phải là số nguyên") from exc
    if parsed < 1:
        return default
    return min(parsed, get_settings().max_query_limit)


def parse_skip(skip: int | str | None) -> int:
    try:
        parsed = int(skip or 0)
    except (TypeError, ValueError) as exc:
        raise AppError("INVALID_SKIP", "Skip phải là số nguyên") from exc
    return max(parsed, 0)


def parse_page(page: int | str | None) -> int:
    try:
        parsed = int(page or 1)
    except (TypeError, ValueError) as exc:
        raise AppError("INVALID_PAGE", "Page phải là số nguyên") from exc
    return max(parsed, 1)


def parse_sort(raw: str | None) -> list[tuple[str, int]] | None:
    sort_doc = parse_json_object(raw, "Sort") if raw else {}
    if not sort_doc:
        return None
    result = []
    for field, direction in sort_doc.items():
        if direction not in VALID_SORT_VALUES:
            raise AppError("INVALID_SORT", "Sort chỉ nhận 1 hoặc -1")
        result.append((field, direction))
    return result


def build_simple_filter(conditions: list[dict[str, Any]], mode: str = "AND") -> dict[str, Any]:
    parsed = []
    for condition in conditions:
        field = str(condition.get("field", "")).strip()
        operator = condition.get("operator")
        value = condition.get("value")
        if not field:
            continue
        parsed.append(_condition_to_query(field, operator, value))
    if not parsed:
        return {}
    if len(parsed) == 1:
        return parsed[0]
    return {"$or" if mode == "OR" else "$and": parsed}


def _condition_to_query(field: str, operator: str, value: Any) -> dict[str, Any]:
    if operator == "equals":
        return {field: value}
    if operator == "not equals":
        return {field: {"$ne": value}}
    if operator == "contains":
        return {field: {"$regex": str(value), "$options": "i"}}
    if operator == "starts with":
        return {field: {"$regex": f"^{value}", "$options": "i"}}
    if operator == "greater than":
        return {field: {"$gt": value}}
    if operator == "less than":
        return {field: {"$lt": value}}
    if operator == "exists":
        return {field: {"$exists": str(value).lower() not in {"false", "0", "no"}}}
    if operator == "in":
        values = value if isinstance(value, list) else [item.strip() for item in str(value).split(",")]
        return {field: {"$in": values}}
    raise AppError("INVALID_FILTER", "Operator lọc không hợp lệ")
