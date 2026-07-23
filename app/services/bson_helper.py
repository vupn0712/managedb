import base64
import json
import re
import uuid
from datetime import date, datetime
from typing import Any

from bson import Binary, Decimal128, ObjectId, Regex, Timestamp, json_util
from bson.errors import InvalidId

from app.exceptions import AppError


def serialize_bson(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal128):
        return str(value)
    if isinstance(value, (Binary, bytes, bytearray, memoryview)):
        return {"$binary": base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Timestamp):
        return {"$timestamp": {"t": value.time, "i": value.inc}}
    if isinstance(value, Regex):
        return {"$regex": value.pattern, "$options": value.flags}
    if isinstance(value, re.Pattern):
        return {"$regex": value.pattern, "$options": ""}
    if isinstance(value, list):
        return [serialize_bson(item) for item in value]
    if isinstance(value, tuple):
        return [serialize_bson(item) for item in value]
    if isinstance(value, dict):
        return {str(key): serialize_bson(item) for key, item in value.items()}
    return value


def dumps_pretty(value: Any) -> str:
    return json.dumps(serialize_bson(value), ensure_ascii=False, indent=2, default=str)


def parse_extended_json(raw: str) -> Any:
    try:
        return json_util.loads(raw)
    except Exception as exc:
        raise AppError("INVALID_JSON", "JSON không hợp lệ") from exc


def parse_document_json(raw: str) -> dict[str, Any]:
    document = parse_extended_json(raw)
    if not isinstance(document, dict):
        raise AppError("INVALID_DOCUMENT", "Document phải là JSON object")
    return normalize_object_ids(document)


def normalize_object_ids(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ObjectId(item) if key == "_id" and isinstance(item, str) and ObjectId.is_valid(item) else normalize_object_ids(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [normalize_object_ids(item) for item in value]
    return value


def require_object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise AppError("INVALID_OBJECT_ID", "ObjectId không hợp lệ") from exc
