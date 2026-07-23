import logging
from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.security import create_csrf_token
from app.services.formatting import format_bytes
from app.services.saved_connections import list_saved_connections

APP_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)


def safe_list_saved_connections() -> list[dict[str, str]]:
    try:
        return list_saved_connections()
    except Exception:
        logger.exception("Unable to load saved connections")
        return []


templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
templates.env.globals["csrf_token"] = create_csrf_token
templates.env.globals["list_saved_connections"] = safe_list_saved_connections
templates.env.filters["format_bytes"] = format_bytes
