from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette import status

from app.exceptions import success_response
from app.models import IndexRequest
from app.routers.databases import require_service
from app.security import csrf_form, csrf_header
from app.services.query_parser import parse_json_object
from app.templating import templates

router = APIRouter()


@router.get("/databases/{database}", response_class=HTMLResponse)
def database_page(request: Request, database: str):
    service = require_service()
    collections = service.list_collections(database)
    return templates.TemplateResponse(
        request, "database.html", {"database": database, "collections": collections}
    )


@router.get("/api/databases/{database}/collections")
def list_collections_api(database: str):
    return success_response(require_service().list_collections(database))


@router.get("/databases/{database}/{collection}/indexes", response_class=HTMLResponse)
def indexes_page(request: Request, database: str, collection: str):
    service = require_service()
    indexes = service.list_indexes(database, collection)
    return templates.TemplateResponse(
        request,
        "indexes.html",
        {"database": database, "collection": collection, "indexes": indexes},
    )


@router.get("/api/databases/{database}/collections/{collection}/indexes")
def list_indexes_api(database: str, collection: str):
    return success_response(require_service().list_indexes(database, collection))


@router.post("/databases/{database}/{collection}/indexes")
def create_index_form(
    database: str,
    collection: str,
    _: None = Depends(csrf_form),
    keys: str = Form(...),
    unique: bool = Form(False),
    sparse: bool = Form(False),
    name: str = Form(""),
):
    key_doc = parse_json_object(keys, "Index keys", allow_empty=False)
    require_service().create_index(database, collection, key_doc, unique, sparse, name or None)
    return RedirectResponse(f"/databases/{database}/{collection}/indexes", status.HTTP_303_SEE_OTHER)


@router.post("/api/databases/{database}/collections/{collection}/indexes")
def create_index_api(
    database: str,
    collection: str,
    payload: IndexRequest,
    _: None = Depends(csrf_header),
):
    name = require_service().create_index(
        database, collection, payload.keys, payload.unique, payload.sparse, payload.name
    )
    return success_response({"name": name})


@router.post("/databases/{database}/{collection}/indexes/{index_name}/delete")
def delete_index_form(
    database: str, collection: str, index_name: str, _: None = Depends(csrf_form)
):
    require_service().drop_index(database, collection, index_name)
    return RedirectResponse(f"/databases/{database}/{collection}/indexes", status.HTTP_303_SEE_OTHER)


@router.delete("/api/databases/{database}/collections/{collection}/indexes/{index_name}")
def delete_index_api(
    database: str,
    collection: str,
    index_name: str,
    _: None = Depends(csrf_header),
):
    require_service().drop_index(database, collection, index_name)
    return success_response({"deleted": index_name})
