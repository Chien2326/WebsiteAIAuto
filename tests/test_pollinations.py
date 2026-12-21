import json
import unittest
from unittest.mock import patch

import httpx

from app.services import pollinations
from app.services.ai_errors import AIProviderError
from app.services.ai_image import generate_images
from app.services.ai_website import generate_website
from app.services.site_builder import sample_spec

WEBSITE = {
    **sample_spec("coffee", "English").model_dump(mode="json", exclude={"sections", "hero_image"}),
    "contact": {"title": "Talk", "body": "Write to us", "cta": "Contact"},
    "hero_image_prompt": "A calm coffee bar",
}


def mock(handler):
    return patch.object(pollinations, "transport", httpx.MockTransport(handler))


class PollinationsClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_sends_bearer_key_and_prompt_in_path(self) -> None:
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, headers={"content-type": "image/png"}, content=b"png")

        with mock(handler):
            images, errors = await generate_images("Hồ nước", "3D", "1:1", 1, "secret-key")

        self.assertEqual(errors, [])
        self.assertEqual(images[0].content, b"png")
        self.assertEqual(images[0].extension, "png")
        self.assertEqual(seen[0].headers["authorization"], "Bearer secret-key")
        self.assertTrue(seen[0].url.path.startswith("/image/H"))
        self.assertEqual(seen[0].url.params["aspectRatio"], "1:1")

    async def test_partial_image_failures_are_returned_not_raised(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 2:
                return httpx.Response(429, json={"message": "slow down"})
            return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=b"jpg")

        with mock(handler):
            images, errors = await generate_images("p", "3D", "1:1", 3, "key")

        self.assertEqual(len(images), 2)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].status_code, 429)
        self.assertIn("slow down", errors[0].detail)

    async def test_maps_provider_errors_and_rejects_wrong_content(self) -> None:
        cases = [
            (httpx.Response(401, json={"detail": "bad key"}), 401),
            (httpx.Response(500, text="boom"), 502),
            (httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html>"), 502),
            (httpx.Response(200, headers={"content-type": "image/png"}, content=b""), 502),
        ]
        for response, expected in cases:
            with self.subTest(expected=expected, status=response.status_code):
                with mock(lambda request, response=response: response):
                    images, errors = await generate_images("p", "3D", "1:1", 1, "key")
                self.assertEqual(images, [])
                self.assertEqual(errors[0].status_code, expected)

    async def test_timeout_becomes_504(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        with mock(handler):
            _, errors = await generate_images("p", "3D", "1:1", 1, "key")
        self.assertEqual(errors[0].status_code, 504)

    async def test_oversized_media_is_rejected(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, headers={"content-type": "image/png"}, content=b"x" * 64)

        with mock(handler), patch("app.services.ai_image.MAX_IMAGE_BYTES", 16):
            _, errors = await generate_images("p", "3D", "1:1", 1, "key")
        self.assertIn("giới hạn", errors[0].detail)

    async def test_website_copy_is_validated(self) -> None:
        def reply(content: str):
            return lambda request: httpx.Response(
                200, json={"choices": [{"message": {"content": content}}]}
            )

        with mock(reply(json.dumps(WEBSITE))):
            website = await generate_website("cafe", "coffee", "sage", "English", "key")
        self.assertEqual(website.brand, WEBSITE["brand"])
        self.assertEqual(website.hero_image_prompt, "A calm coffee bar")

        broken = {**WEBSITE, "services": {"title": "x", "items": []}}
        with mock(reply(json.dumps(broken))), self.assertRaises(AIProviderError):
            await generate_website("cafe", "coffee", "sage", "English", "key")

    async def test_selected_model_is_forwarded_to_pollinations(self) -> None:
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            if request.url.path.startswith("/image/"):
                return httpx.Response(200, headers={"content-type": "image/png"}, content=b"png")
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(WEBSITE)}}]})

        with mock(handler):
            await generate_images("p", "3D", "1:1", 1, "key", model="flux")
            await generate_website("cafe", "coffee", "sage", "English", "key", model="gemini")

        self.assertEqual(seen[0].url.params["model"], "flux")
        self.assertEqual(json.loads(seen[1].content)["model"], "gemini")


if __name__ == "__main__":
    unittest.main()
