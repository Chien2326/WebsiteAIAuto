import unittest

from app.core.errors import ErrorCode, error_payload, sanitize_input


class ErrorHandlingTests(unittest.TestCase):
    def test_sanitizes_sensitive_keys_and_text(self) -> None:
        value = sanitize_input({
            "prompt": "Use api_key=sk-1234567890",
            "password": "hunter2",
            "nested": {"token": "secret-token"},
        })

        self.assertEqual(value["password"], "[REDACTED]")
        self.assertEqual(value["nested"]["token"], "[REDACTED]")
        self.assertNotIn("sk-1234567890", value["prompt"])

    def test_error_payload_contains_only_public_fields(self) -> None:
        payload = error_payload(ErrorCode.SYSTEM_ERROR)

        self.assertEqual(
            payload,
            {
                "error": {
                    "code": "SYSTEM_ERROR",
                    "message": "Hệ thống đang gặp sự cố, vui lòng thử lại sau.",
                }
            },
        )
