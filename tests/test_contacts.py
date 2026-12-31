import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError
from psycopg import OperationalError
from psycopg_pool import ConnectionPool

from app.api.contact import ContactMessagePayload
from app.api.contact import create_contact_message
from app.core.rate_limit import contact_limiter
from app.models.user import User
from app.services.contacts import ContactContextError, ContactPersistenceError, save_contact_message


class FakeConnection:
    def __init__(self, fail_on_execute: bool = False, responses=None) -> None:
        self.calls: list[tuple[str, tuple[object, ...] | None]] = []
        self.fail_on_execute = fail_on_execute
        self.responses = list(responses or [])
        self.current_row = None

    def execute(
        self,
        query: str,
        params: tuple[object, ...] | None = None,
    ) -> "FakeConnection":
        self.calls.append((query, params))
        if self.fail_on_execute:
            raise OperationalError("database unavailable")
        self.current_row = self.responses.pop(0) if self.responses else ("message-id",)
        return self

    def fetchone(self) -> tuple[str] | None:
        return self.current_row


class FakePool:
    def __init__(self, connection: FakeConnection) -> None:
        self._connection = connection

    @contextmanager
    def connection(self):
        yield self._connection


class ContactMessageTests(unittest.IsolatedAsyncioTestCase):
    async def test_authenticated_contact_uses_server_account_email(self) -> None:
        contact_limiter.reset()
        user = User(id="user-id", email="verified@example.com", full_name="Verified Person", role="user")
        request = SimpleNamespace(
            session={}, client=SimpleNamespace(host="127.0.0.1"),
            app=SimpleNamespace(state=SimpleNamespace(db_pool=object())),
        )
        payload = ContactMessagePayload(
            name="Edited Name", email="forged@example.com", subject="Khác", message="Help",
        )
        with patch("app.api.contact.save_contact_message", new=AsyncMock(return_value="contact-id")) as save:
            await create_contact_message(payload, request, user)
        self.assertEqual(save.await_args.args[2], "verified@example.com")
        self.assertEqual(save.await_args.args[1], "Edited Name")

    def test_payload_trims_text_and_normalizes_email(self) -> None:
        payload = ContactMessagePayload(
            name="  Nguyễn Văn A ",
            email="  USER@Example.com ",
            subject=" Khác ",
            message=" Xin chào ",
        )

        self.assertEqual(payload.name, "Nguyễn Văn A")
        self.assertEqual(payload.email, "user@example.com")
        self.assertEqual(payload.subject, "Kh\u00e1c")
        self.assertEqual(payload.message, "Xin chào")

    def test_payload_rejects_blank_fields_and_invalid_email(self) -> None:
        with self.assertRaises(ValidationError):
            ContactMessagePayload(
                name=" ",
                email="invalid",
                subject="Khác",
                message="Nội dung",
            )

    async def test_saves_contact_message(self) -> None:
        connection = FakeConnection()
        pool = cast(ConnectionPool, FakePool(connection))

        message_id = await save_contact_message(
            pool,
            "Nguyễn Văn A",
            "user@example.com",
            "Hỗ trợ",
            "Xin chào",
        )

        self.assertEqual(message_id, "message-id")
        self.assertIn("INSERT INTO contact_messages", connection.calls[0][0])
        self.assertEqual(
            connection.calls[0][1],
            ("Nguyễn Văn A", "user@example.com", "Hỗ trợ", "Xin chào", None, None, None),
        )

    async def test_reports_database_errors(self) -> None:
        pool = cast(ConnectionPool, FakePool(FakeConnection(fail_on_execute=True)))

        with self.assertRaises(ContactPersistenceError):
            await save_contact_message(
                pool,
                "Nguyễn Văn A",
                "user@example.com",
                "Hỗ trợ",
                "Xin chào",
            )

    async def test_selected_generation_must_belong_to_sender(self) -> None:
        connection = FakeConnection(responses=[(False,)])
        pool = cast(ConnectionPool, FakePool(connection))
        with self.assertRaises(ContactContextError):
            await save_contact_message(
                pool, "Nguyễn Văn A", "user@example.com", "Lỗi tạo nội dung", "Xin chào",
                "user-id", "generation-id",
            )
        self.assertEqual(len(connection.calls), 1)
        self.assertIn("user_id=%s::uuid", connection.calls[0][0])


if __name__ == "__main__":
    unittest.main()
