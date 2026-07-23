import csv
import io
import json
from typing import Any

from app.exceptions import AppError
from app.services.bson_helper import serialize_bson

MAX_IMPORT_RECORDS = 1000
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def export_json(documents: list[dict[str, Any]]) -> str:
    return json.dumps(serialize_bson(documents), ensure_ascii=False, indent=2)


def export_jsonl(documents: list[dict[str, Any]]) -> str:
    return "\n".join(json.dumps(serialize_bson(doc), ensure_ascii=False) for doc in documents)


def export_csv(documents: list[dict[str, Any]]) -> str:
    serialized = [serialize_bson(doc) for doc in documents]
    fields = sorted({key for doc in serialized for key in doc.keys()})
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for doc in serialized:
        writer.writerow({key: _csv_value(doc.get(key)) for key in fields})
    return output.getvalue()


def parse_import_content(content: str, file_type: str) -> tuple[list[dict[str, Any]], list[str]]:
    if file_type == "json":
        return _parse_json(content)
    if file_type == "jsonl":
        return _parse_jsonl(content)
    if file_type == "csv":
        return _parse_csv(content)
    raise AppError("INVALID_IMPORT_TYPE", "Định dạng import không hợp lệ")


def _parse_json(content: str) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        value = json.loads(content)
    except json.JSONDecodeError as exc:
        raise AppError("INVALID_JSON", "File JSON không hợp lệ") from exc
    records = value if isinstance(value, list) else [value]
    limited_records = records[:MAX_IMPORT_RECORDS]
    valid = [record for record in limited_records if isinstance(record, dict)]
    errors = [
        f"Record {index + 1} không phải object"
        for index, record in enumerate(limited_records)
        if not isinstance(record, dict)
    ]
    if len(records) > MAX_IMPORT_RECORDS:
        errors.append(f"Chỉ import tối đa {MAX_IMPORT_RECORDS} records mỗi lần")
    return valid, errors


def _parse_jsonl(content: str) -> tuple[list[dict[str, Any]], list[str]]:
    valid: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, line in enumerate(content.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            errors.append(f"Dòng {index}: JSON không hợp lệ")
            continue
        if index > MAX_IMPORT_RECORDS:
            errors.append(f"Chỉ import tối đa {MAX_IMPORT_RECORDS} records mỗi lần")
            break
        if isinstance(record, dict):
            valid.append(record)
        else:
            errors.append(f"Dòng {index}: không phải object")
    return valid, errors


def _parse_csv(content: str) -> tuple[list[dict[str, Any]], list[str]]:
    reader = csv.DictReader(io.StringIO(content))
    return [dict(row) for row in reader], []


def _csv_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and value.startswith(CSV_FORMULA_PREFIXES):
        return f"'{value}"
    return value
