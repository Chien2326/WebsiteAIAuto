"""Kie AI asynchronous video tasks and secure result downloads."""

import asyncio
import ipaddress
import json
import logging
import time
from urllib.parse import urlsplit

import httpx

from app.core import config
from app.services.ai_errors import AIProviderError


logger = logging.getLogger(__name__)
MODEL = "pixverse-v7/text-to-video"
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_VIDEO_BYTES = 100 * 1024 * 1024
TASK_TIMEOUT_SECONDS = 30 * 60


class KieVideoStrategy:
    async def generate(
        self,
        prompt: str,
        aspect_ratio: str,
        duration: int,
        *,
        audio_enabled: bool = True,
        audio_style: str = "auto",
        voice_language: str = "vi",
        voice_style: str = "female_warm",
        narration: str = "",
        api_key: str | None = None,
    ) -> bytes:
        api_key = api_key or config.KIE_API_KEY
        if not api_key:
            raise AIProviderError(503, "Máy chủ chưa cấu hình KIE_API_KEY.")
        base_url = self._base_url(config.KIE_API_BASE_URL)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        audio_direction = self._audio_prompt(audio_style, voice_language, voice_style, narration) if audio_enabled else ""
        full_prompt = f"{prompt.strip()}\n\n{audio_direction}" if audio_direction else prompt.strip()
        timeout = httpx.Timeout(connect=20, read=90, write=30, pool=20)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                created = await self._request_json(
                    client,
                    "POST",
                    f"{base_url}/api/v1/jobs/createTask",
                    headers=headers,
                    body={
                        "model": MODEL,
                        "input": {
                            "prompt": full_prompt,
                            "duration": duration,
                            "quality": "720p",
                            "aspect_ratio": aspect_ratio,
                            "generate_audio_switch": audio_enabled,
                        },
                    },
                )
                data = created.get("data")
                task_id = data.get("taskId") if isinstance(data, dict) else None
                if not isinstance(task_id, str) or not task_id.strip():
                    raise AIProviderError(502, "Kie AI không trả về mã tác vụ video hợp lệ.")

                deadline = time.monotonic() + TASK_TIMEOUT_SECONDS
                delay = 3.0
                while time.monotonic() < deadline:
                    await asyncio.sleep(delay)
                    status_data = await self._request_json(
                        client,
                        "GET",
                        f"{base_url}/api/v1/jobs/recordInfo",
                        headers=headers,
                        params={"taskId": task_id},
                    )
                    task = status_data.get("data")
                    if not isinstance(task, dict):
                        raise AIProviderError(502, "Kie AI trả về trạng thái tác vụ không hợp lệ.")
                    state = str(task.get("state", "")).strip().lower()
                    if state in {"waiting", "queuing", "generating", "processing", "pending"}:
                        delay = min(delay * 1.5, 15.0)
                        continue
                    if state in {"fail", "failed", "error"}:
                        detail = str(task.get("failMsg") or "Kie AI không thể tạo video.").strip()
                        raise AIProviderError(502, f"Kie AI không thể tạo video: {detail[:400]}")
                    if state not in {"success", "succeeded", "completed"}:
                        raise AIProviderError(502, "Kie AI trả về trạng thái video không được hỗ trợ.")
                    result_urls = self._result_urls(task.get("resultJson"))
                    return await self._download_video(client, result_urls[0])

                raise AIProviderError(504, "Kie AI chưa hoàn tất video sau 30 phút. Vui lòng thử lại.")
        except AIProviderError:
            raise
        except httpx.TimeoutException as error:
            raise AIProviderError(504, "Kết nối Kie AI quá thời gian chờ.") from error
        except httpx.HTTPError as error:
            logger.warning("Could not reach Kie AI video API: %s", type(error).__name__)
            raise AIProviderError(502, "Không thể kết nối Kie AI. Vui lòng thử lại sau.") from error

    @staticmethod
    def _audio_prompt(style: str, language: str, voice: str, narration: str) -> str:
        sound_directions = {
            "auto": "Create natural synchronized audio that fits the scene, with suitable ambience, sound effects and music where appropriate.",
            "music": "Create suitable background music synchronized to the scene; do not include spoken dialogue.",
            "ambient": "Create realistic environmental ambience and synchronized sound effects; do not include music or spoken dialogue.",
            "voiceover": "Include a clear spoken voiceover with subtle scene ambience; do not add background music.",
            "music_voiceover": "Include suitable background music and a clear spoken voiceover, mixed so the narration is easy to hear.",
        }
        language_names = {"vi": "Vietnamese", "en": "English", "ja": "Japanese", "ko": "Korean"}
        voice_names = {
            "female_warm": "a warm, calm female voice",
            "female_bright": "a bright, friendly female voice",
            "male_deep": "a deep, calm male voice",
            "male_natural": "a natural, conversational male voice",
            "neutral": "a clear, neutral voice",
        }
        direction = sound_directions.get(style, sound_directions["auto"])
        if style in {"voiceover", "music_voiceover"}:
            direction += f" Speak in {language_names.get(language, 'Vietnamese')} using {voice_names.get(voice, voice_names['female_warm'])}."
            if narration.strip():
                direction += f' Say this exact narration: "{narration.strip()}"'
        return f"Audio direction: {direction}"

    @staticmethod
    def _base_url(value: str) -> str:
        try:
            parsed = urlsplit(value)
        except ValueError as error:
            raise AIProviderError(503, "KIE_API_BASE_URL không hợp lệ.") from error
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise AIProviderError(503, "KIE_API_BASE_URL phải là một URL HTTPS hợp lệ.")
        return value.rstrip("/")

    @staticmethod
    async def _request_json(
        client: httpx.AsyncClient,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        body: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
    ) -> dict[str, object]:
        request_options = {"headers": headers, "params": params}
        if body is not None:
            request_options["json"] = body
        async with client.stream(method, url, **request_options) as response:
            content = await KieVideoStrategy._read_limited(response, MAX_RESPONSE_BYTES)
            if response.status_code >= 400:
                raise KieVideoStrategy._provider_error(response.status_code, content.decode("utf-8", errors="replace"))
        try:
            payload = json.loads(content)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise AIProviderError(502, "Kie AI trả về dữ liệu JSON không hợp lệ.") from error
        if not isinstance(payload, dict):
            raise AIProviderError(502, "Kie AI trả về dữ liệu tác vụ không hợp lệ.")
        code = payload.get("code")
        if code not in (200, "200", None):
            message = str(payload.get("msg") or "Yêu cầu bị từ chối.").strip()
            raise KieVideoStrategy._provider_error(int(code) if str(code).isdigit() else 502, message)
        return payload

    @staticmethod
    def _provider_error(code: int, detail: str) -> AIProviderError:
        if code == 401:
            message = "KIE_API_KEY không hợp lệ. Hãy kiểm tra khóa API Kie AI."
            status_code = 401
        elif code == 403:
            message = "Kie AI từ chối key hoặc quyền truy cập model."
            status_code = 403
        elif code == 402:
            message = "Tài khoản Kie AI không đủ credit để tạo video."
            status_code = 402
        elif code == 429:
            message = "Kie AI đang giới hạn yêu cầu. Vui lòng chờ rồi thử lại."
            status_code = 503
        elif code in (400, 422):
            message = f"Kie AI không chấp nhận thông số video: {detail[:350]}"
            status_code = 422
        else:
            message = f"Kie AI gặp lỗi ({code}): {detail[:350]}"
            status_code = 502
        return AIProviderError(status_code, message)

    @staticmethod
    def _result_urls(value: object) -> list[str]:
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError as error:
                raise AIProviderError(502, "Kie AI trả về kết quả video không hợp lệ.") from error
        if isinstance(value, dict):
            urls = value.get("resultUrls")
            if isinstance(urls, list):
                safe_urls = [url for url in urls if isinstance(url, str) and url.startswith("https://")]
                if safe_urls:
                    return safe_urls
        raise AIProviderError(502, "Kie AI hoàn tất video nhưng không trả về đường dẫn MP4.")

    @staticmethod
    async def _download_video(client: httpx.AsyncClient, url: str) -> bytes:
        for redirect_count in range(6):
            KieVideoStrategy._validate_download_url(url)
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location or redirect_count == 5:
                        raise AIProviderError(502, "Không thể tải video đã tạo từ Kie AI.")
                    url = str(response.url.join(location))
                    continue
                if response.status_code < 200 or response.status_code >= 300:
                    raise AIProviderError(502, f"Không thể tải video từ Kie AI (HTTP {response.status_code}).")
                content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
                if content_type not in {"video/mp4", "application/octet-stream"}:
                    raise AIProviderError(502, "Kie AI trả về định dạng video không hợp lệ.")
                video = await KieVideoStrategy._read_limited(response, MAX_VIDEO_BYTES)
                if len(video) < 12 or video[4:8] != b"ftyp":
                    raise AIProviderError(502, "Kie AI không trả về tệp MP4 hợp lệ.")
                return video
        raise AIProviderError(502, "Không thể tải video đã tạo từ Kie AI.")

    @staticmethod
    def _validate_download_url(url: str) -> None:
        try:
            parsed = urlsplit(url)
        except ValueError as error:
            raise AIProviderError(502, "Kie AI trả về URL video không an toàn.") from error
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise AIProviderError(502, "Kie AI trả về URL video không an toàn.")
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError:
            return
        if not address.is_global:
            raise AIProviderError(502, "Kie AI trả về URL video không an toàn.")

    @staticmethod
    async def _read_limited(response: httpx.Response, max_bytes: int) -> bytes:
        content = bytearray()
        async for chunk in response.aiter_bytes():
            content.extend(chunk)
            if len(content) > max_bytes:
                raise AIProviderError(502, "Dữ liệu video từ Kie AI vượt quá giới hạn lưu trữ.")
        return bytes(content)
