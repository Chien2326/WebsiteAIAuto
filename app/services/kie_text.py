"""Kie AI GPT chat-completions adapter for website copy."""
import json
import logging

import httpx

from app.core import config
from app.services.ai_errors import AIProviderError


logger = logging.getLogger(__name__)
MODEL_ENDPOINTS = {"gpt-5-2": "gpt-5-2/v1/chat/completions"}
MAX_RESPONSE_BYTES = 128 * 1024
TIMEOUT_SECONDS = 120


async def generate_website_text(
    system_prompt: str,
    user_message: str,
    schema: dict[str, object],
    model: str,
    api_key: str | None = None,
) -> str:
    api_key = api_key or config.KIE_API_KEY
    if not api_key:
        raise AIProviderError(503, "M?y ch? ch?a c?u h?nh KIE_API_KEY.")
    endpoint = MODEL_ENDPOINTS.get(model)
    if endpoint is None:
        raise AIProviderError(422, "Model n?i dung Kie AI kh?ng ???c h? tr?.")
    schema_prompt = (
        f"{system_prompt}\n\nReturn JSON matching this schema exactly: "
        f"{json.dumps(schema, ensure_ascii=False)}"
    )
    timeout = httpx.Timeout(TIMEOUT_SECONDS, connect=15)
    try:
        async with httpx.AsyncClient(
            base_url=config.KIE_API_BASE_URL,
            timeout=timeout,
            follow_redirects=False,
        ) as client:
            async with client.stream(
                "POST",
                f"/{endpoint}",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"messages": [
                    {"role": "system", "content": schema_prompt},
                    {"role": "user", "content": user_message},
                ]},
            ) as response:
                chunks = bytearray()
                async for chunk in response.aiter_bytes():
                    chunks.extend(chunk)
                    if len(chunks) > MAX_RESPONSE_BYTES:
                        raise AIProviderError(502, "Ph?n h?i website t? Kie AI qu? l?n.")
                if response.status_code >= 400:
                    detail = bytes(chunks).decode("utf-8", errors="replace")[:350]
                    raise _provider_error(response.status_code, detail)
    except AIProviderError:
        raise
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "Kie AI ph?n h?i qu? l?u khi t?o n?i dung website.") from error
    except httpx.HTTPError as error:
        logger.warning("Could not reach Kie AI text API: %s", type(error).__name__)
        raise AIProviderError(502, "Kh?ng th? k?t n?i Kie AI ?? t?o n?i dung website.") from error

    try:
        payload = json.loads(chunks)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise AIProviderError(502, "Kie AI tr? v? ph?n h?i website kh?ng h?p l?.") from error
    if not isinstance(payload, dict):
        raise AIProviderError(502, "Kie AI tr? v? ph?n h?i website kh?ng h?p l?.")
    code = payload.get("code")
    if code not in (None, 200, "200"):
        raise _provider_error(int(code) if str(code).isdigit() else 502, str(payload.get("msg") or "Y?u c?u b? t? ch?i."))
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise AIProviderError(502, "Kie AI kh?ng tr? v? n?i dung website.")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise AIProviderError(502, "Kie AI kh?ng tr? v? n?i dung website.")
    return content.strip()


def _provider_error(code: int, detail: str) -> AIProviderError:
    if code == 401:
        message, status_code = "KIE_API_KEY kh?ng h?p l?.", 401
    elif code == 403:
        message, status_code = "Kie AI tu choi key hoac quyen truy cap model.", 403
    elif code == 402:
        message, status_code = "T?i kho?n Kie AI kh?ng ?? credit.", 402
    elif code == 429:
        message, status_code = "Kie AI ?ang gi?i h?n y?u c?u; vui l?ng th? l?i sau.", 503
    elif code in (400, 422):
        message, status_code = "Kie AI kh?ng ch?p nh?n y?u c?u website.", 422
    else:
        message, status_code = f"Kie AI g?p l?i ({code}).", 502
    if detail.strip():
        message += f" Chi ti?t: {detail.strip()[:300]}"
    return AIProviderError(status_code, message)
