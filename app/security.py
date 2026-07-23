import hashlib
import hmac
import secrets
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Form, Header, HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import get_settings

CSRF_SALT = "mongodb-local-admin-csrf"
AUTH_SALT = "mongodb-local-admin-auth"
AUTH_COOKIE_NAME = "managedb_auth"
CSRF_MAX_AGE_SECONDS = 3600
DEFAULT_SECRET = "change-this-secret"
_RUNTIME_SECRET = secrets.token_urlsafe(32)
LOCAL_HOSTS = {"127.0.0.1", "127.0.1.1", "localhost", "quanlidb", "::1"}
ALLOWED_HOST_HEADERS = {
    "127.0.0.1",
    "127.0.0.1:8000",
    "127.0.1.1",
    "127.0.1.1:8000",
    "localhost",
    "localhost:8000",
    "quanlidb",
    "quanlidb:8000",
    "[::1]",
    "[::1]:8000",
}
SENSITIVE_QUERY_KEYS = {"password", "pass", "token", "secret", "key", "authmechanismproperties"}


def require_local_host(host: str) -> None:
    if host not in LOCAL_HOSTS:
        raise ValueError("App mặc định chỉ được bind local. Đặt APP_HOST=127.0.0.1.")


def is_allowed_host_header(host: str | None) -> bool:
    if not host:
        return False
    host_without_port = host.rsplit(":", 1)[0] if not host.startswith("[") else host
    return host in ALLOWED_HOST_HEADERS or host_without_port in LOCAL_HOSTS


def sanitize_mongodb_uri(uri: str) -> str:
    if not uri:
        return ""
    parts = urlsplit(uri)
    netloc = parts.netloc
    safe_netloc = f"***@{netloc.rsplit('@', 1)[1]}" if "@" in netloc else netloc
    safe_query = urlencode(
        [
            (key, "***" if _is_sensitive_query_key(key) else value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
        ]
    )
    return urlunsplit((parts.scheme, safe_netloc, parts.path, safe_query, ""))


def csrf_secret() -> str:
    settings_secret = get_settings().session_secret
    return _RUNTIME_SECRET if settings_secret == DEFAULT_SECRET else settings_secret


def create_csrf_token() -> str:
    return _serializer().dumps({"scope": "form", "nonce": secrets.token_urlsafe(16)})


def verify_csrf_token(token: str) -> None:
    try:
        data = _serializer().loads(token, max_age=CSRF_MAX_AGE_SECONDS)
    except SignatureExpired as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token hết hạn") from exc
    except BadSignature as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token không hợp lệ") from exc
    if data.get("scope") != "form":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token không hợp lệ")


async def csrf_form(csrf_token: str = Form(...)) -> None:
    verify_csrf_token(csrf_token)


async def csrf_header(x_csrf_token: str = Header(..., alias="X-CSRF-Token")) -> None:
    verify_csrf_token(x_csrf_token)


def csrf_context(_: Request) -> dict[str, str]:
    return {"csrf_token": create_csrf_token()}


def verify_login_credentials(username: str, password: str) -> bool:
    settings = get_settings()
    expected_password = settings.web_auth_password
    if not expected_password:
        return False
    return secrets.compare_digest(
        username.encode("utf-8"), settings.web_auth_username.encode("utf-8")
    ) and secrets.compare_digest(password.encode("utf-8"), expected_password.encode("utf-8"))


def create_auth_token(username: str) -> str:
    return _auth_serializer().dumps(
        {"scope": "auth", "username": username, "credential_version": auth_credential_version()}
    )


def verify_auth_token(token: str) -> str | None:
    if not token:
        return None
    try:
        data = _auth_serializer().loads(
            token, max_age=get_settings().web_auth_session_max_age_seconds
        )
    except (SignatureExpired, BadSignature):
        return None
    if data.get("scope") != "auth" or data.get("credential_version") != auth_credential_version():
        return None
    username = data.get("username")
    return username if isinstance(username, str) else None


def get_authenticated_user(request: Request) -> str | None:
    return verify_auth_token(request.cookies.get(AUTH_COOKIE_NAME, ""))


def auth_credential_version() -> str:
    settings = get_settings()
    credential_material = "\n".join([settings.web_auth_username, settings.web_auth_password])
    digest = hmac.new(
        csrf_secret().encode("utf-8"),
        credential_material.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return digest


def safe_next_path(next_url: str | None) -> str:
    if not next_url:
        return "/"
    parts = urlsplit(next_url)
    has_unsafe_target = (
        parts.scheme
        or parts.netloc
        or not parts.path.startswith("/")
        or parts.path.startswith("//")
    )
    if has_unsafe_target:
        return "/"
    return urlunsplit(("", "", parts.path, parts.query, ""))


def verify_origin(request: Request) -> None:
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return
    try:
        host = urlsplit(origin).netloc
    except ValueError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Origin không được phép") from exc
    if not is_allowed_host_header(host):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Origin không được phép")


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(csrf_secret(), salt=CSRF_SALT)


def _auth_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(csrf_secret(), salt=AUTH_SALT)


def _is_sensitive_query_key(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in SENSITIVE_QUERY_KEYS)
