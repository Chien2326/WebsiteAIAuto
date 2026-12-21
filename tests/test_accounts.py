import unittest
from unittest.mock import patch

from pydantic import ValidationError

from app.api.account import ChangePasswordPayload, DeletePayload, ResetPayload
from app.core import config, dependencies
from app.models.user import User
from app.services import email_templates, mailer
from app.services.accounts import AccountError, _hash, delete_account


class FakeRequest:
    def __init__(self, session: dict) -> None:
        self.session = session


class EmailTemplateTests(unittest.TestCase):
    def test_user_supplied_values_are_escaped_in_html(self) -> None:
        evil = '<script>alert(1)</script>"'
        email = email_templates.verify_email("a@example.com", evil, "https://x/verify?token=abc")
        self.assertNotIn("<script>", email.html)
        self.assertIn("&lt;script&gt;", email.html)
        self.assertIn("https://x/verify?token=abc", email.text)
        receipt = email_templates.payment_receipt("a@example.com", evil, evil, 110, 100000, "VNPay", "id-1", "10:00 13/11/2026")
        self.assertNotIn("<script>", receipt.html)
        self.assertIn("100.000đ", receipt.subject)

    def test_every_template_has_text_and_html(self) -> None:
        for email in [
            email_templates.verify_email("a@example.com", "An", "https://x/v?token=t"),
            email_templates.reset_password("a@example.com", "", "https://x/r?token=t"),
            email_templates.password_changed("a@example.com", "An"),
        ]:
            self.assertTrue(email.subject and email.text and email.html.startswith("<!doctype html>"))


class MailerTests(unittest.IsolatedAsyncioTestCase):
    async def test_without_smtp_the_email_is_logged_not_sent(self) -> None:
        email = email_templates.reset_password("a@example.com", "An", "https://x/reset?token=secret-link")
        with patch.object(config, "SMTP_HOST", None), self.assertLogs("app.mailer", "WARNING") as logs:
            self.assertFalse(await mailer.send_email(email))
        self.assertNotIn("secret-link", "\n".join(logs.output))

    async def test_smtp_failure_is_logged_not_raised(self) -> None:
        email = email_templates.password_changed("a@example.com", "An")
        with patch.object(config, "SMTP_HOST", "127.0.0.1"), patch.object(config, "SMTP_PORT", 1), \
                patch.object(config, "SMTP_SECURITY", "none"), self.assertLogs("app.mailer", "ERROR"):
            self.assertFalse(await mailer.send_email(email))


class SessionVersionTests(unittest.IsolatedAsyncioTestCase):
    async def test_revoked_session_is_rejected(self) -> None:
        user = User(id="u1", email="a@example.com", full_name="A", role="user", session_version=3)

        async def fake_get_user(user_id, pool):
            return user

        with patch.object(dependencies, "get_user_by_id", fake_get_user), \
                patch.object(dependencies, "get_connection_pool", lambda request: None):
            current = FakeRequest({"user_id": "u1", "sv": 3})
            self.assertEqual(await dependencies.get_session_user(current), user)
            stale = FakeRequest({"user_id": "u1", "sv": 2})
            self.assertIsNone(await dependencies.get_session_user(stale))
            self.assertEqual(stale.session, {}, "a revoked session is cleared")

    def test_start_session_records_the_version(self) -> None:
        request = FakeRequest({"leftover": True})
        dependencies.start_session(request, User(id="u1", email="e", full_name="", role="user", session_version=7))
        self.assertEqual(request.session, {"user_id": "u1", "sv": 7})


class PayloadTests(unittest.TestCase):
    def test_new_password_must_match_and_be_long_enough(self) -> None:
        with self.assertRaises(ValidationError):
            ResetPayload(token="t", new_password="password123", new_password_confirm="password124")
        with self.assertRaises(ValidationError):
            ChangePasswordPayload(new_password="short", new_password_confirm="short")
        ChangePasswordPayload(new_password="password123", new_password_confirm="password123")

    def test_tokens_are_stored_hashed(self) -> None:
        self.assertEqual(len(_hash("abc")), 64)
        self.assertNotEqual(_hash("abc"), "abc")

    def test_delete_payload_requires_confirmation_text(self) -> None:
        with self.assertRaises(ValidationError):
            DeletePayload(confirm_email="a@example.com", password="secret")
        DeletePayload(confirm_email="a@example.com", password="secret", confirm_text="XÓA")


class FakeDeleteConnection:
    def __init__(self, password_hash: str | None) -> None:
        self.password_hash = password_hash
        self.result = None

    def execute(self, sql, params):
        if sql.startswith("SELECT email, password_hash"):
            self.result = ("a@example.com", self.password_hash)
        elif "SELECT count(*) FROM ai_generations" in sql:
            self.result = (0,)
        elif "UPDATE ai_generations SET hidden_at" in sql:
            self.result = []
        elif "UPDATE websites" in sql:
            self.result = []
        else:
            self.result = None
        return self

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result or []


class FakeDeletePool:
    def __init__(self, password_hash: str | None = "stored") -> None:
        self.connection_obj = FakeDeleteConnection(password_hash)

    def connection(self):
        from contextlib import contextmanager

        @contextmanager
        def context():
            yield self.connection_obj

        return context()


class DeleteAccountTests(unittest.TestCase):
    def test_wrong_password_is_rejected(self) -> None:
        with patch("app.services.accounts.verify_stored_password", return_value=False):
            with self.assertRaises(AccountError) as raised:
                delete_account(FakeDeletePool(), "u1", "wrong", "a@example.com", "XÓA")
        self.assertEqual(raised.exception.status_code, 400)

    def test_wrong_confirmation_text_is_rejected(self) -> None:
        with patch("app.services.accounts.verify_stored_password", return_value=True):
            with self.assertRaises(AccountError) as raised:
                delete_account(FakeDeletePool(), "u1", "secret", "a@example.com", "XOA")
        self.assertEqual(raised.exception.status_code, 400)

    def test_valid_delete_accepts_nfc_normalized_confirmation(self) -> None:
        with patch("app.services.accounts.verify_stored_password", return_value=True):
            delete_account(FakeDeletePool(), "u1", "secret", "a@example.com", "XO\u0301A")


if __name__ == "__main__":
    unittest.main()
