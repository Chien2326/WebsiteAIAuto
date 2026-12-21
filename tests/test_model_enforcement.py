import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.api.image_gen import ImageGenerationPayload, create_image
from app.api.website_gen import WebsiteGenerationPayload, create_website
from app.models.user import User


class DisabledModelEnforcementTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_image_model_is_rejected_before_key_lookup(self):
        user = User(id="user-1", email="user@example.com", full_name="User", role="user")
        with (
            patch("app.api.image_gen.model_settings.model_enabled", return_value=False),
            patch("app.api.image_gen.provider_keys.resolve_provider_keys") as key_lookup,
        ):
            with self.assertRaises(HTTPException) as raised:
                await create_image(SimpleNamespace(state=SimpleNamespace()), ImageGenerationPayload(prompt="A forest", model="flux"), user, object())
        self.assertEqual(raised.exception.status_code, 503)
        key_lookup.assert_not_called()

    async def test_disabled_website_model_is_rejected_before_key_lookup(self):
        user = User(id="user-1", email="user@example.com", full_name="User", role="user")
        with (
            patch("app.api.website_gen.model_settings.model_enabled", return_value=False),
            patch("app.api.website_gen.provider_keys.resolve_provider_keys") as key_lookup,
        ):
            with self.assertRaises(HTTPException) as raised:
                await create_website(SimpleNamespace(state=SimpleNamespace()), WebsiteGenerationPayload(prompt="A cafe", model="openai", with_hero_image=False), user, object())
        self.assertEqual(raised.exception.status_code, 503)
        key_lookup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
