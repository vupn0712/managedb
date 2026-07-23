import hashlib
import time
from threading import RLock

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from starlette import status
from starlette.responses import RedirectResponse, Response

from app.config import get_settings
from app.security import (
    AUTH_COOKIE_NAME,
    create_auth_token,
    csrf_form,
    get_authenticated_user,
    safe_next_path,
    verify_login_credentials,
)
from app.templating import templates

MAX_FAILED_LOGINS = 5
MAX_THROTTLE_BUCKETS = 512
MAX_THROTTLE_USERNAME_CHARS = 120
LOGIN_WINDOW_SECONDS = 300
_failed_login_attempts: dict[str, list[float]] = {}
_failed_login_lock = RLock()
router = APIRouter()


def login_throttle_key(request: Request, username: str) -> str:
    host = request.client.host if request.client else "unknown"
    normalized_username = username.strip().casefold()[:MAX_THROTTLE_USERNAME_CHARS]
    raw_key = f"{host}\n{normalized_username}".encode()
    return hashlib.sha256(raw_key).hexdigest()


def prune_failed_login_attempts(now: float) -> None:
    cutoff = now - LOGIN_WINDOW_SECONDS
    stale_keys = [
        key
        for key, attempts in _failed_login_attempts.items()
        if not [attempt for attempt in attempts if attempt >= cutoff]
    ]
    for key in stale_keys:
        _failed_login_attempts.pop(key, None)
    if len(_failed_login_attempts) <= MAX_THROTTLE_BUCKETS:
        return
    sorted_keys = sorted(
        _failed_login_attempts,
        key=lambda key: max(_failed_login_attempts[key], default=0),
    )
    for key in sorted_keys[: len(_failed_login_attempts) - MAX_THROTTLE_BUCKETS]:
        _failed_login_attempts.pop(key, None)


def is_login_rate_limited(request: Request, username: str) -> bool:
    key = login_throttle_key(request, username)
    now = time.monotonic()
    cutoff = now - LOGIN_WINDOW_SECONDS
    with _failed_login_lock:
        prune_failed_login_attempts(now)
        attempts = [attempt for attempt in _failed_login_attempts.get(key, []) if attempt >= cutoff]
        _failed_login_attempts[key] = attempts
        return len(attempts) >= MAX_FAILED_LOGINS


def record_failed_login(request: Request, username: str) -> None:
    key = login_throttle_key(request, username)
    now = time.monotonic()
    cutoff = now - LOGIN_WINDOW_SECONDS
    with _failed_login_lock:
        prune_failed_login_attempts(now)
        attempts = [attempt for attempt in _failed_login_attempts.get(key, []) if attempt >= cutoff]
        _failed_login_attempts[key] = [*attempts, now]


def clear_failed_logins(request: Request, username: str) -> None:
    key = login_throttle_key(request, username)
    with _failed_login_lock:
        _failed_login_attempts.pop(key, None)


def prevent_auth_response_cache(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/"):
    next_path = safe_next_path(next)
    if get_authenticated_user(request):
        return prevent_auth_response_cache(RedirectResponse(next_path, status.HTTP_303_SEE_OTHER))
    return prevent_auth_response_cache(
        templates.TemplateResponse(
            request,
            "login.html",
            {"next_path": next_path, "username": "", "error": ""},
        )
    )


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    _: None = Depends(csrf_form),
    username: str = Form(""),
    password: str = Form(""),
    next: str = Form(""),
):
    next_path = safe_next_path(next or request.query_params.get("next"))
    if is_login_rate_limited(request, username):
        return prevent_auth_response_cache(
            templates.TemplateResponse(
                request,
                "login.html",
                {
                    "next_path": next_path,
                    "username": username,
                    "error": "Thử lại sau vài phút",
                },
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        )
    if not verify_login_credentials(username, password):
        record_failed_login(request, username)
        return prevent_auth_response_cache(
            templates.TemplateResponse(
                request,
                "login.html",
                {
                    "next_path": next_path,
                    "username": username,
                    "error": "Sai username hoặc password",
                },
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        )

    clear_failed_logins(request, username)
    response = RedirectResponse(next_path, status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        AUTH_COOKIE_NAME,
        create_auth_token(username),
        httponly=True,
        max_age=get_settings().web_auth_session_max_age_seconds,
        secure=request.url.scheme == "https",
        samesite="lax",
    )
    return prevent_auth_response_cache(response)


@router.post("/logout")
def logout(_: None = Depends(csrf_form)):
    response = RedirectResponse("/login", status.HTTP_303_SEE_OTHER)
    response.delete_cookie(AUTH_COOKIE_NAME, samesite="lax")
    return prevent_auth_response_cache(response)
