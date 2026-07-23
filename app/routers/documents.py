import json
import math
from typing import Any

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette import status

from app.exceptions import success_response
from app.models import QueryRequest
from app.routers.databases import require_service
from app.security import csrf_form, csrf_header
from app.services.bson_helper import dumps_pretty, parse_document_json
from app.services.mongodb_service import coerce_object_id_filter
from app.services.query_parser import clamp_limit, parse_json_object, parse_page, parse_skip, parse_sort
from app.templating import templates

router = APIRouter()

PAGE_SIZES = [20, 50, 100]


def _quick_sort(field: str, direction: int | str) -> list[tuple[str, int]] | None:
    clean_field = field.strip()
    if not clean_field:
        return None
    clean_direction = 1 if str(direction) == "1" else -1
    return [(clean_field, clean_direction)]


def _documents_context(
    request: Request,
    database: str,
    collection: str,
    filter_text: str = "{}",
    sort_text: str = "{}",
    projection_text: str = "{}",
    page: int | str = 1,
    page_size: int | str = 20,
    search: str = "",
    sort_field: str = "",
    sort_dir: int | str = -1,
) -> dict[str, Any]:
    service = require_service()
    current_page = parse_page(page)
    limit = clamp_limit(page_size, 20)
    skip = (current_page - 1) * limit
    filter_doc = coerce_object_id_filter(parse_json_object(filter_text, "Filter"))
    projection = parse_json_object(projection_text, "Projection") if projection_text.strip() else None
    sort = _quick_sort(sort_field, sort_dir) or parse_sort(sort_text)
    sort_text = json.dumps({sort_field: int(sort_dir)}, ensure_ascii=False) if sort_field else sort_text
    if search.strip():
        documents, total = service.search_documents_any_value(
            database, collection, search, filter_doc, projection, sort, limit, skip
        )
    else:
        total = service.count_documents(database, collection, filter_doc)
        documents = service.find_documents(database, collection, filter_doc, projection, sort, limit, skip)
    fields = sorted({field for doc in documents for field in doc.keys()})[:12]
    sortable_fields = fields
    return {
        "request": request,
        "database": database,
        "collection": collection,
        "documents": documents,
        "documents_json": [dumps_pretty(doc) for doc in documents],
        "fields": fields,
        "sortable_fields": sortable_fields,
        "sort_field": sort_field,
        "sort_dir": int(sort_dir) if str(sort_dir) in {"1", "-1"} else -1,
        "filter_text": filter_text,
        "sort_text": sort_text,
        "projection_text": projection_text,
        "search": search,
        "page": current_page,
        "page_size": limit,
        "page_sizes": PAGE_SIZES,
        "total": total,
        "total_pages": max(math.ceil(total / limit), 1),
    }


@router.get("/databases/{database}/{collection}", response_class=HTMLResponse)
def documents_page(
    request: Request,
    database: str,
    collection: str,
    filter: str = Query("{}"),
    sort: str = Query("{}"),
    projection: str = Query("{}"),
    page: int = Query(1),
    page_size: int = Query(20),
    search: str = Query(""),
    sort_field: str = Query(""),
    sort_dir: int = Query(-1),
):
    return templates.TemplateResponse(
        request,
        "collection.html",
        _documents_context(
            request,
            database,
            collection,
            filter,
            sort,
            projection,
            page,
            page_size,
            search,
            sort_field,
            sort_dir,
        ),
    )


@router.get("/api/databases/{database}/collections/{collection}/documents")
def list_documents_api(
    database: str,
    collection: str,
    filter: str = "{}",
    sort: str = "{}",
    projection: str = "{}",
    limit: int = 20,
    skip: int = 0,
):
    service = require_service()
    filter_doc = coerce_object_id_filter(parse_json_object(filter, "Filter"))
    projection_doc = parse_json_object(projection, "Projection") if projection.strip() else None
    docs = service.find_documents(
        database,
        collection,
        filter_doc,
        projection_doc,
        parse_sort(sort),
        clamp_limit(limit),
        parse_skip(skip),
    )
    return success_response({"documents": docs})


