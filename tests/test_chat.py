from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.api.chat import ChatMessage, ChatPayload, chat
from app.core.rate_limit import ALL_LIMITERS, chat_limiter



class ChatEndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.original_limit = chat_limiter.limit
        for limiter in ALL_LIMITERS:
            limiter.reset()

    def tearDown(self):
        chat_limiter.limit = self.original_limit
        for limiter in ALL_LIMITERS:
            limiter.reset()

    async def test_authenticated_chat_limit_is_per_user(self):
        chat_limiter.limit = 1
        payload = ChatPayload(messages=[ChatMessage(role="user", content="support please")])
        with patch("app.api.chat.ai_chat.reply", new=AsyncMock(return_value="Sure.")):
            async def send_as(user_id):
                request = SimpleNamespace(
                    session={"user_id": user_id},
                    client=SimpleNamespace(host="127.0.0.1"),
                    app=SimpleNamespace(state=SimpleNamespace(db_pool=None)),
                )
                return await chat(payload, request)

            self.assertEqual((await send_as("user-a"))["reply"], "Sure.")
            self.assertEqual((await send_as("user-b"))["reply"], "Sure.")
            with self.assertRaises(HTTPException) as error:
                await send_as("user-a")
            self.assertEqual(error.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()
