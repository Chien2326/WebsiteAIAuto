import unittest

import httpx

from app.services import provider_checks


class ProviderCheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_pollinations_check_uses_account_key_endpoint_and_never_returns_secret(self):
        seen = {}

        async def handler(request):
            seen["url"] = str(request.url)
            seen["authorization"] = request.headers.get("authorization")
            return httpx.Response(200, json={"valid": True, "budget": 10})

        provider_checks.probe_transport = httpx.MockTransport(handler)
        try:
            result = await provider_checks.probe_provider_key("pollinations", "fake-check-key")
        finally:
            provider_checks.probe_transport = None

        self.assertEqual(seen["url"], "https://gen.pollinations.ai/account/key")
        self.assertEqual(seen["authorization"], "Bearer fake-check-key")
        self.assertEqual(result["state"], "healthy")
        self.assertNotIn("fake-check-key", str(result))
        self.assertNotIn("budget", str(result))

    async def test_kie_balance_endpoint_classifies_quota_without_generating(self):
        async def handler(request):
            self.assertTrue(request.url.path.endswith("/api/v1/chat/credit"))
            return httpx.Response(200, json={"code": 402, "msg": "no credit"})

        provider_checks.probe_transport = httpx.MockTransport(handler)
        try:
            result = await provider_checks.probe_provider_key("kie", "fake-kie-key")
        finally:
            provider_checks.probe_transport = None

        self.assertEqual(result["state"], "insufficient_credit")
        self.assertEqual(result["http_status"], 402)
        self.assertNotIn("fake-kie-key", str(result))
        self.assertNotIn("no credit", str(result))

    async def test_auth_and_rate_limit_codes_are_distinguished(self):
        for status, expected in ((401, "invalid_key"), (403, "permission_denied"), (429, "rate_limited")):
            async def handler(request, code=status):
                return httpx.Response(code)

            provider_checks.probe_transport = httpx.MockTransport(handler)
            try:
                result = await provider_checks.probe_provider_key("openai", "fake-openai-key")
            finally:
                provider_checks.probe_transport = None
            self.assertEqual(result["state"], expected)


if __name__ == "__main__":
    unittest.main()
