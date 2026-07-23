from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from starlette import status
from starlette.responses import RedirectResponse

from app.routers.databases import require_service
from app.security import csrf_form
from app.exceptions import AppError
from app.services.import_export import export_csv, export_json, export_jsonl, parse_import_content

MAX_UPLOAD_BYTES = 2_000_000
from app.services.query_parser import clamp_limit, parse_json_object
from app.templating import templates

router = APIRouter()


def _download_response(content: str, media_type: str, filename: str) -> Response:
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/databases/{database}/{collection}/import-export", response_class=HTMLResponse)
def import_export_page(request: Request, database: str, collection: str):
    return templates.TemplateResponse(
        request, "import_export.html", {"database": database, "collection": collection}
    )


@router.get("/databases/{database}/{collection}/export")
def export_collection(database: str, collection: str, format: str = "json", filter: str = "{}"):
    service = require_service()
    filter_doc = parse_json_object(filter, "Filter")
    documents = service.find_documents(database, collection, filter_doc, None, None, clamp_limit(1000), 0)
    if format == "csv":
        return _download_response(export_csv(documents), "text/csv", f"{database}.{collection}.csv")
    if format == "jsonl":
        return _download_response(
            export_jsonl(documents), "application/x-ndjson", f"{database}.{collection}.jsonl"
        )
    return _download_response(export_json(documents), "application/json", f"{database}.{collection}.json")


@router.post("/databases/{database}/{collection}/import")
async def import_collection(
    database: str,
    collection: str,
    _: None = Depends(csrf_form),
    file: UploadFile = File(...),
    file_type: str = Form("json"),
    mode: str = Form("insert"),
):
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise AppError("IMPORT_TOO_LARGE", "File import vượt quá 2MB")
    content = raw.decode("utf-8")
    records, errors = parse_import_content(content, file_type)
    service = require_service()
    inserted = 0
    for record in records:
        try:
            if mode == "upsert":
                service.upsert_document(database, collection, record)
            else:
                service.insert_document(database, collection, record)
            inserted += 1
        except Exception:
            errors.append("Record import lỗi")
    return RedirectResponse(
        f"/databases/{database}/{collection}/import-export?inserted={inserted}&errors={len(errors)}",
        status.HTTP_303_SEE_OTHER,
    )
