from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette import status

from app.database import connection_manager
from app.exceptions import AppError, success_response
from app.security import csrf_form, csrf_header
from app.services.saved_connections import (
    delete_saved_connection,
    list_saved_connections,
    load_connection_uri,
    save_connection,
)
from app.templating import safe_list_saved_connections, templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    active = connection_manager.active
    databases = []
    error = None
    if active:
        try:
            databases = connection_manager.service().list_databases()
        except Exception:
            error = "Không tải được danh sách database"
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "active": active,
            "databases": databases,
            "saved_connections": safe_list_saved_connections(),
            "error": error,
        },
    )


@router.post("/connect")
def connect_form(
    _: None = Depends(csrf_form),
    name: str = Form("local"),
    uri: str = Form(""),
    saved_name: str = Form(""),
    save: bool = Form(False),
):
    target_uri = load_connection_uri(saved_name) if saved_name else uri
    connection_name = saved_name or name
    connection_manager.connect(name=connection_name, uri=target_uri)
    if save and not saved_name:
        save_connection(name=connection_name, uri=target_uri)
    return RedirectResponse("/databases", status.HTTP_303_SEE_OTHER)


@router.post("/test-connection")
def test_connection_form(
    _: None = Depends(csrf_form),
    name: str = Form("local"),
    uri: str = Form(...),
    save: bool = Form(False),
):
    active = connection_manager.connect(name=name, uri=uri)
    if save:
        save_connection(name=active.name, uri=uri)
    return RedirectResponse("/databases?message=Kết nối thành công", status.HTTP_303_SEE_OTHER)


@router.post("/api/connections/test")
def test_connection_api(payload: dict[str, str], _: None = Depends(csrf_header)):
    uri = payload.get("uri")
    if not uri:
        raise AppError("INVALID_CONNECTION", "Thiếu MongoDB URI")
    connection_manager.test(uri)
    return success_response({"message": "Kết nối thành công"})


@router.post("/api/connections/connect")
def connect_api(payload: dict[str, str], _: None = Depends(csrf_header)):
    saved_name = payload.get("saved_name") or ""
    uri = load_connection_uri(saved_name) if saved_name else payload.get("uri")
    name = saved_name or payload.get("name", "local")
    if not uri:
        raise AppError("INVALID_CONNECTION", "Thiếu MongoDB URI")
    active = connection_manager.connect(name=name, uri=uri)
    if payload.get("save") and not saved_name:
        save_connection(name=name, uri=uri)
    return success_response({"name": active.name, "uri": active.safe_uri})


@router.get("/api/connections/saved")
def saved_connections_api():
    return success_response({"connections": list_saved_connections()})


@router.post("/saved-connections/{name}/delete")
def delete_saved_connection_form(name: str, _: None = Depends(csrf_form)):
    delete_saved_connection(name)
    return RedirectResponse("/", status.HTTP_303_SEE_OTHER)


@router.post("/saved-connections/delete")
def delete_saved_connection_by_form(name: str = Form(...), _: None = Depends(csrf_form)):
    delete_saved_connection(name)
    return RedirectResponse("/", status.HTTP_303_SEE_OTHER)
