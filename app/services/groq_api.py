"""Groq chat-completions adapter for structured website copy."""
import json
import logging

import httpx

from app.core import config
from app.services.ai_errors import AIProviderError


logger = logging.getLogger(__name__)
MAX_RESPONSE_BYTES = 128 * 1024
TIMEOUT_SECONDS = 120


async def generate_website_text(
    system_prompt: str,
    user_message: str,
    schema: dict[str, object],
    model: str,
    api_key: str,
) -> str:
    timeout = httpx.Timeout(TIMEOUT_SECONDS, connect=15)
    try:
        async with httpx.AsyncClient(
            base_url=config.GROQ_API_BASE_URL,
            timeout=timeout,
            follow_redirects=False,
        ) as client:
            async with client.stream(
                "POST",
                "/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "one_page_website",
                            "strict": True,
                            "schema": schema,
                        },
                    },
                },
            ) as response:
                chunks = bytearray()
                async for chunk in response.aiter_bytes():
                    chunks.extend(chunk)
                    if len(chunks) > MAX_RESPONSE_BYTES:
                        raise AIProviderError(502, "Groq website response is too large.")
                if response.status_code >= 400:
                    raise _provider_error(response.status_code, bytes(chunks))
    except AIProviderError:
        raise
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "Groq timed out while generating website copy.") from error
    except httpx.HTTPError as error:
        logger.warning("Could not reach Groq API: %s", type(error).__name__)
        raise AIProviderError(502, "Could not connect to Groq for website generation.") from error

    try:
        payload = json.loads(chunks)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise AIProviderError(502, "Groq returned an invalid website response.") from error
    if not isinstance(payload, dict):
        raise AIProviderError(502, "Groq returned an invalid website response.")
    if isinstance(payload.get("error"), dict):
        error = payload["error"]
        code = error.get("code") or error.get("type")
        message = error.get("message")
        raise _provider_error(_status_from_error(code), str(message or "Request was rejected.").encode())

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise AIProviderError(502, "Groq returned no website copy.")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise AIProviderError(502, "Groq returned no website copy.")
    return content.strip()


def _status_from_error(value: object) -> int:
    text = str(value).lower()
    if "rate" in text or "limit" in text:
        return 429
    if "auth" in text or "key" in text:
        return 401
    return 400


def _provider_error(status_code: int, body: bytes) -> AIProviderError:
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = None
    detail = ""
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            detail = str(error.get("message") or "")
        elif isinstance(error, str):
            detail = error
    if not detail:
        detail = body.decode("utf-8", errors="replace")[:350]

    if status_code == 401:
        message, app_status = "GROQ_API_KEY is invalid.", 401
    elif status_code == 402:
        message, app_status = "The Groq account has insufficient quota.", 402
    elif status_code == 429:
        message, app_status = "Groq rate limit reached; try again later.", 503
    elif status_code in (400, 422):
        message, app_status = "Groq rejected the website request.", 422
    else:
        message, app_status = f"Groq returned an error ({status_code}).", 502
    if detail.strip():
        message += f" Details: {detail.strip()[:300]}"
    return AIProviderError(app_status, message)
