import unittest

from app.services.admin import _activity_summary


class ActivitySummaryTests(unittest.TestCase):
    def test_model_toggle_uses_recorded_before_and_after_values(self) -> None:
        summary, highlight = _activity_summary(
            "update", "ai_model",
            {"type": "video", "model_name": "PixVerse V7", "enabled_before": True, "enabled_after": False},
            None,
        )
        self.assertEqual(summary, "Tắt model video PixVerse V7")
        self.assertFalse(highlight)

    def test_admin_grant_is_highlighted_and_keeps_recorded_transition(self) -> None:
        summary, highlight = _activity_summary(
            "grant_admin", "user", {"role_before": "user", "role_after": "admin"}, "a@b.com"
        )
        self.assertEqual(summary, "Đổi vai trò a@b.com: user → admin")
        self.assertTrue(highlight)

    def test_legacy_model_entry_does_not_invent_previous_state(self) -> None:
        summary, _ = _activity_summary("update", "ai_model", {"model_id": "pix-v7", "enabled": False}, None)
        self.assertEqual(summary, "Cập nhật model pix-v7")

    def test_provider_key_and_unpublish_are_highlighted(self) -> None:
        key_summary, key_highlight = _activity_summary("update", "provider_api_key", {"provider": "kie", "slot": "primary"}, None)
        site_summary, site_highlight = _activity_summary("unpublish", "website", {}, None)
        self.assertIn("Đổi key kie", key_summary)
        self.assertTrue(key_highlight)
        self.assertEqual(site_summary, "Gỡ xuất bản website")
        self.assertTrue(site_highlight)


if __name__ == "__main__":
    unittest.main()
