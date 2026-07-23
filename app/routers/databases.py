from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.database import connection_manager
from app.exceptions import AppError, success_response
from app.templating import templates

router = APIRouter()


def require_service():
    try:
        return connection_manager.service()
    except RuntimeError as exc:
        raise AppError("NOT_CONNECTED", "Phiên kết nối đã hết hạn. Vui lòng kết nối lại.", 401) from exc


@router.get("/databases", response_class=HTMLResponse)
def databases_page(request: Request):
    service = require_service()
    databases = service.list_databases()
    return templates.TemplateResponse(request, "database.html", {"databases": databases})


@router.get("/api/databases")
def list_databases_api():
    return success_response(require_service().list_databases())
