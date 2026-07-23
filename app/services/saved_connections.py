import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.exceptions import AppError
from app.security import sanitize_mongodb_uri

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_DIR = PROJECT_ROOT / ".local"
CONNECTIONS_FILE = LOCAL_DIR / "connections.json"
KEY_FILE = LOCAL_DIR / "connections.key"


def list_saved_connections() -> list[dict[str, str]]:
    return [
        {"name": item["name"], "safe_uri": item["safe_uri"], "updated_at": item.get("updated_at", "")}
        for item in _read_store()
    ]


def save_connection(name: str, uri: str) -> None:
    clean_name = name.strip()
    if not clean_name:
        raise AppError("INVALID_CONNECTION", "Tên connection không hợp lệ")
    now = datetime.now(UTC).isoformat()
    encrypted_uri = _fernet().encrypt(uri.encode("utf-8")).decode("ascii")
    current = [item for item in _read_store() if item["name"] != clean_name]
    current.append(
        {
            "name": clean_name,
            "safe_uri": sanitize_mongodb_uri(uri),
            "encrypted_uri": encrypted_uri,
            "created_at": now,
            "updated_at": now,
        }
    )
    _write_store(sorted(current, key=lambda item: item["name"].lower()))


def load_connection_uri(name: str) -> str:
    for item in _read_store():
        if item["name"] == name:
            try:
                return _fernet().decrypt(item["encrypted_uri"].encode("ascii")).decode("utf-8")
            except InvalidToken as exc:
                raise AppError("SAVED_CONNECTION_INVALID", "Không giải mã được connection đã lưu") from exc
    raise AppError("SAVED_CONNECTION_NOT_FOUND", "Không tìm thấy connection đã lưu", 404)


def delete_saved_connection(name: str) -> None:
    current = _read_store()
    next_items = [item for item in current if item["name"] != name]
    if len(next_items) == len(current):
        raise AppError("SAVED_CONNECTION_NOT_FOUND", "Không tìm thấy connection đã lưu", 404)
    _write_store(next_items)


def _fernet() -> Fernet:
    LOCAL_DIR.mkdir(mode=0o700, exist_ok=True)
    if not KEY_FILE.exists():
        KEY_FILE.write_bytes(Fernet.generate_key())
        os.chmod(KEY_FILE, 0o600)
    return Fernet(KEY_FILE.read_bytes())


def _read_store() -> list[dict[str, Any]]:
    if not CONNECTIONS_FILE.exists():
        return []
    try:
        data = json.loads(CONNECTIONS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AppError("SAVED_CONNECTIONS_CORRUPT", "File saved connections bị lỗi") from exc
    if not isinstance(data, list):
        raise AppError("SAVED_CONNECTIONS_CORRUPT", "File saved connections bị lỗi")
    return [item for item in data if isinstance(item, dict) and "name" in item and "encrypted_uri" in item]


def _write_store(items: list[dict[str, Any]]) -> None:
    LOCAL_DIR.mkdir(mode=0o700, exist_ok=True)
    CONNECTIONS_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(CONNECTIONS_FILE, 0o600)
