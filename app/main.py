import logging
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pymongo.errors import PyMongoError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import get_settings
from app.exceptions import AppError, app_error_handler, error_response, mongo_error_handler
from app.routers import auth, collections, connections, databases, documents, import_export, queries
from app.security import (
    get_authenticated_user,
    is_allowed_host_header,
    require_local_host,
    verify_origin,
)
from app.templating import templates

APP_DIR = Path(__file__).resolve().parent

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)
AUTH_EXEMPT_PATHS = {"/health", "/login"}


def is_auth_exempt_path(path: str) -> bool:
    return path in AUTH_EXEMPT_PATHS or path.startswith("/static/")


def wants_html_response(request: Request) -> bool:
    accepts_html = "text/html" in request.headers.get("accept", "")
    return not request.url.path.startswith("/api/") or accepts_html


def login_redirect_path(request: Request) -> str:
    path = request.url.path
    if request.url.query:
        path = f"{path}?{request.url.query}"
    return f"/login?{urlencode({'next': path})}"


def create_app() -> FastAPI:
    require_local_host(get_settings().safe_host())
    app = FastAPI(title="MongoDB Local Admin", version="0.1.0")
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1", "127.0.1.1", "quanlidb", "[::1]"],
    )
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(PyMongoError, mongo_error_handler)

    @app.middleware("http")
    async def request_logging_and_headers(request: Request, call_next):
        if not is_allowed_host_header(request.headers.get("host")):
            return JSONResponse(
                error_response("INVALID_HOST", "Host không được phép"), status_code=403
            )
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            try:
                verify_origin(request)
            except HTTPException as exc:
                return JSONResponse(
                    error_response("INVALID_ORIGIN", "Origin không được phép"),
                    status_code=exc.status_code,
                )
        authenticated_user = get_authenticated_user(request)
        if authenticated_user:
            request.state.auth_user = authenticated_user
        if not authenticated_user and not is_auth_exempt_path(request.url.path):
            if wants_html_response(request):
                return RedirectResponse(login_redirect_path(request), status_code=303)
            return JSONResponse(
                error_response("AUTH_REQUIRED", "Vui lòng đăng nhập"), status_code=401
            )
        start = time.perf_counter()
        response = await call_next(request)
        if authenticated_user:
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"
        nonce = secrets.token_urlsafe(16)
        wants_html = wants_html_response(request)
        if response.status_code == 401 and wants_html and request.url.path != "/login":
            response = HTMLResponse(
                f"""
                <!doctype html>
                <html lang=\"vi\">
                <head><meta charset=\"utf-8\"><title>Redirecting</title></head>
                <body>
                  <script nonce=\"{nonce}\">
                    alert('Phiên kết nối đã hết hạn. Vui lòng kết nối lại.');
                    window.location.replace('/');
                  </script>
                </body>
                </html>
                """,
                status_code=401,
            )
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data:; font-src 'self' https://cdn.jsdelivr.net; "
            "connect-src 'self'; object-src 'none'; base-uri 'self'"
        )
        logger.info(
            "request endpoint=%s method=%s status=%s elapsed_ms=%s",
            request.url.path,
            request.method,
            response.status_code,
            elapsed_ms,
        )
        return response

    @app.get("/health")
    def health():
        return {"success": True, "data": {"status": "ok"}}

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error at %s", request.url.path)
        wants_html = "text/html" in request.headers.get("accept", "")
        if wants_html:
            return templates.TemplateResponse(
                request,
                "error.html",
                {"code": "INTERNAL_ERROR", "message": "Lỗi hệ thống"},
                status_code=500,
            )
        return JSONResponse(error_response("INTERNAL_ERROR", "Lỗi hệ thống"), status_code=500)

    app.include_router(auth.router)
    app.include_router(connections.router)
    app.include_router(databases.router)
    app.include_router(collections.router)
    app.include_router(import_export.router)
    app.include_router(queries.router)
    app.include_router(documents.router)

    return app


app = create_app()

_ = get_settings()
