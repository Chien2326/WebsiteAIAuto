"""Async HTTP client for the OpenAI (ChatGPT) REST API (chat, images, Sora videos)."""

import asyncio
import base64
import binascii
import json
import time
from urllib.parse import quote

import httpx

from app.services.ai_errors import AIProviderError


BASE_URL = "https://api.openai.com/v1"
MAX_ERROR_BYTES = 64 * 1024
VIDEO_POLL_INTERVAL_SECONDS = 3.0
# Tests replace this with httpx.MockTransport; None uses the real network.
transport: httpx.AsyncBaseTransport | None = None

_IMAGE_SIZES = {
    "1:1": "1024x1024",
    "16:9": "1536x1024",
    "9:16": "1024x1536",
}
_VIDEO_SIZES = {
    "16:9": "1280x720",
    "9:16": "720x1280",
    "1:1": "720x720",
}
_VIDEO_SECONDS = {
    5: "4",
    10: "8",
}

_STATUS_MESSAGES = {
    400: "OpenAI API không chấp nhận yêu cầu {action} này.",
    401: "OpenAI API từ chối API key. Hãy kiểm tra OPENAI_API_KEY.",
    402: "Tài khoản OpenAI không đủ hạn mức thanh toán.",
    403: "OPENAI_API_KEY không có quyền dùng model {action} đã chọn.",
    404: "Không tìm thấy model hoặc tác vụ OpenAI đã chọn.",
    429: "OpenAI API đang giới hạn tần suất hoặc hết quota {action}. Vui lòng thử lại sau.",
}


def _client(timeout_seconds: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=BASE_URL,
        timeout=httpx.Timeout(timeout_seconds, connect=15.0),
        transport=transport,
        follow_redirects=True,
    )


async def _read_limited(response: httpx.Response, max_bytes: int) -> bytes | None:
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
        error_obj = payload.get("error")
        if isinstance(error_obj, dict) and isinstance(error_obj.get("message"), str):
            message = error_obj["message"]
        elif isinstance(payload.get("message"), str):
            message = payload["message"]

    code = response.status_code
    detail = _STATUS_MESSAGES.get(code, "Không thể {action} với OpenAI API lúc này.")
    detail = detail.format(action=action)
    if message and message.strip():
        detail = f"{detail} Chi tiết: {message.strip()[:500]}"
    return AIProviderError(code if code in _STATUS_MESSAGES else 502, detail)


async def _request_json(
    method: str,
    path: str,
    api_key: str,
    *,
    action: str,
    timeout_seconds: float,
    max_bytes: int,
    body: dict[str, object] | None = None,
) -> dict[str, object]:
    try:
        async with _client(timeout_seconds) as client:
            async with client.stream(
                method,
                path,
                json=body,
                headers={"Authorization": f"Bearer {api_key}"},
            ) as response:
                if response.status_code >= 400:
                    raise await _provider_error(response, action)
                content = await _read_limited(response, max_bytes)
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "OpenAI API phản hồi quá lâu. Vui lòng thử lại.") from error
    except httpx.HTTPError as error:
        raise AIProviderError(
            502, "Không thể kết nối OpenAI API. Vui lòng thử lại sau."
        ) from error

    if content is None:
        raise AIProviderError(502, "Phản hồi từ OpenAI API vượt quá giới hạn kích thước.")
    try:
        decoded = json.loads(content)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise AIProviderError(502, "OpenAI API trả về phản hồi không hợp lệ.") from error
    if not isinstance(decoded, dict):
        raise AIProviderError(502, "OpenAI API trả về phản hồi không hợp lệ.")
    return decoded


async def generate_chat_reply(
    system_prompt: str,
    messages: list[dict[str, str]],
    model: str,
    api_key: str,
    *,
    timeout_seconds: float,
    max_bytes: int,
) -> str:
    result = await _request_json(
        "POST",
        "/chat/completions",
        api_key,
        action="trả lời trợ lý C9Studio",
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes,
        body={
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "max_tokens": 700,
            "temperature": 0.6,
        },
    )
    choices = result.get("choices")
    message = choices[0].get("message") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise AIProviderError(502, "Trợ lý AI chưa tạo được câu trả lời.")
    return content.strip()[:6000]


async def _download_bytes(
    path: str,
    api_key: str,
    *,
    action: str,
    timeout_seconds: float,
    max_bytes: int,
) -> bytes:
    try:
        async with _client(timeout_seconds) as client:
            async with client.stream(
                "GET",
                path,
                headers={"Authorization": f"Bearer {api_key}"},
            ) as response:
                if response.status_code >= 400:
                    raise await _provider_error(response, action)
                content = await _read_limited(response, max_bytes)
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "OpenAI API phản hồi quá lâu. Vui lòng thử lại.") from error
    except httpx.HTTPError as error:
        raise AIProviderError(
            502, "Không thể kết nối OpenAI API. Vui lòng thử lại sau."
        ) from error

    if content is None:
        raise AIProviderError(502, "Kết quả OpenAI API trả về vượt quá giới hạn kích thước.")
    if not content:
        raise AIProviderError(502, "OpenAI API trả về kết quả rỗng.")
    return content


