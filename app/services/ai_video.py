import asyncio
import ipaddress
import json
import logging
import time
from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx

from app.core import config
from app.services.ai_errors import AIProviderError
from app.services.kie_video import KieVideoStrategy, MODEL as KIE_MODEL


logger = logging.getLogger(__name__)
MODEL = "agnes-video-2.5-flash"
MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024
VIDEO_TIMEOUT_SECONDS = 3600
VIDEO_POLL_INTERVAL_SECONDS = 10
MAX_QUEUE_FULL_RETRIES = 15
MAX_DOWNLOAD_REDIRECTS = 5
PENDING_TASK_STATUSES = {
    "accepted",
    "created",
    "generating",
    "initializing",
    "in_progress",
    "in_queue",
    "not_started",
    "pending",
    "processing",
    "queued",
    "running",
    "started",
    "submitted",
    "waiting",
}
COMPLETED_TASK_STATUSES = {"complete", "completed", "done", "finished", "success", "succeeded"}
FAILED_TASK_STATUSES = {"canceled", "cancelled", "error", "failed"}


class AgnesVideoStrategy:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def generate(
        self,
        prompt: str,
        aspect_ratio: str,
        duration: int,
        model: str,
        api_key: str | None = None,
    ) -> bytes:
        api_key = api_key or config.AGNES_API_KEY
        base_url = config.AGNES_API_BASE_URL.rstrip("/")
        if not api_key:
            raise AIProviderError(503, "Máy chủ chưa cấu hình AGNES_API_KEY.")

        try:
            base = urlsplit(base_url)
        except ValueError as error:
            raise AIProviderError(
                503,
                "AGNES_API_BASE_URL phải là một URL HTTPS hợp lệ.",
            ) from error
        if (
            base.scheme != "https"
            or not base.hostname
            or base.username is not None
            or base.password is not None
            or base.query
            or base.fragment
        ):
            raise AIProviderError(503, "AGNES_API_BASE_URL phải là một URL HTTPS hợp lệ.")

        api_root = urlunsplit((base.scheme, base.netloc, "", "", ""))
        timeout = httpx.Timeout(connect=20, read=180, write=30, pool=20)
        headers = {"Authorization": f"Bearer {api_key}"}
        deadline = time.monotonic() + VIDEO_TIMEOUT_SECONDS

        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                create_body = {
                    "model": model,
                    "prompt": prompt,
                    "seconds": str(duration),
                    "mode": "text",
                    "size": "720P",
                    "aspect_ratio": aspect_ratio,
                    "n": 1,
                }
                for attempt in range(MAX_QUEUE_FULL_RETRIES + 1):
                    try:
                        task = await self._request_json(
                            client,
                            "POST",
                            f"{base_url}/videos",
                            headers=headers,
                            json_body=create_body,
                        )
                        break
                    except _TransientAgnesError as error:
                        if error.status_code != 503 or not self._is_queue_full(error.detail):
                            raise self._transient_error(error) from error
                        if attempt == MAX_QUEUE_FULL_RETRIES:
                            raise AIProviderError(
                                503,
                                "Hàng đợi tạo video của Agnes vẫn đầy sau khoảng 15 phút tự thử lại. "
                                "Vui lòng đợi hàng đợi thông thoáng rồi thử lại.",
                            ) from error
                        delay = min(30 * (2**attempt), 60)
                        logger.warning(
                            "Agnes video queue is full; retrying task creation in %s seconds "
                            "(attempt %s/%s)",
                            delay,
                            attempt + 1,
                            MAX_QUEUE_FULL_RETRIES,
                        )
                        await asyncio.sleep(delay)
                video_id = task.get("video_id")
                if not isinstance(video_id, str) or not video_id.strip():
                    raise AIProviderError(502, "Agnes API không trả về mã video hợp lệ.")

                status_url = f"{api_root}/agnesapi?{urlencode({'video_id': video_id, 'model_name': model})}"
                poll_delay = VIDEO_POLL_INTERVAL_SECONDS
                while True:
                    task_status = self._normalize_task_status(task)
                    if task_status in COMPLETED_TASK_STATUSES:
                        video_url = task.get("url") or task.get("video_url")
                        if not isinstance(video_url, str) or not video_url:
                            raise AIProviderError(
                                502,
                                "Agnes API báo video hoàn tất nhưng không trả về đường dẫn.",
                            )
                        return await self._download_video(client, video_url)
                    if task_status in FAILED_TASK_STATUSES:
                        raise AIProviderError(502, self._task_error(task.get("error")))
                    if (
                        task_status not in PENDING_TASK_STATUSES
                        and not task_status.startswith("waiting_")
                    ):
                        raw_status = task.get("status")
                        fields = ", ".join(sorted(task))
                        raise AIProviderError(
                            502,
                            "Agnes API trả về trạng thái video chưa được hỗ trợ "
                            f"({str(raw_status)[:80]!r}; các trường: {fields[:300]}).",
                        )

                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise AIProviderError(
                            504,
                            f"Agnes chưa hoàn tất video trong thời gian chờ. Mã video: {video_id}",
                        )
                    await asyncio.sleep(min(poll_delay, remaining))
                    try:
                        task = await self._request_json(
                            client,
                            "GET",
                            status_url,
                            headers=headers,
                        )
                        poll_delay = VIDEO_POLL_INTERVAL_SECONDS
                    except _TransientAgnesError as error:
                        logger.warning(
                            "Agnes video status query returned HTTP %s; retrying the same task",
                            error.status_code,
                        )
                        poll_delay = min(poll_delay * 2, 60)
                    except httpx.TimeoutException:
                        logger.warning("Agnes video status query timed out; retrying the same task")
                        poll_delay = min(poll_delay * 2, 60)
        except AIProviderError:
            raise
        except httpx.TimeoutException as error:
            raise AIProviderError(504, "Kết nối Agnes API quá thời gian chờ.") from error
        except httpx.RequestError as error:
            logger.warning("Could not reach Agnes video API: %s", type(error).__name__)
            raise AIProviderError(502, "Không thể kết nối Agnes API.") from error

    async def _request_json(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        json_body: dict[str, object] | None = None,
    ) -> dict[str, object]:
        async with client.stream(method, url, headers=headers, json=json_body) as response:
            if response.status_code in {429, 500, 502, 503, 504}:
                detail = await self._response_detail(response)
                raise _TransientAgnesError(response.status_code, detail)
            if response.status_code < 200 or response.status_code >= 300:
                detail = await self._response_detail(response)
                if response.status_code == 401:
                    message = "Agnes API key is invalid. Check AGNES_API_KEY."
                    app_status = 401
                elif response.status_code == 403:
                    message = "Agnes API denied access. Check model permissions for this account."
                    app_status = 403
                elif response.status_code == 402:
                    message = "Agnes account quota is insufficient or billing is disabled."
                    app_status = 402
                else:
                    message = f"Agnes API returned HTTP {response.status_code}."
                    app_status = 502
                if detail:
                    message = f"{message} Chi tiết: {detail[:300]}"
                raise AIProviderError(app_status, message)

            content = await self._read_limited(response, MAX_RESPONSE_BYTES)
        try:
            result = json.loads(content)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise AIProviderError(502, "Agnes API trả về dữ liệu JSON không hợp lệ.") from error
        if not isinstance(result, dict):
            raise AIProviderError(502, "Agnes API trả về dữ liệu tác vụ không hợp lệ.")
        return result

    async def _download_video(self, client: httpx.AsyncClient, url: str) -> bytes:
        for redirect_count in range(MAX_DOWNLOAD_REDIRECTS + 1):
            self._validate_download_url(url)
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location or redirect_count == MAX_DOWNLOAD_REDIRECTS:
                        raise AIProviderError(502, "Không thể tải video từ Agnes API.")
                    url = str(response.url.join(location))
                    continue
                if response.status_code < 200 or response.status_code >= 300:
                    raise AIProviderError(
                        502,
                        f"Không thể tải video từ Agnes API (HTTP {response.status_code}).",
                    )
                content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
                if content_type not in {"video/mp4", "application/octet-stream"}:
                    raise AIProviderError(502, "Agnes API trả về định dạng video không hợp lệ.")
                video = await self._read_limited(response, MAX_VIDEO_BYTES)
                if len(video) < 12 or video[4:8] != b"ftyp":
                    raise AIProviderError(502, "Agnes API không trả về tệp MP4 hợp lệ.")
                return video
        raise AIProviderError(502, "Không thể tải video từ Agnes API.")

    @staticmethod
    def _validate_download_url(url: str) -> None:
        try:
            parsed = urlsplit(url)
        except ValueError as error:
            raise AIProviderError(502, "Agnes API trả về URL video không an toàn.") from error
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise AIProviderError(502, "Agnes API trả về URL video không an toàn.")
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError:
            return
        if not address.is_global:
            raise AIProviderError(502, "Agnes API trả về URL video không an toàn.")

    @staticmethod
    async def _read_limited(response: httpx.Response, max_bytes: int) -> bytes:
        chunks: list[bytes] = []
        size = 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > max_bytes:
                raise AIProviderError(502, "Dữ liệu video từ Agnes vượt quá giới hạn lưu trữ.")
            chunks.append(chunk)
        return b"".join(chunks)

    @staticmethod
    async def _response_detail(response: httpx.Response) -> str:
        content = await AgnesVideoStrategy._read_limited(response, MAX_RESPONSE_BYTES)
        try:
            body = json.loads(content)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return content.decode("utf-8", errors="replace").strip()
        if isinstance(body, dict):
            detail = body.get("detail") or body.get("message")
            if isinstance(detail, str):
                return detail.strip()
            if isinstance(detail, dict):
                message = detail.get("message")
                if isinstance(message, str):
                    return message.strip()
            error = body.get("error")
            if isinstance(error, str):
                return error.strip()
            if isinstance(error, dict):
                code = error.get("code")
                message = error.get("message")
                parts = [part.strip() for part in (code, message) if isinstance(part, str) and part.strip()]
                return ": ".join(parts)
        return ""

    @staticmethod
    def _is_queue_full(detail: str) -> bool:
        normalized = detail.casefold().replace("_", " ")
        return "queue" in normalized and "full" in normalized

    @staticmethod
    def _normalize_task_status(task: dict[str, object]) -> str:
        raw_status = task.get("status")
        if not isinstance(raw_status, str) or not raw_status.strip():
            fields = ", ".join(sorted(task))
            raise AIProviderError(
                502,
                "Agnes API không trả về trạng thái video hợp lệ "
                f"(các trường: {fields[:300]}).",
            )
        return raw_status.strip().casefold().replace("-", "_").replace(" ", "_")

    @staticmethod
    def _transient_error(error: "_TransientAgnesError") -> AIProviderError:
        if error.status_code == 429:
            message = "Agnes đang giới hạn số yêu cầu (HTTP 429). Vui lòng chờ khoảng một phút."
        elif error.status_code == 503:
            message = "Agnes API tạm thời không sẵn sàng (HTTP 503). Vui lòng thử lại sau."
        else:
            message = f"Agnes API tạm thời gặp lỗi (HTTP {error.status_code}). Vui lòng thử lại sau."
        if error.detail:
            message = f"{message} Chi tiết: {error.detail[:300]}"
        return AIProviderError(error.status_code, message)

    @staticmethod
    def _task_error(error: object) -> str:
        detail = error.get("message") if isinstance(error, dict) else error
        if isinstance(detail, str) and detail.strip():
            return f"Agnes không thể tạo video. Chi tiết: {detail.strip()[:300]}"
        return "Agnes không thể tạo video. Vui lòng kiểm tra hạn mức tài khoản và thử lại."


class _TransientAgnesError(Exception):
    def __init__(self, status_code: int, detail: str = "") -> None:
        super().__init__(f"Agnes API returned HTTP {status_code}.")
        self.status_code = status_code
        self.detail = detail


async def generate_video(
    prompt: str,
    aspect_ratio: str,
    duration: int,
    model: str,
    *,
    audio_enabled: bool = False,
    audio_style: str = "auto",
    voice_language: str = "vi",
    voice_style: str = "female_warm",
    narration: str = "",
    api_key: str | None = None,
) -> bytes:
    if model == KIE_MODEL:
        return await KieVideoStrategy().generate(
            prompt,
            aspect_ratio,
            duration,
            audio_enabled=audio_enabled,
            audio_style=audio_style,
            voice_language=voice_language,
            voice_style=voice_style,
            narration=narration,
            api_key=api_key,
        )
    return await AgnesVideoStrategy().generate(prompt, aspect_ratio, duration, model, api_key)
