"""Async HTTP client for the Google Gemini Developer API (text/JSON, image, video)."""

import base64
import binascii
import json
from urllib.parse import quote

import httpx

from app.services.ai_errors import AIProviderError


BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
MAX_ERROR_BYTES = 64 * 1024
# Tests replace this with httpx.MockTransport; None uses the real network.
transport: httpx.AsyncBaseTransport | None = None

_STATUS_MESSAGES = {
    400: "Gemini API không chấp nhận yêu cầu {action} này.",
    401: "Gemini API từ chối API key. Hãy kiểm tra GEMINI_API_KEY.",
    403: "GEMINI_API_KEY không có quyền thực hiện {action} với model đã chọn.",
    404: "Không tìm thấy model Gemini đã chọn.",
    429: "Gemini API đang giới hạn tần suất {action}. Vui lòng thử lại sau.",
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
    detail = _STATUS_MESSAGES.get(code, "Không thể {action} với Gemini API lúc này.")
    detail = detail.format(action=action)
    if message and message.strip():
        detail = f"{detail} Chi tiết: {message.strip()[:500]}"
    return AIProviderError(code if code in _STATUS_MESSAGES else 502, detail)


async def post_json(
    path: str,
    body: dict[str, object],
    api_key: str,
    *,
    action: str,
    timeout_seconds: float,
    max_bytes: int,
) -> dict[str, object]:
    """POST a JSON payload to Gemini API and return the decoded JSON object."""
    try:
        async with _client(timeout_seconds) as client:
            async with client.stream(
                "POST",
                path,
                json=body,
                headers={"x-goog-api-key": api_key},
            ) as response:
                if response.status_code >= 400:
                    raise await _provider_error(response, action)
                content = await _read_limited(response, max_bytes)
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "Gemini API phản hồi quá lâu. Vui lòng thử lại.") from error
    except httpx.HTTPError as error:
        raise AIProviderError(
            502, "Không thể kết nối Gemini API. Vui lòng thử lại sau."
        ) from error

    if content is None:
        raise AIProviderError(502, "Phản hồi từ Gemini API vượt quá giới hạn kích thước.")
    try:
        decoded = json.loads(content)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise AIProviderError(502, "Gemini API trả về phản hồi không hợp lệ.") from error
    if not isinstance(decoded, dict):
        raise AIProviderError(502, "Gemini API trả về phản hồi không hợp lệ.")
    return decoded


def _model_path(model: str, method: str) -> str:
    return f"/models/{quote(model, safe='')}:{method}"


def _extract_parts(result: dict[str, object]) -> list[dict[str, object]]:
    candidates = result.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        return []
    content = candidates[0].get("content")
    if not isinstance(content, dict):
        return []
    parts = content.get("parts")
    if not isinstance(parts, list):
        return []
    return [part for part in parts if isinstance(part, dict)]


def _decode_base64(raw: str, max_bytes: int, action: str) -> bytes:
    try:
        decoded = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as error:
        raise AIProviderError(502, f"Gemini API trả về dữ liệu {action} không hợp lệ.") from error
    if not decoded:
        raise AIProviderError(502, f"Gemini API trả về dữ liệu {action} rỗng.")
    if len(decoded) > max_bytes:
        raise AIProviderError(502, f"Kết quả Gemini API trả về vượt quá giới hạn kích thước.")
    return decoded


async def generate_image_media(
    prompt: str,
    aspect_ratio: str,
    model: str,
    api_key: str,
    *,
    timeout_seconds: float,
    max_bytes: int,
    allowed_types: set[str],
) -> tuple[str, bytes]:
    result = await post_json(
        _model_path(model, "generateContent"),
        {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "imageConfig": {"aspectRatio": aspect_ratio},
            },
        },
        api_key,
        action="tạo ảnh",
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes * 2,
    )
    for part in _extract_parts(result):
        inline = part.get("inlineData") or part.get("inline_data")
        if not isinstance(inline, dict):
            continue
        mime_type = str(inline.get("mimeType") or inline.get("mime_type") or "").split(";")[0].strip().lower()
        data = inline.get("data")
        if mime_type in allowed_types and isinstance(data, str) and data:
            return mime_type, _decode_base64(data, max_bytes, "tạo ảnh")
    raise AIProviderError(502, "Gemini API không trả về ảnh hợp lệ.")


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
    result = await post_json(
        _model_path(model, "generateContent"),
        {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
                "maxOutputTokens": 2500,
                "temperature": 0.7,
            },
        },
        api_key,
        action="tạo nội dung website",
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes,
    )
    texts = [
        part["text"]
        for part in _extract_parts(result)
        if isinstance(part.get("text"), str) and part["text"].strip()
    ]
    if not texts:
        raise AIProviderError(502, "Gemini API không trả về nội dung website.")
    return "\n".join(texts)


async def generate_chat_reply(
    system_prompt: str,
    messages: list[dict[str, str]],
    model: str,
    api_key: str,
    *,
    timeout_seconds: float,
    max_bytes: int,
) -> str:
    result = await post_json(
        _model_path(model, "generateContent"),
        {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {"role": item["role"], "parts": [{"text": item["content"]}]}
                for item in messages
            ],
            "generationConfig": {"maxOutputTokens": 700, "temperature": 0.6},
        },
        api_key,
        action="trả lời trợ lý C9Studio",
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes,
    )
    texts = [
        part["text"] for part in _extract_parts(result)
        if isinstance(part.get("text"), str) and part["text"].strip()
    ]
    if not texts:
        raise AIProviderError(502, "Trợ lý AI chưa tạo được câu trả lời.")
    return "\n".join(texts)[:6000]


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
    result = await post_json(
        "/interactions",
        {
            "model": model,
            "input": prompt,
            "response_format": {
                "type": "video",
                "duration": f"{duration}s",
                "resolution": "720p",
                "aspect_ratio": aspect_ratio,
            },
        },
        api_key,
        action="tạo video",
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes * 2,
    )
    output_video = result.get("output_video")
    if isinstance(output_video, dict) and isinstance(output_video.get("data"), str):
        return _decode_base64(output_video["data"], max_bytes, "tạo video")

    outputs = result.get("outputs")
    if isinstance(outputs, list):
        for item in outputs:
            if not isinstance(item, dict):
                continue
            data = item.get("data")
            mime = str(item.get("mime_type") or item.get("mimeType") or "").lower()
            item_type = str(item.get("type") or "").lower()
            if isinstance(data, str) and data and (item_type == "video" or mime.startswith("video/")):
                return _decode_base64(data, max_bytes, "tạo video")

    raise AIProviderError(502, "Gemini API không trả về dữ liệu video hợp lệ.")
