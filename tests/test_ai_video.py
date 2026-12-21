import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.video_gen import VideoPromptRequest
from app.core.dependencies import require_db_pool, require_verified_user
from app.main import app
from app.models.user import User
from app.services.ai_errors import AIProviderError
from app.services.ai_video import AgnesVideoStrategy


MP4_BYTES = b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00"


class AgnesVideoStrategyTests(unittest.IsolatedAsyncioTestCase):
    async def test_creates_polls_and_downloads_video_using_agnes_api(self) -> None:
        requests: list[httpx.Request] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            if request.url.path == "/v1/videos":
                self.assertEqual(request.headers["authorization"], "Bearer test-secret")
                self.assertEqual(
                    json.loads(request.content),
                    {
                        "model": "agnes-video-2.5-flash",
                        "prompt": "A bird flying at sunset",
                        "seconds": "8",
                        "mode": "text",
                        "size": "720P",
                        "aspect_ratio": "9:16",
                        "n": 1,
                    },
                )
                return httpx.Response(200, json={"video_id": "video-123", "status": "pending"})
            if request.url.path == "/agnesapi":
                self.assertEqual(request.headers["authorization"], "Bearer test-secret")
                self.assertEqual(
                    dict(request.url.params),
                    {
                        "video_id": "video-123",
                        "model_name": "agnes-video-2.5-flash",
                    },
                )
                return httpx.Response(
                    200,
                    json={
                        "status": "completed",
                        "video_url": "https://cdn.agnes.example/generated.mp4",
                    },
                )
            self.assertEqual(request.url, "https://cdn.agnes.example/generated.mp4")
            self.assertNotIn("authorization", request.headers)
            return httpx.Response(200, headers={"content-type": "video/mp4"}, content=MP4_BYTES)

        strategy = AgnesVideoStrategy(transport=httpx.MockTransport(handler))
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
            patch(
                "app.services.ai_video.config.AGNES_API_BASE_URL",
                "https://apihub.agnes-ai.com/v1",
            ),
            patch("app.services.ai_video.asyncio.sleep", new=AsyncMock()),
        ):
            result = await strategy.generate(
                "A bird flying at sunset",
                "9:16",
                8,
                "agnes-video-2.5-flash",
            )

        self.assertEqual(result, MP4_BYTES)
        self.assertEqual([request.url.path for request in requests], [
            "/v1/videos",
            "/agnesapi",
            "/generated.mp4",
        ])

    async def test_requires_agnes_api_key(self) -> None:
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", None),
            self.assertRaises(AIProviderError) as context,
        ):
            await AgnesVideoStrategy().generate(
                "A bird flying at sunset",
                "16:9",
                5,
                "agnes-video-2.5-flash",
            )

        self.assertEqual(context.exception.status_code, 503)
        self.assertIn("AGNES_API_KEY", context.exception.detail)

    async def test_maps_api_key_errors(self) -> None:
        strategy = AgnesVideoStrategy(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(401, json={"detail": "bad key"})
            )
        )
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
            patch(
                "app.services.ai_video.config.AGNES_API_BASE_URL",
                "https://apihub.agnes-ai.com/v1",
            ),
            self.assertRaises(AIProviderError) as context,
        ):
            await strategy.generate("A forest", "16:9", 5, "agnes-video-2.5-flash")

        self.assertEqual(context.exception.status_code, 401)
        self.assertIn("API key is invalid", context.exception.detail)

    async def test_retries_poll_errors_without_creating_a_second_video(self) -> None:
        create_count = 0
        poll_count = 0

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal create_count, poll_count
            if request.url.path == "/v1/videos":
                create_count += 1
                return httpx.Response(200, json={"video_id": "video-123", "status": "queued"})
            if request.url.path == "/agnesapi":
                poll_count += 1
                if poll_count == 1:
                    return httpx.Response(503, json={"detail": "temporarily unavailable"})
                return httpx.Response(
                    200,
                    json={
                        "status": "completed",
                        "url": "https://cdn.agnes.example/generated.mp4",
                    },
                )
            return httpx.Response(200, headers={"content-type": "video/mp4"}, content=MP4_BYTES)

        strategy = AgnesVideoStrategy(transport=httpx.MockTransport(handler))
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
            patch(
                "app.services.ai_video.config.AGNES_API_BASE_URL",
                "https://apihub.agnes-ai.com/v1",
            ),
            patch("app.services.ai_video.asyncio.sleep", new=AsyncMock()),
        ):
            result = await strategy.generate("A forest", "16:9", 5, "agnes-video-2.5-flash")

        self.assertEqual(result, MP4_BYTES)
        self.assertEqual(create_count, 1)
        self.assertEqual(poll_count, 2)

    async def test_retries_only_explicit_queue_full_create_rejections(self) -> None:
        create_count = 0
        sleep = AsyncMock()

        async def async_handler(request: httpx.Request) -> httpx.Response:
            nonlocal create_count
            if request.url.path == "/v1/videos":
                create_count += 1
                if create_count < 3:
                    return httpx.Response(
                        503,
                        json={
                            "error": {
                                "code": "video_queue_full",
                                "message": "Video queue is full, please retry later.",
                            }
                        },
                    )
                return httpx.Response(
                    200,
                    json={
                        "video_id": "video-123",
                        "status": "completed",
                        "url": "https://cdn.agnes.example/generated.mp4",
                    },
                )
            return httpx.Response(200, headers={"content-type": "video/mp4"}, content=MP4_BYTES)

        strategy = AgnesVideoStrategy(transport=httpx.MockTransport(async_handler))
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
            patch(
                "app.services.ai_video.config.AGNES_API_BASE_URL",
                "https://apihub.agnes-ai.com/v1",
            ),
            patch("app.services.ai_video.asyncio.sleep", new=sleep),
        ):
            result = await strategy.generate("A forest", "16:9", 5, "agnes-video-2.5-flash")

        self.assertEqual(result, MP4_BYTES)
        self.assertEqual(create_count, 3)
        self.assertEqual([call.args[0] for call in sleep.await_args_list], [30, 60])

    async def test_non_queue_create_service_error_is_reported_without_retry(self) -> None:
        create_count = 0

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal create_count
            create_count += 1
            return httpx.Response(503, json={"detail": "upstream unavailable"})

        strategy = AgnesVideoStrategy(transport=httpx.MockTransport(handler))
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
            patch(
                "app.services.ai_video.config.AGNES_API_BASE_URL",
                "https://apihub.agnes-ai.com/v1",
            ),
            patch("app.services.ai_video.asyncio.sleep", new=AsyncMock()) as sleep,
            self.assertRaises(AIProviderError) as context,
        ):
            await strategy.generate("A forest", "16:9", 5, "agnes-video-2.5-flash")

        self.assertEqual(create_count, 1)
        sleep.assert_not_awaited()
        self.assertIn("HTTP 503", context.exception.detail)
        self.assertIn("upstream unavailable", context.exception.detail)

    async def test_stops_queue_full_retries_after_about_fifteen_minutes(self) -> None:
        create_count = 0
        sleep = AsyncMock()

        async def handler(_: httpx.Request) -> httpx.Response:
            nonlocal create_count
            create_count += 1
            return httpx.Response(
                503,
                json={"detail": "video queue is full, please retry later"},
            )

        strategy = AgnesVideoStrategy(transport=httpx.MockTransport(handler))
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
            patch(
                "app.services.ai_video.config.AGNES_API_BASE_URL",
                "https://apihub.agnes-ai.com/v1",
            ),
            patch("app.services.ai_video.asyncio.sleep", new=sleep),
            self.assertRaises(AIProviderError) as context,
        ):
            await strategy.generate("A forest", "16:9", 5, "agnes-video-2.5-flash")

        self.assertEqual(create_count, 16)
        self.assertEqual(len(sleep.await_args_list), 15)
        self.assertEqual(sleep.await_args_list[0].args[0], 30)
        self.assertTrue(all(call.args[0] == 60 for call in sleep.await_args_list[1:]))
        self.assertIn("khoảng 15 phút", context.exception.detail)

    async def test_unknown_task_status_is_included_in_error(self) -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/v1/videos":
                return httpx.Response(
                    200,
                    json={"video_id": "video-123", "status": "queued"},
                )
            return httpx.Response(
                200,
                json={"status": "unknown_terminal_state", "video_id": "video-123"},
            )

        strategy = AgnesVideoStrategy(transport=httpx.MockTransport(handler))
        with (
            patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
            patch(
                "app.services.ai_video.config.AGNES_API_BASE_URL",
                "https://apihub.agnes-ai.com/v1",
            ),
            patch("app.services.ai_video.asyncio.sleep", new=AsyncMock()),
            self.assertRaises(AIProviderError) as context,
        ):
            await strategy.generate("A forest", "16:9", 5, "agnes-video-2.5-flash")

        self.assertIn("unknown_terminal_state", context.exception.detail)
        self.assertIn("status, video_id", context.exception.detail)

    async def test_reports_failed_tasks_and_rejects_unsafe_video_urls(self) -> None:
        for task_response, expected in [
            (
                {"video_id": "video-123", "status": "failed", "error": {"message": "quota"}},
                "quota",
            ),
            (
                {"video_id": "video-123", "status": "completed", "url": "http://127.0.0.1/a.mp4"},
                "không an toàn",
            ),
        ]:
            async def handler(request: httpx.Request) -> httpx.Response:
                if request.url.path == "/v1/videos":
                    return httpx.Response(
                        200,
                        json={"video_id": "video-123", "status": "queued"},
                    )
                if request.url.path == "/agnesapi":
                    return httpx.Response(200, json=task_response)
                self.fail("Unsafe video URL must not be fetched.")

            strategy = AgnesVideoStrategy(transport=httpx.MockTransport(handler))
            with (
                patch("app.services.ai_video.config.AGNES_API_KEY", "test-secret"),
                patch(
                    "app.services.ai_video.config.AGNES_API_BASE_URL",
                    "https://apihub.agnes-ai.com/v1",
                ),
                patch("app.services.ai_video.asyncio.sleep", new=AsyncMock()),
                self.assertRaises(AIProviderError) as context,
            ):
                await strategy.generate("A forest", "16:9", 5, "agnes-video-2.5-flash")

            self.assertIn(expected, context.exception.detail)

    def test_validates_duration_prompt_and_ratio(self) -> None:
        self.assertEqual(
            VideoPromptRequest.model_validate(
                {"prompt": " A forest ", "duration": 12, "aspect_ratio": "9:16"}
            ).model_dump(),
            {
                "prompt": "A forest",
                "model": "agnes-video-2.5-flash",
                "aspect_ratio": "9:16",
                "duration": 12,
                "audio_enabled": True,
                "audio_style": "auto",
                "voice_language": "vi",
                "voice_style": "female_warm",
                "narration": "",
            },
        )
        for payload in [
            {"prompt": "  "},
            {"prompt": "A forest", "duration": 3},
            {"prompt": "A forest", "duration": 13},
            {"prompt": "A forest", "aspect_ratio": "auto"},
        ]:
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                VideoPromptRequest.model_validate(payload)


class AgnesVideoEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.overrides = {
            require_verified_user: lambda: User(
                id="test-user",
                email="video@example.com",
                full_name="Video User",
                role="user",
            ),
            require_db_pool: lambda: object(),
        }

    def test_video_api_queues_prompt_generation_with_agnes_settings(self) -> None:
        queued = {"id": "test-generation", "status": "queued"}
        start_generation = AsyncMock(return_value=queued)
        with (
            patch.dict(app.dependency_overrides, self.overrides),
            patch("app.core.config.AGNES_API_KEY", "test-secret"),
            patch("app.api.video_gen._check_readiness", AsyncMock(return_value=(True, "ready", ["test-secret"]))),
            patch("app.api.video_gen.start_generation_or_http_error", start_generation),
        ):
            response = TestClient(app).post(
                "/api/video/generate",
                json={
                    "prompt": "A bird flying at sunset",
                    "duration": 8,
                    "aspect_ratio": "9:16",
                    "model": "agnes-video-2.5-flash",
                },
            )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), queued)
        self.assertEqual(start_generation.await_args.args[2:6], (
            "video",
            "A bird flying at sunset",
            {
                "renderer": "agnes",
                "model": "agnes-video-2.5-flash",
                "aspect_ratio": "9:16",
                "duration": 8,
                "audio_enabled": False,
                "audio_style": "auto",
                "voice_language": "vi",
                "voice_style": "female_warm",
                "narration": "",
            },
            7,
        ))

    def test_video_api_rejects_missing_key_and_unknown_model(self) -> None:
        start_generation = AsyncMock()
        cases = [
            (None, "agnes-video-2.5-flash", 503, "SYSTEM_ERROR"),
            ("test-secret", "unknown-model", 422, "INVALID_INPUT"),
        ]
        for api_key, model, expected_status, expected_code in cases:
            with self.subTest(api_key=api_key, model=model):
                with (
                    patch.dict(app.dependency_overrides, self.overrides),
                    patch("app.core.config.AGNES_API_KEY", api_key),
                    patch("app.api.video_gen._check_readiness", AsyncMock(return_value=(False, "not ready", []))),
                    patch("app.api.video_gen.start_generation_or_http_error", start_generation),
                ):
                    response = TestClient(app).post(
                        "/api/video/generate",
                        json={"prompt": "A forest", "model": model},
                    )
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.json()["error"]["code"], expected_code)
        start_generation.assert_not_awaited()

    def test_video_api_does_not_start_or_charge_when_preflight_fails(self) -> None:
        start_generation = AsyncMock()
        with (
            patch.dict(app.dependency_overrides, self.overrides),
            patch("app.api.video_gen._check_readiness", AsyncMock(return_value=(False, "provider unavailable", []))),
            patch("app.api.video_gen.start_generation_or_http_error", start_generation),
        ):
            response = TestClient(app).post(
                "/api/video/generate",
                json={"prompt": "A forest", "model": "agnes-video-2.5-flash"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("thử lại sau", response.json()["error"]["message"])
        start_generation.assert_not_awaited()

    def tearDown(self) -> None:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