@router.post("/api/databases/{database}/collections/{collection}/find")
def find_documents_api(
    database: str,
    collection: str,
    payload: QueryRequest,
    _: None = Depends(csrf_header),
):
    service = require_service()
    filter_doc = coerce_object_id_filter(payload.filter)
    sort = list(payload.sort.items()) if payload.sort else None
    docs = service.find_documents(
        database,
        collection,
        filter_doc,
        payload.projection,
        sort,
        clamp_limit(payload.limit),
        parse_skip(payload.skip),
    )
    total = service.count_documents(database, collection, filter_doc)
    return success_response({"documents": docs, "total": total})


@router.get("/databases/{database}/{collection}/new", response_class=HTMLResponse)
def new_document_page(
    request: Request,
    database: str,
    collection: str,
    clone_from: str = Query(""),
):
    document_json = "{\n  \n}"
    is_clone = False
    if clone_from:
        document = require_service().get_document(database, collection, clone_from)
        clone_document = {key: value for key, value in document.items() if key != "_id"}
        document_json = dumps_pretty(clone_document)
        is_clone = True
    return templates.TemplateResponse(
        request,
        "document_form.html",
        {
            "database": database,
            "collection": collection,
            "document_id": None,
            "document_json": document_json,
            "is_clone": is_clone,
            "clone_from": clone_from,
        },
    )


@router.post("/databases/{database}/{collection}")
def create_document_form(
    database: str,
    collection: str,
    _: None = Depends(csrf_form),
    document: str = Form(...),
):
    require_service().insert_document(database, collection, parse_document_json(document))
    return RedirectResponse(f"/databases/{database}/{collection}", status.HTTP_303_SEE_OTHER)


@router.post("/api/databases/{database}/collections/{collection}/documents")
def create_document_api(
    database: str,
    collection: str,
    payload: dict[str, Any],
    _: None = Depends(csrf_header),
):
    inserted_id = require_service().insert_document(database, collection, payload)
    return success_response({"inserted_id": inserted_id})


@router.get("/databases/{database}/{collection}/{document_id}", response_class=HTMLResponse)
def edit_document_page(request: Request, database: str, collection: str, document_id: str):
    document = require_service().get_document(database, collection, document_id)
    return templates.TemplateResponse(
        request,
        "document_form.html",
        {
            "database": database,
            "collection": collection,
            "document_id": document_id,
            "document_json": dumps_pretty(document),
        },
    )


@router.post("/databases/{database}/{collection}/{document_id}")
def update_document_form(
    database: str,
    collection: str,
    document_id: str,
    _: None = Depends(csrf_form),
    document: str = Form(...),
):
    require_service().update_document(database, collection, document_id, parse_document_json(document))
    return RedirectResponse(f"/databases/{database}/{collection}", status.HTTP_303_SEE_OTHER)


@router.put("/api/databases/{database}/collections/{collection}/documents/{document_id}")
def update_document_api(
    database: str,
    collection: str,
    document_id: str,
    payload: dict[str, Any],
    _: None = Depends(csrf_header),
):
    modified = require_service().update_document(database, collection, document_id, payload)
    return success_response({"modified_count": modified})


@router.post("/databases/{database}/{collection}/{document_id}/delete")
def delete_document_form(
    database: str,
    collection: str,
    document_id: str,
    _: None = Depends(csrf_form),
):
    require_service().delete_document(database, collection, document_id)
    return RedirectResponse(f"/databases/{database}/{collection}", status.HTTP_303_SEE_OTHER)


@router.delete("/api/databases/{database}/collections/{collection}/documents/{document_id}")
def delete_document_api(
    database: str,
    collection: str,
    document_id: str,
    _: None = Depends(csrf_header),
):
    deleted = require_service().delete_document(database, collection, document_id)
    return success_response({"deleted_count": deleted})
