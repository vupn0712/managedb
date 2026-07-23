import json

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse

from app.exceptions import success_response
from app.models import AggregateRequest, QueryRequest
from app.routers.databases import require_service
from app.security import csrf_form, csrf_header
from app.services.bson_helper import dumps_pretty
from app.services.history import add_query_history, list_query_history
from app.services.mongodb_service import coerce_object_id_filter
from app.services.query_parser import clamp_limit, parse_json_array, parse_json_object, parse_skip, parse_sort
from app.templating import templates

router = APIRouter()


@router.get("/query", response_class=HTMLResponse)
def query_page(request: Request):
    service = require_service()
    return templates.TemplateResponse(
        request,
        "query.html",
        {"databases": service.list_databases(), "history": list_query_history()},
    )


@router.post("/query", response_class=HTMLResponse)
def run_query_form(
    request: Request,
    database: str = Form(...),
    collection: str = Form(...),
    operation: str = Form("find"),
    filter: str = Form("{}"),
    projection: str = Form("{}"),
    sort: str = Form("{}"),
    pipeline: str = Form("[]"),
    limit: int = Form(20),
    skip: int = Form(0),
    _: None = Depends(csrf_form),
):
    service = require_service()
    result = None
    error = None
    query_ran = {}
    execution_ms = 0
    try:
        safe_limit = clamp_limit(limit)
        if operation == "aggregate":
            pipeline_doc = parse_json_array(pipeline, "Pipeline")
            result, execution_ms = service.time_call(service.aggregate, database, collection, pipeline_doc, safe_limit)
            query_ran = {"pipeline": pipeline_doc, "limit": safe_limit}
        elif operation == "count":
            filter_doc = coerce_object_id_filter(parse_json_object(filter, "Filter"))
            result, execution_ms = service.time_call(service.count_documents, database, collection, filter_doc)
            query_ran = {"filter": filter_doc}
        else:
            filter_doc = coerce_object_id_filter(parse_json_object(filter, "Filter"))
            projection_doc = parse_json_object(projection, "Projection") if projection.strip() else None
            sort_doc = parse_sort(sort)
            result, execution_ms = service.time_call(
                service.find_documents,
                database,
                collection,
                filter_doc,
                projection_doc,
                sort_doc,
                safe_limit,
                parse_skip(skip),
            )
            query_ran = {"filter": filter_doc, "projection": projection_doc, "sort": sort_doc, "limit": safe_limit, "skip": skip}
        add_query_history(
            {
                "database": database,
                "collection": collection,
                "operation": operation,
                "query": query_ran,
                "limit": limit,
                "execution_ms": execution_ms,
                "success": True,
            }
        )
    except Exception as exc:
        error = "Query không hợp lệ hoặc MongoDB từ chối thao tác"
        add_query_history(
            {
                "database": database,
                "collection": collection,
                "operation": operation,
                "query": query_ran,
                "limit": limit,
                "success": False,
                "error": error,
            }
        )
    return templates.TemplateResponse(
        request,
        "query.html",
        {
            "databases": service.list_databases(),
            "history": list_query_history(),
            "database": database,
            "collection": collection,
            "operation": operation,
            "filter": filter,
            "projection": projection,
            "sort": sort,
            "pipeline": pipeline,
            "limit": limit,
            "skip": skip,
            "result": dumps_pretty(result),
            "record_count": len(result) if isinstance(result, list) else result,
            "execution_ms": execution_ms,
            "query_ran": json.dumps(query_ran, ensure_ascii=False, indent=2, default=str),
            "error": error,
        },
    )


@router.post("/api/databases/{database}/collections/{collection}/aggregate")
def aggregate_api(
    database: str,
    collection: str,
    payload: AggregateRequest,
    _: None = Depends(csrf_header),
):
    docs = require_service().aggregate(database, collection, payload.pipeline, clamp_limit(payload.limit))
    return success_response({"documents": docs, "total": len(docs)})


@router.post("/api/databases/{database}/collections/{collection}/count")
def count_api(
    database: str,
    collection: str,
    payload: QueryRequest,
    _: None = Depends(csrf_header),
):
    total = require_service().count_documents(database, collection, coerce_object_id_filter(payload.filter))
    return success_response({"total": total})
