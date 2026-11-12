"""Async HTTP client for the Pollinations API, shared by image, video and website generation."""

import json
from urllib.parse import quote

import httpx

from app.services.ai_errors import AIProviderError


BASE_URL = "https://gen.pollinations.ai"
MAX_ERROR_BYTES = 64 * 1024
# Tests replace this with httpx.MockTransport; None uses the real network.
transport: httpx.AsyncBaseTransport | None = None

_STATUS_MESSAGES = {
    400: "Pollinations không chấp nhận yêu cầu {action} này.",
    401: "Pollinations từ chối API key. Hãy kiểm tra POLLINATIONS_API_KEY.",
    402: "Tài khoản Pollinations không đủ Pollen hoặc API key đã hết ngân sách.",
    403: "API key Pollinations không có quyền dùng model {action} đã chọn.",
    429: "Pollinations đang giới hạn yêu cầu {action}. Vui lòng thử lại sau.",
}


def _client(timeout_seconds: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=BASE_URL,
        timeout=httpx.Timeout(timeout_seconds, connect=15.0),
        transport=transport,
        follow_redirects=True,
    )


def prompt_path(endpoint: str, prompt: str) -> str:
    return f"/{endpoint}/{quote(prompt, safe='')}"


async def _read_limited(response: httpx.Response, max_bytes: int) -> bytes | None:
    """Read the body, or return None if it exceeds max_bytes."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


async def _provider_error(response: httpx.Response, action: str) -> AIProviderError:
    body = await _read_limited(response, MAX_ERROR_BYTES) or b""
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = None
    message = None
    if isinstance(payload, dict):
        for key in ("detail", "message", "error"):
            if isinstance(payload.get(key), str):
                message = payload[key]
                break

    code = response.status_code
    detail = _STATUS_MESSAGES.get(code, "Không thể {action} với Pollinations lúc này.")
    detail = detail.format(action=action)
    if message and message.strip():
        detail = f"{detail} Chi tiết: {message.strip()[:500]}"
    return AIProviderError(code if code in _STATUS_MESSAGES else 502, detail)


async def fetch_media(
    path: str,
    params: dict[str, object],
    api_key: str,
    *,
    action: str,
    timeout_seconds: float,
    max_bytes: int,
    allowed_types: set[str],
) -> tuple[str, bytes]:
    """GET a generated file. Returns (content type, bytes)."""
    try:
        async with _client(timeout_seconds) as client:
            async with client.stream(
                "GET",
                path,
                params=params,
                headers={"Authorization": f"Bearer {api_key}"},
            ) as response:
                if response.status_code >= 400:
                    raise await _provider_error(response, action)
                content_type = (
                    response.headers.get("content-type", "").split(";")[0].strip().lower()
                )
                if content_type not in allowed_types:
                    raise AIProviderError(
                        502, f"Pollinations không trả về định dạng hợp lệ khi {action}."
                    )
                content = await _read_limited(response, max_bytes)
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "Pollinations phản hồi quá lâu. Vui lòng thử lại.") from error
    except httpx.HTTPError as error:
        raise AIProviderError(
            502, "Không thể kết nối Pollinations. Vui lòng thử lại sau."
        ) from error

    if content is None:
        raise AIProviderError(502, "Kết quả Pollinations trả về vượt quá giới hạn kích thước.")
    if not content:
        raise AIProviderError(502, "Pollinations trả về kết quả rỗng.")
    return content_type, content


async def post_json(
    path: str,
    body: dict[str, object],
    api_key: str,
    *,
    action: str,
    timeout_seconds: float,
    max_bytes: int,
) -> object:
    """POST a JSON request and return the decoded JSON response."""
    try:
        async with _client(timeout_seconds) as client:
            async with client.stream(
                "POST",
                path,
                json=body,
                headers={"Authorization": f"Bearer {api_key}"},
            ) as response:
                if response.status_code >= 400:
                    raise await _provider_error(response, action)
                content = await _read_limited(response, max_bytes)
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "Pollinations phản hồi quá lâu. Vui lòng thử lại.") from error
    except httpx.HTTPError as error:
        raise AIProviderError(
            502, "Không thể kết nối Pollinations. Vui lòng thử lại sau."
        ) from error

    if content is None:
        raise AIProviderError(502, "Phản hồi từ Pollinations vượt quá giới hạn kích thước.")
    try:
        return json.loads(content)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise AIProviderError(502, "Pollinations trả về phản hồi không hợp lệ.") from error
