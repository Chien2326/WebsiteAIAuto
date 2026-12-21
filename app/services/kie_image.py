"""Kie AI Qwen3 text-to-image generation."""
import asyncio
import logging
import time

import httpx

from app.core import config
from app.services.ai_errors import AIProviderError
from app.services.kie_video import KieVideoStrategy


logger = logging.getLogger(__name__)
MODEL = "qwen3/text-to-image"
MAX_IMAGE_BYTES = 20 * 1024 * 1024
ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp"}
ASPECT_RATIOS = {"1:1", "16:9", "9:16", "4:3", "3:4"}


async def generate(prompt: str, aspect_ratio: str, api_key: str | None = None) -> tuple[str, bytes]:
    api_key = api_key or config.KIE_API_KEY
    if not api_key:
        raise AIProviderError(503, "M?y ch? ch?a c?u h?nh KIE_API_KEY.")
    if aspect_ratio not in ASPECT_RATIOS:
        raise AIProviderError(422, "T? l? ?nh n?y ch?a ???c Kie Qwen3 h? tr?.")
    helper = KieVideoStrategy()
    base_url = helper._base_url(config.KIE_API_BASE_URL)
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    timeout = httpx.Timeout(connect=20, read=90, write=30, pool=20)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            created = await helper._request_json(
                client, "POST", f"{base_url}/api/v1/jobs/createTask",
                headers=headers,
                body={"model": MODEL, "input": {
                    "prompt": prompt,
                    "resolution": "1K",
                    "image_size": aspect_ratio,
                    "output_format": "png",
                    "prompt_extend": True,
                    "nsfw_checker": False,
                }},
            )
            data = created.get("data")
            task_id = data.get("taskId") if isinstance(data, dict) else None
            if not isinstance(task_id, str) or not task_id.strip():
                raise AIProviderError(502, "Kie AI kh?ng tr? v? m? t?c v? ?nh h?p l?.")

            deadline = time.monotonic() + 15 * 60
            delay = 3.0
            while time.monotonic() < deadline:
                await asyncio.sleep(delay)
                status = await helper._request_json(
                    client, "GET", f"{base_url}/api/v1/jobs/recordInfo",
                    headers=headers, params={"taskId": task_id},
                )
                task = status.get("data")
                if not isinstance(task, dict):
                    raise AIProviderError(502, "Kie AI tr? v? tr?ng th?i t?c v? ?nh kh?ng h?p l?.")
                state = str(task.get("state", "")).strip().lower()
                if state in {"waiting", "queuing", "generating", "processing", "pending"}:
                    delay = min(delay * 1.5, 15.0)
                    continue
                if state in {"fail", "failed", "error"}:
                    detail = str(task.get("failMsg") or "Kie AI kh?ng th? t?o ?nh.").strip()
                    raise AIProviderError(502, f"Kie AI kh?ng th? t?o ?nh: {detail[:350]}")
                if state not in {"success", "succeeded", "completed"}:
                    raise AIProviderError(502, "Kie AI tr? v? tr?ng th?i ?nh kh?ng ???c h? tr?.")
                urls = helper._result_urls(task.get("resultJson"))
                return await _download_image(client, urls[0])
            raise AIProviderError(504, "Kie AI ch?a ho?n t?t ?nh sau 15 ph?t.")
    except AIProviderError:
        raise
    except httpx.TimeoutException as error:
        raise AIProviderError(504, "K?t n?i Kie AI qu? th?i gian ch?.") from error
    except httpx.HTTPError as error:
        logger.warning("Could not reach Kie AI image API: %s", type(error).__name__)
        raise AIProviderError(502, "Kh?ng th? k?t n?i Kie AI ?? t?o ?nh.") from error


async def _download_image(client: httpx.AsyncClient, url: str) -> tuple[str, bytes]:
    for redirect_count in range(6):
        KieVideoStrategy._validate_download_url(url)
        async with client.stream("GET", url) as response:
            if response.is_redirect:
                location = response.headers.get("location")
                if not location or redirect_count == 5:
                    raise AIProviderError(502, "Kh?ng th? t?i ?nh ?? t?o t? Kie AI.")
                url = str(response.url.join(location))
                continue
            if response.status_code < 200 or response.status_code >= 300:
                raise AIProviderError(502, f"Kh?ng th? t?i ?nh t? Kie AI (HTTP {response.status_code}).")
            content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
            if content_type not in ALLOWED_TYPES:
                raise AIProviderError(502, "Kie AI tr? v? ??nh d?ng ?nh kh?ng h?p l?.")
            content_buffer = bytearray()
            async for chunk in response.aiter_bytes():
                content_buffer.extend(chunk)
                if len(content_buffer) > MAX_IMAGE_BYTES:
                    raise AIProviderError(502, "Ảnh Kie AI vượt quá giới hạn kích thước.")
            content = bytes(content_buffer)
            if _valid_image(content_type, content):
                return content_type, content
            raise AIProviderError(502, "Kie AI kh?ng tr? v? t?p ?nh h?p l?.")
    raise AIProviderError(502, "Kh?ng th? t?i ?nh ?? t?o t? Kie AI.")


def _valid_image(content_type: str, content: bytes) -> bool:
    if content_type == "image/png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/jpeg":
        return content.startswith(b"\xff\xd8\xff")
    if content_type == "image/webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    return False
