import json
import logging
import re
from enum import Enum
from typing import Any

from psycopg import Error as PsycopgError
from psycopg_pool import ConnectionPool, PoolTimeout


logger = logging.getLogger(__name__)


class ErrorCode(str, Enum):
    INSUFFICIENT_CREDITS = "INSUFFICIENT_CREDITS"
    RATE_LIMITED = "RATE_LIMITED"
    INVALID_INPUT = "INVALID_INPUT"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"
    GENERATION_INTERRUPTED = "GENERATION_INTERRUPTED"
    SYSTEM_ERROR = "SYSTEM_ERROR"


ERROR_MESSAGES = {
    ErrorCode.INSUFFICIENT_CREDITS: "Bạn đã hết credit, vui lòng nạp thêm.",
    ErrorCode.RATE_LIMITED: "Bạn thao tác quá nhanh, vui lòng thử lại sau ít phút.",
    ErrorCode.INVALID_INPUT: "Nội dung yêu cầu không hợp lệ.",
    ErrorCode.UNAUTHORIZED: "Vui lòng đăng nhập để tiếp tục.",
    ErrorCode.FORBIDDEN: "Bạn không có quyền thực hiện thao tác này.",
    ErrorCode.NOT_FOUND: "Không tìm thấy nội dung yêu cầu.",
    ErrorCode.PROVIDER_ERROR: "Dịch vụ AI đang gặp sự cố, vui lòng thử lại sau.",
    ErrorCode.PROVIDER_UNAVAILABLE: "Dịch vụ AI tạm thời không khả dụng, vui lòng thử lại sau.",
    ErrorCode.DATABASE_UNAVAILABLE: "Hệ thống đang bận, vui lòng thử lại sau.",
    ErrorCode.GENERATION_INTERRUPTED: "Yêu cầu bị gián đoạn. Credit đã được hoàn lại.",
    ErrorCode.SYSTEM_ERROR: "Hệ thống đang gặp sự cố, vui lòng thử lại sau.",
}

SENSITIVE_KEY = re.compile(
    r"(password|passwd|token|api[_-]?key|authorization|secret|cookie|session|"
    r"credit[_-]?card|cvv|pin)",
    re.IGNORECASE,
)
SENSITIVE_TEXT = (
    (re.compile(r"(?i)(bearer\s+)[a-z0-9._~+/=-]+"), r"\1[REDACTED]"),
    (
        re.compile(
            r"(?i)((?:api[_-]?key|password|passwd|token|secret|authorization)"
            r"\s*[=:]\s*)[^\s,&;]+"
        ),
        r"\1[REDACTED]",
    ),
    (re.compile(r"(?i)\b(?:sk-[a-z0-9_-]{8,})\b"), "[REDACTED]"),
)


def sanitize_text(value: object) -> str:
    text = str(value)
    for pattern, replacement in SENSITIVE_TEXT:
        text = pattern.sub(replacement, text)
    return text


def sanitize_input(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if SENSITIVE_KEY.search(str(key)) else sanitize_input(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize_input(item) for item in value]
    if isinstance(value, str):
        return sanitize_text(value)
    return value


def error_code_for_status(status_code: int) -> ErrorCode:
    if status_code == 402:
        return ErrorCode.INSUFFICIENT_CREDITS
    if status_code == 429:
        return ErrorCode.RATE_LIMITED
    if status_code in {400, 422, 415}:
        return ErrorCode.INVALID_INPUT
    if status_code == 401:
        return ErrorCode.UNAUTHORIZED
    if status_code == 403:
        return ErrorCode.FORBIDDEN
    if status_code == 404:
        return ErrorCode.NOT_FOUND
    if status_code == 503:
        return ErrorCode.SYSTEM_ERROR
    return ErrorCode.SYSTEM_ERROR


def public_error(code: ErrorCode | str) -> str:
    try:
        normalized = ErrorCode(code)
    except ValueError:
        normalized = ErrorCode.SYSTEM_ERROR
    return ERROR_MESSAGES[normalized]


def error_payload(code: ErrorCode | str) -> dict[str, dict[str, str]]:
    try:
        normalized = ErrorCode(code)
    except ValueError:
        normalized = ErrorCode.SYSTEM_ERROR
    return {"error": {"code": normalized.value, "message": ERROR_MESSAGES[normalized]}}


def record_error_log(
    pool: ConnectionPool,
    *,
    request_id: str,
    error_code: ErrorCode | str,
    real_message: object,
    stack_trace: object,
    user_id: str | None = None,
    generation_type: str | None = None,
    generation_id: str | None = None,
    input_data: Any = None,
    status_code: int | None = None,
) -> None:
    try:
        normalized = ErrorCode(error_code)
    except ValueError:
        normalized = ErrorCode.SYSTEM_ERROR
    safe_message = sanitize_text(real_message)
    safe_trace = sanitize_text(stack_trace)
    safe_input = sanitize_input(input_data)
    try:
        with pool.connection() as connection:
            connection.execute(
                """
                INSERT INTO error_logs (
                    request_id, user_id, generation_type, generation_id, error_code,
                    status_code, real_message, stack_trace, input_data
                )
                VALUES (
                    %s, %s::uuid, %s, %s::uuid, %s, %s, %s, %s, %s::jsonb
                )
                """,
                (
                    request_id,
                    user_id,
                    generation_type,
                    generation_id,
                    normalized.value,
                    status_code,
                    safe_message,
                    safe_trace,
                    json.dumps(safe_input or {}, ensure_ascii=False),
                ),
            )
    except (PsycopgError, PoolTimeout):
        logger.exception("Could not persist error log for request %s", request_id)
