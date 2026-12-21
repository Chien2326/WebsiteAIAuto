import base64
import json
import unittest
from unittest.mock import patch

import httpx

from app.services import gemini
from app.services.ai_image import generate_images
from app.services.ai_website import generate_website
from app.services.site_builder import sample_spec

WEBSITE = {
    **sample_spec("coffee", "English").model_dump(mode="json", exclude={"sections", "hero_image"}),
    "contact": {"title": "Talk", "body": "Write to us", "cta": "Contact"},
    "hero_image_prompt": "A calm coffee bar",
}


def mock(handler):
    return patch.object(gemini, "transport", httpx.MockTransport(handler))


class GeminiClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_image_generation_sends_key_and_decodes_inline_data(self) -> None:
        seen = []
        raw_png = b"\x89PNG\r\n\x1a\nfake"

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "Done"},
                                    {
                                        "inlineData": {
                                            "mimeType": "image/png",
                                            "data": base64.b64encode(raw_png).decode("ascii"),
                                        }
                                    },
                                ]
                            }
                        }
                    ]
                },
            )

        with mock(handler):
            images, errors = await generate_images(
                "Hồ nước",
                "3D",
                "16:9",
                1,
                "gemini-secret",
                model="gemini-2.5-flash-image",
                provider="gemini",
            )

        self.assertEqual(errors, [])
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].content, raw_png)
        self.assertEqual(images[0].extension, "png")
        self.assertEqual(seen[0].headers["x-goog-api-key"], "gemini-secret")
        self.assertEqual(seen[0].url.path, "/v1beta/models/gemini-2.5-flash-image:generateContent")
        body = json.loads(seen[0].content)
        self.assertEqual(body["generationConfig"]["responseModalities"], ["TEXT", "IMAGE"])
        self.assertEqual(body["generationConfig"]["imageConfig"]["aspectRatio"], "16:9")

    async def test_website_generation_uses_json_schema_and_validates(self) -> None:
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": json.dumps(WEBSITE)}]}}
                    ]
                },
            )

        with mock(handler):
            copy = await generate_website(
                "cafe",
                "coffee",
                "sage",
                "English",
                "gemini-secret",
                model="gemini-2.5-flash",
                provider="gemini",
            )

        self.assertEqual(copy.brand, WEBSITE["brand"])
        body = json.loads(seen[0].content)
        self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
        self.assertIn("responseJsonSchema", body["generationConfig"])

    async def test_maps_errors_and_timeouts(self) -> None:
        def error_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, json={"error": {"message": "API key not valid"}})

        with mock(error_handler):
            images, errors = await generate_images(
                "p",
                "3D",
                "1:1",
                1,
                "bad-key",
                model="gemini-2.5-flash-image",
                provider="gemini",
            )
        self.assertEqual(images, [])
        self.assertEqual(errors[0].status_code, 403)
        self.assertIn("GEMINI_API_KEY", errors[0].detail)

        def timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        with mock(timeout_handler):
            _, errors = await generate_images(
                "p",
                "3D",
                "1:1",
                1,
                "key",
                provider="gemini",
            )
        self.assertEqual(errors[0].status_code, 504)


if __name__ == "__main__":
    unittest.main()