def _decode_base64(raw: str, max_bytes: int, action: str) -> bytes:
    try:
        decoded = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as error:
        raise AIProviderError(502, f"OpenAI API trả về dữ liệu {action} không hợp lệ.") from error
    if not decoded:
        raise AIProviderError(502, f"OpenAI API trả về dữ liệu {action} rỗng.")
    if len(decoded) > max_bytes:
        raise AIProviderError(502, "Kết quả OpenAI API trả về vượt quá giới hạn kích thước.")
    return decoded


async def generate_image_media(
    prompt: str,
    aspect_ratio: str,
    model: str,
    api_key: str,
    *,
    timeout_seconds: float,
    max_bytes: int,
) -> tuple[str, bytes]:
    result = await _request_json(
        "POST",
        "/images/generations",
        api_key,
        action="tạo ảnh",
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes * 2,
        body={
            "model": model,
            "prompt": prompt,
            "n": 1,
            "size": _IMAGE_SIZES.get(aspect_ratio, "1024x1024"),
        },
    )
    items = result.get("data")
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        raise AIProviderError(502, "OpenAI API không trả về ảnh hợp lệ.")
    b64 = items[0].get("b64_json")
    if not isinstance(b64, str) or not b64:
        raise AIProviderError(502, "OpenAI API không trả về dữ liệu ảnh hợp lệ.")
    output_format = str(result.get("output_format") or "png").strip().lower()
    mime_by_format = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg", "webp": "image/webp"}
    content_type = mime_by_format.get(output_format, "image/png")
    return content_type, _decode_base64(b64, max_bytes, "tạo ảnh")


async def generate_website_text(
    system_prompt: str,
    user_prompt: str,
    schema: dict[str, object],
    model: str,
    api_key: str,
    *,
    timeout_seconds: float,
    max_bytes: int,
) -> str:
    result = await _request_json(
        "POST",
        "/chat/completions",
        api_key,
        action="tạo nội dung website",
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes,
        body={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "one_page_website",
                    "strict": True,
                    "schema": schema,
                },
            },
            "max_tokens": 2500,
            "temperature": 0.7,
        },
    )
    choices = result.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise AIProviderError(502, "OpenAI API không trả về nội dung website.")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise AIProviderError(502, "OpenAI API không trả về nội dung website.")
    return content


async def generate_video_media(
    prompt: str,
    aspect_ratio: str,
    duration: int,
    model: str,
    api_key: str,
    *,
    timeout_seconds: float,
    max_bytes: int,
) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    job = await _request_json(
        "POST",
        "/videos",
        api_key,
        action="tạo video",
        timeout_seconds=min(60.0, timeout_seconds),
        max_bytes=MAX_ERROR_BYTES,
        body={
            "model": model,
            "prompt": prompt,
            "size": _VIDEO_SIZES.get(aspect_ratio, "1280x720"),
            "seconds": _VIDEO_SECONDS.get(duration, str(duration)),
        },
    )
    video_id = job.get("id")
    if not isinstance(video_id, str) or not video_id:
        raise AIProviderError(502, "OpenAI API không trả về mã tác vụ video.")

    status = str(job.get("status") or "").lower()
    while status not in ("completed", "succeeded"):
        if status in ("failed", "canceled", "cancelled", "error"):
            err = job.get("error")
            detail = err.get("message") if isinstance(err, dict) else None
            msg = "OpenAI API không thể tạo video này."
            if isinstance(detail, str) and detail.strip():
                msg = f"{msg} Chi tiết: {detail.strip()[:300]}"
            raise AIProviderError(502, msg)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AIProviderError(504, "OpenAI API tạo video quá lâu. Vui lòng thử lại.")
        await asyncio.sleep(min(VIDEO_POLL_INTERVAL_SECONDS, remaining))
        job = await _request_json(
            "GET",
            f"/videos/{quote(video_id, safe='')}",
            api_key,
            action="tạo video",
            timeout_seconds=min(30.0, max(1.0, deadline - time.monotonic())),
            max_bytes=MAX_ERROR_BYTES,
        )
        status = str(job.get("status") or "").lower()

    remaining = max(15.0, deadline - time.monotonic())
    return await _download_bytes(
        f"/videos/{quote(video_id, safe='')}/content?variant=video",
        api_key,
        action="tạo video",
        timeout_seconds=remaining,
        max_bytes=max_bytes,
    )
