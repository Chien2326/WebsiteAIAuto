"""Cloudflare Workers AI REST API adapters for text and image generation."""

import base64
import binascii
import json
import re

import httpx

from app.core import config
from app.services.ai_errors import AIProviderError

API_BASE = "https://api.cloudflare.com/client/v4/accounts"
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_TEXT_BYTES = 128 * 1024


def _endpoint(model: str) -> str:
    account_id = config.CLOUDFLARE_ACCOUNT_ID
    if not account_id or not re.fullmatch(r"[a-fA-F0-9]{32}", account_id):
        raise AIProviderError(503, "CLOUDFLARE_ACCOUNT_ID chưa được cấu hình hợp lệ.")
    if not re.fullmatch(r"@cf/[a-zA-Z0-9._/-]+", model):
        raise AIProviderError(400, "Cloudflare Workers AI model không hợp lệ.")
    return f"{API_BASE}/{account_id}/ai/run/{model}"


def _error(response: httpx.Response) -> AIProviderError:
    try:
        data = response.json()
        errors = data.get("errors", []) if isinstance(data, dict) else []
        detail = errors[0].get("message", "") if errors and isinstance(errors[0], dict) else ""
    except (ValueError, TypeError):
        detail = ""
    if response.status_code in {401, 403}:
        return AIProviderError(response.status_code, "Cloudflare API token không hợp lệ hoặc thiếu quyền Workers AI.")
    if response.status_code == 429:
        return AIProviderError(429, "Cloudflare Workers AI đang giới hạn yêu cầu. Vui lòng thử lại sau.")
    if response.status_code >= 500:
        return AIProviderError(502, "Cloudflare Workers AI đang gặp sự cố. Vui lòng thử lại sau.")
    # Keep provider detail useful while avoiding response headers/secrets.
    return AIProviderError(502, f"Cloudflare Workers AI từ chối yêu cầu: {detail[:300]}" if detail else "Cloudflare Workers AI từ chối yêu cầu.")


async def _run(model: str, payload: dict[str, object], api_key: str, timeout_seconds: int) -> httpx.Response:
    if not api_key:
        raise AIProviderError(503, "Chưa cấu hình Cloudflare Workers AI API token.")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds, connect=10)) as client:
            response = await client.post(
                _endpoint(model),
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
            )
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "Cloudflare Workers AI phản hồi quá lâu. Vui lòng thử lại.") from error
    except httpx.HTTPError as error:
        raise AIProviderError(502, "Không thể kết nối Cloudflare Workers AI.") from error
    if response.status_code >= 400:
        raise _error(response)
    return response


async def generate_image(prompt: str, aspect_ratio: str, model: str, api_key: str) -> tuple[str, bytes]:
    # FLUX.1 Schnell currently accepts a prompt and diffusion steps, but not an
    # aspect-ratio parameter. Include the requested framing in the prompt.
    framing = {"1:1": "square 1:1 composition", "16:9": "wide landscape 16:9 composition", "9:16": "vertical portrait 9:16 composition"}.get(aspect_ratio, "square composition")
    response = await _run(model, {"prompt": f"{prompt}. Composition: {framing}.", "steps": 4}, api_key, 120)
    if len(response.content) > MAX_IMAGE_BYTES:
        raise AIProviderError(502, "Ảnh từ Cloudflare Workers AI vượt quá giới hạn kích thước.")
    content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
    content = response.content
    if "json" in content_type:
        try:
            body = response.json()
            result = body.get("result", body) if isinstance(body, dict) else {}
            encoded = result.get("image") if isinstance(result, dict) else None
            if not isinstance(encoded, str):
                raise ValueError("missing image")
            content = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError, binascii.Error) as error:
            raise AIProviderError(502, "Cloudflare Workers AI trả về ảnh không hợp lệ.") from error
        content_type = "image/jpeg"
    if content_type not in {"image/png", "image/jpeg", "image/webp"} or not content:
        raise AIProviderError(502, "Cloudflare Workers AI không trả về tệp ảnh hợp lệ.")
    if len(content) > MAX_IMAGE_BYTES:
        raise AIProviderError(502, "Ảnh từ Cloudflare Workers AI vượt quá giới hạn kích thước.")
    return content_type, content


async def generate_website_text(
    system_prompt: str,
    user_message: str,
    schema: dict[str, object],
    model: str,
    api_key: str,
) -> str:
    prompt = (
        f"{system_prompt}\n\nReturn a single JSON object matching this JSON Schema exactly. "
        f"Do not use markdown fences.\nJSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"
        f"\n\nUser request:\n{user_message}"
    )
    response = await _run(model, {"prompt": prompt, "max_tokens": 2500, "temperature": 0.5}, api_key, 120)
    if len(response.content) > MAX_TEXT_BYTES:
        raise AIProviderError(502, "Phản hồi website từ Cloudflare Workers AI quá lớn.")
    try:
        body = response.json()
        result = body.get("result", {}) if isinstance(body, dict) else {}
        content = result.get("response") if isinstance(result, dict) else None
    except (ValueError, TypeError) as error:
        raise AIProviderError(502, "Cloudflare Workers AI trả về phản hồi không hợp lệ.") from error
    if not isinstance(content, str) or not content.strip():
        raise AIProviderError(502, "Cloudflare Workers AI không trả về nội dung website.")
    return content.strip()
