import unittest

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core import config
from app.core.ai_models import IMAGE_MODELS, resolve_model, resolve_model_option
from app.core.dependencies import require_provider_api_key
from app.core.rate_limit import ALL_LIMITERS
from app.main import app


class ApiBehaviorTests(unittest.TestCase):
    def setUp(self) -> None:
        # No lifespan: run without PostgreSQL, whatever .env says.
        app.state.db_pool = None
        for limiter in ALL_LIMITERS:
            limiter.reset()
        self.client = TestClient(app)

    def test_protected_api_returns_json_401_instead_of_redirect(self) -> None:
        for method, path in [
            ("get", "/api/admin/summary"),
            ("get", "/api/admin/generations/5f202bb9-11e7-48f5-914b-1e287e09509e/preview"),
            ("get", "/api/admin/users"),
            ("post", "/api/video/generate"),
            ("get", "/api/generations/5f202bb9-11e7-48f5-914b-1e287e09509e/assets/"
                    "e8532246-6902-4551-87e8-6b3f8074d345"),
            ("get", "/api/generations"),
            ("get", "/api/sites"),
            ("post", "/api/website/render"),
            ("post", "/api/website/export"),
            ("get", "/api/website/sample"),
        ]:
            with self.subTest(path=path):
                response = getattr(self.client, method)(
                    path,
                    follow_redirects=False,
                    **({"json": {"prompt": "x"}} if method == "post" else {}),
                )
                self.assertEqual(response.status_code, 401)
                body = response.json()
                self.assertEqual(body["error"]["code"], "UNAUTHORIZED")
                self.assertIsInstance(body["error"]["message"], str)

    def test_unknown_api_path_is_404_json_not_the_spa(self) -> None:
        for method in ("get", "post"):
            with self.subTest(method=method):
                response = getattr(self.client, method)("/api/does-not-exist")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.headers["content-type"], "application/json")

    def test_malformed_json_returns_422_not_500(self) -> None:
        response = self.client.post(
            "/api/image/generate",
            content="{bad json",
            headers={"content-type": "application/json"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "INVALID_INPUT")

    def test_public_config_exposes_server_side_credit_prices(self) -> None:
        config = self.client.get("/api/config").json()
        prices = config["credit_prices"]
        self.assertEqual(set(prices), {"image_per_image", "image_by_model", "video_per_video", "website"})
        self.assertEqual(prices["image_per_image"], 3)
        self.assertEqual(prices["video_per_video"], 7)
        self.assertEqual(prices["website"], 10)
        self.assertEqual(set(prices["image_by_model"]), {model.id for model in IMAGE_MODELS})
        self.assertTrue(all(isinstance(value, int) and value > 0 for value in prices["image_by_model"].values()))
        self.assertEqual(set(config["models"]), {"image", "video", "website"})
        for kind in ("image", "video", "website"):
            self.assertTrue(any(not item["locked"] for item in config["models"][kind]))

    def test_resolve_model_validates_available_models(self) -> None:
        self.assertIsNotNone(resolve_model("image", None))
        self.assertEqual(resolve_model("image", "flux"), "flux")
        self.assertEqual(resolve_model("video", None), "agnes-video-2.5-flash")
        self.assertEqual(
            resolve_model_option("video", "agnes-video-2.5-flash").provider,
            "agnes",
        )
        self.assertEqual(resolve_model("website", "openai"), "openai")
        self.assertEqual(resolve_model_option("image", "gptimage").provider, "pollinations")
        self.assertEqual(resolve_model_option("image", "flux").provider, "pollinations")
        self.assertIsNone(resolve_model("image", "imagen-pro-example"))
        self.assertIsNone(resolve_model("video", "seedance"))

    def test_require_provider_api_key_checks_selected_provider(self) -> None:
        original = config.GEMINI_API_KEY
        try:
            config.GEMINI_API_KEY = None
            with self.assertRaises(HTTPException) as ctx:
                require_provider_api_key("gemini")
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertIn("GEMINI_API_KEY", ctx.exception.detail)

            config.GEMINI_API_KEY = "test-gemini-key"
            self.assertEqual(require_provider_api_key("gemini"), "test-gemini-key")
        finally:
            config.GEMINI_API_KEY = original

    def test_repeated_failed_logins_are_rate_limited(self) -> None:
        payload = {"email": "nobody@example.com", "password": "wrong-password"}
        statuses = [
            self.client.post("/api/auth/login", json=payload).status_code for _ in range(6)
        ]
        self.assertEqual(statuses[:5], [401] * 5)
        self.assertEqual(statuses[5], 429)

    def test_unknown_public_sites_are_404_not_the_spa(self) -> None:
        for path in ["/s/nope/", "/s/nope/hero.png", "/s/nope/a/b", "/s/nope/..%2F..%2Fdatabase.txt"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_security_headers_are_set(self) -> None:
        response = self.client.get("/api/config")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["x-frame-options"], "DENY")


if __name__ == "__main__":
    unittest.main()
