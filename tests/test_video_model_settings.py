import unittest
from unittest.mock import patch

from app.core.ai_models import public_ai_models
from app.services import model_settings, video_readiness
from app.services import provider_keys


class _FakeStream:
    def __init__(self):
        self.closed = False

    async def aclose(self):
        self.closed = True




class _Cursor:
    def __init__(self, rows=()):
        self._rows = list(rows)

    def fetchall(self):
        return self._rows


class _Connection:
    def __init__(self, rows=()):
        self.rows = rows
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        return _Cursor(self.rows)


class _Pool:
    def __init__(self, rows=()):
        from contextlib import contextmanager
        self.connection_obj = _Connection(rows)
        self.connection = contextmanager(lambda: (yield self.connection_obj))


class VideoModelSettingsTests(unittest.TestCase):
    def test_model_states_default_enabled_and_read_explicit_disabled_value(self):
        pool = _Pool([("model.video.agnes-video-2.5-flash.enabled", "false")])
        states = model_settings.video_model_states(pool)
        self.assertFalse(states["agnes-video-2.5-flash"])
        self.assertTrue(states["pixverse-v7/text-to-video"])

    def test_toggle_persists_to_existing_system_settings(self):
        pool = _Pool()
        model_settings.set_video_model_enabled(pool, "pixverse-v7/text-to-video", False)
        sql, params = pool.connection_obj.calls[0]
        self.assertIn("INSERT INTO system_settings", sql)
        self.assertEqual(params[1], "false")

    def test_generic_toggle_is_persisted_for_image_and_website_models(self):
        for generation_type, model_id in [("image", "flux"), ("website", "openai")]:
            pool = _Pool()
            model_settings.set_model_enabled(pool, generation_type, model_id, False)
            sql, params = pool.connection_obj.calls[0]
            self.assertIn("INSERT INTO system_settings", sql)
            self.assertEqual(params[0], f"model.{generation_type}.{model_id}.enabled")
            self.assertEqual(params[1], "false")

    def test_provider_key_listing_exposes_only_generic_mask(self):
        with patch("app.services.provider_keys._rows", return_value={}), patch(
            "app.services.provider_keys._environment_key", return_value="secret-provider-key-1234"
        ):
            listed = provider_keys.list_provider_keys(_Pool(), "kie")
        primary = listed[0]
        self.assertTrue(primary["configured"])
        self.assertEqual(primary["masked"], "••••••••")
        self.assertNotIn("1234", primary["masked"])

    def test_provider_status_uses_recent_result_without_exposing_raw_error(self):
        from datetime import datetime, timezone

        stamp = datetime(2026, 12, 20, tzinfo=timezone.utc)

        class ProviderConnection(_Connection):
            def execute(self, sql, params=None):
                self.calls.append((sql, params))
                if "SELECT DISTINCT ON (provider)" in sql:
                    return _Cursor([("kie", "failed", "PROVIDER_ERROR", "provider secret-key error", stamp)])
                return _Cursor([])

        class ProviderPool:
            def __init__(self):
                self.connection_obj = ProviderConnection()
                from contextlib import contextmanager
                self.connection = contextmanager(lambda: (yield self.connection_obj))

        with patch("app.services.provider_keys.resolve_provider_keys", side_effect=lambda _pool, provider: ["opaque"] if provider == "kie" else []):
            states = model_settings.provider_statuses(ProviderPool())
        self.assertEqual(states["kie"]["state"], "error")
        self.assertIn("Dịch vụ", states["kie"]["latest_error"])
        self.assertNotIn("secret-key", states["kie"]["latest_error"])
        self.assertEqual(states["pollinations"]["state"], "missing")

class VideoReadinessTests(unittest.IsolatedAsyncioTestCase):
    async def test_tcp_preflight_uses_fake_connector_and_closes_stream(self):
        stream = _FakeStream()
        seen = []

        async def fake_connect(host, port):
            seen.append((host, port))
            return stream

        with patch("app.services.video_readiness.config.AGNES_API_BASE_URL", "https://apihub.agnes-ai.com/v1"):
            self.assertTrue(await video_readiness.provider_reachable("agnes", fake_connect))
        self.assertEqual(seen, [("apihub.agnes-ai.com", 443)])
        self.assertTrue(stream.closed)

    async def test_tcp_preflight_reports_unreachable_without_external_call(self):
        async def fake_connect(_host, _port):
            raise OSError("simulated connection failure")

        with patch("app.services.video_readiness.config.KIE_API_BASE_URL", "https://api.kie.ai"):
            self.assertFalse(await video_readiness.provider_reachable("kie", fake_connect))


class PublicVideoModelTests(unittest.TestCase):
    def test_disabled_video_model_is_not_public(self):
        models = public_ai_models({"agnes-video-2.5-flash": False, "pixverse-v7/text-to-video": True})
        self.assertEqual([item["id"] for item in models["video"]], ["pixverse-v7/text-to-video"])

    def test_disabled_models_of_every_type_are_not_public(self):
        models = public_ai_models({"image": {"flux": False}, "video": {}, "website": {"openai": False}})
        self.assertNotIn("flux", [item["id"] for item in models["image"]])
        self.assertNotIn("openai", [item["id"] for item in models["website"]])


if __name__ == "__main__":
    unittest.main()
