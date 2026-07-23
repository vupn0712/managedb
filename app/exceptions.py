from fastapi import Request
from fastapi.responses import JSONResponse
from pymongo.errors import (
    AutoReconnect,
    ConfigurationError,
    DuplicateKeyError,
    ExecutionTimeout,
    OperationFailure,
    ServerSelectionTimeoutError,
)
from starlette import status


class AppError(Exception):
    def __init__(self, code: str, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def success_response(data: object | None = None) -> dict[str, object]:
    return {"success": True, "data": data or {}}


def error_response(code: str, message: str) -> dict[str, object]:
    return {"success": False, "error": {"code": code, "message": message}}


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(error_response(exc.code, exc.message), status_code=exc.status_code)


async def mongo_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, DuplicateKeyError):
        return JSONResponse(error_response("DUPLICATE_KEY", "Document trùng khóa duy nhất"), 409)
    if isinstance(exc, ExecutionTimeout):
        return JSONResponse(error_response("QUERY_TIMEOUT", "Query vượt quá thời gian cho phép"), 408)
    if isinstance(exc, (ServerSelectionTimeoutError, AutoReconnect)):
        return JSONResponse(error_response("MONGODB_CONNECTION_ERROR", "Không kết nối được MongoDB"), 503)
    if isinstance(exc, ConfigurationError):
        return JSONResponse(error_response("MONGODB_CONFIG_ERROR", "MongoDB URI không hợp lệ"), 400)
    if isinstance(exc, OperationFailure):
        return JSONResponse(error_response("MONGODB_OPERATION_ERROR", "MongoDB từ chối thao tác"), 400)
    return JSONResponse(error_response("INTERNAL_ERROR", "Lỗi hệ thống"), 500)
