from typing import Any

UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def format_bytes(value: Any) -> str:
    try:
        size = float(value or 0)
    except (TypeError, ValueError):
        size = 0.0
    unit_index = 0
    while abs(size) >= 1024 and unit_index < len(UNITS) - 1:
        size /= 1024
        unit_index += 1
    if unit_index == 0:
        return f"{int(size)} {UNITS[unit_index]}"
    return f"{size:.2f} {UNITS[unit_index]}"
