import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.core.dependencies import require_admin
from app.core.security import hash_password
from app.models.user import User
from app.services import accounts
from app.services.admin import AdminError, adjust_credits, list_users, update_user
from app.services.auth import authenticate_user, create_user


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchall(self):
        rows = self.rows
        self.rows = []
        return rows


class FakeConnection:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((" ".join(sql.split()), params))
        response = self.responses.pop(0) if self.responses else None
        if isinstance(response, list):
            return FakeResult(response)
        return FakeResult([response] if response is not None else [])


class FakePool:
    def __init__(self, connection):
        self.connection_value = connection

    def connection(self):
        return self

    def __enter__(self):
        return self.connection_value

    def __exit__(self, exc_type, exc, traceback):
        return False


class AdminAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_require_admin_rejects_regular_user(self) -> None:
        user = User(id="u1", email="u@example.com", full_name="User", role="user")
        with self.assertRaises(HTTPException) as ctx:
            await require_admin(user)
        self.assertEqual(ctx.exception.status_code, 403)

    async def test_require_admin_accepts_admin(self) -> None:
        user = User(id="u1", email="a@example.com", full_name="Admin", role="admin")
        self.assertIs(await require_admin(user), user)

    async def test_email_login_updates_last_login_at(self) -> None:
        password_hash = hash_password("correct-password")
        connection = FakeConnection([
            (
                "u1",
                "a@example.com",
                "An",
                "user",
                password_hash,
                True,
                10,
                True,
                0,
            ),
            None,
        ])
        user = await authenticate_user(
            "a@example.com",
            "correct-password",
            FakePool(connection),
        )
        self.assertEqual(user.id, "u1")
        self.assertIn("UPDATE users SET last_login_at", connection.calls[1][0])

    async def test_registration_records_initial_login(self) -> None:
        connection = FakeConnection([
            (b"opaque-email-digest",),
            ("u1", "a@example.com", "An", 10),
        ])
        user = await create_user(
            "a@example.com",
            "An",
            "password123",
            FakePool(connection),
        )
        self.assertEqual(user.id, "u1")
        self.assertIn("signup_credit_claims", connection.calls[0][0])
        self.assertIsInstance(connection.calls[0][1][0], bytes)
        self.assertIn("credits_balance", connection.calls[1][0])

    async def test_reused_signup_email_creates_zero_credit_user(self) -> None:
        connection = FakeConnection([
            None,
            ("u2", "a@example.com", "An", 0),
        ])
        user = await create_user("a@example.com", "An", "password123", FakePool(connection))
        self.assertEqual(user.id, "u2")
        self.assertEqual(user.credits_balance, 0)
        self.assertEqual(connection.calls[1][1][3], 0)

    async def test_signup_claim_uses_normalized_email_hmac_not_readable_email(self) -> None:
        first = FakeConnection([(b"first",), ("u1", "a@example.com", "An", 10)])
        second = FakeConnection([(b"second",), ("u2", "a@example.com", "An", 10)])
        await create_user(" A@Example.com ", "An", "password123", FakePool(first))
        await create_user("a@example.com", "An", "password123", FakePool(second))
        self.assertEqual(first.calls[0][1][0], second.calls[0][1][0])
        self.assertNotIn("a@example.com", repr(first.calls[0][1]))


class AdminSecurityServiceTests(unittest.TestCase):
    def test_user_list_applies_filters_and_sort_on_server(self) -> None:
        connection = FakeConnection([
            (1,),
            [
                (
                    "u1",
                    "an@example.com",
                    "An",
                    "admin",
                    True,
                    25,
                    None,
                    None,
                    2,
                ),
            ],
        ])
        items, total = list_users(
            FakePool(connection),
            "",
            20,
            0,
            role="admin",
            status="ACTIVE",
            never_login=True,
            sort="credits",
        )
        self.assertEqual(total, 1)
        self.assertEqual(items[0]["full_name"], "An")
        self.assertEqual(items[0]["status"], "ACTIVE")
        self.assertIn("r.code = %s", connection.calls[0][0])
        self.assertIn("u.status = %s", connection.calls[0][0])
        self.assertIn("u.last_login_at IS NULL", connection.calls[0][0])
        self.assertIn("u.credits_balance DESC", connection.calls[1][0])

    def test_credit_adjustment_records_balance_and_audit_in_one_connection(self) -> None:
        connection = FakeConnection([
            (10,),
            (15,),
            None,
            None,
        ])
        result = adjust_credits(
            FakePool(connection),
            "admin-id",
            "user-id",
            5,
            "Bổ sung test",
            "127.0.0.1",
            "test-agent",
        )
        self.assertEqual(result, 15)
        self.assertIn("FOR UPDATE", connection.calls[0][0])
        transaction_call = connection.calls[2]
        self.assertIn("INSERT INTO credit_transactions", transaction_call[0])
        self.assertEqual(transaction_call[1][4:7], (10, 15, "Bổ sung test"))
        self.assertIn("INSERT INTO audit_logs", connection.calls[3][0])

    def test_credit_adjustment_rejects_negative_balance_without_writes(self) -> None:
        connection = FakeConnection([(5,)])
        with self.assertRaises(AdminError) as ctx:
            adjust_credits(FakePool(connection), "admin-id", "user-id", -10, "Trừ credit")
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(len(connection.calls), 1)

    def test_lock_revokes_session_version_and_tokens(self) -> None:
        connection = FakeConnection([
            ("user", True, "ACTIVE", "person@example.com"),
            ("user-id",),
            None,
            None,
            None,
        ])
        update_user(
            FakePool(connection),
            "admin-id",
            "user-id",
            False,
            None,
            banned_reason="Vi phạm chính sách",
        )
        update_sql = connection.calls[1][0]
        self.assertIn("session_version = CASE", update_sql)
        self.assertIn("session_version + 1", update_sql)
        self.assertIn("DELETE FROM sessions", connection.calls[2][0])
        self.assertIn("DELETE FROM user_tokens", connection.calls[3][0])
        self.assertIn("INSERT INTO audit_logs", connection.calls[4][0])

    def test_promote_requires_current_admin_password(self) -> None:
        connection = FakeConnection([
            ("user", True, "ACTIVE", "person@example.com"),
            (hash_password("correct-password"),),
        ])
        with self.assertRaises(AdminError) as ctx:
            update_user(
                FakePool(connection),
                "admin-id",
                "user-id",
                None,
                "admin",
                current_password="wrong-password",
            )
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(len(connection.calls), 2)


class PasswordResetTokenTests(unittest.TestCase):
    def test_expired_or_reused_reset_token_is_rejected(self) -> None:
        pool = FakePool(FakeConnection([]))
        with patch.object(accounts, "_consume_password_reset", return_value=None):
            self.assertIsNone(accounts.reset_password(pool, "expired-token", "new-password"))
            self.assertIsNone(accounts.reset_password(pool, "reused-token", "new-password"))


if __name__ == "__main__":
    unittest.main()
