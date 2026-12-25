import hashlib
import hmac
import unittest
from unittest.mock import patch

from app.core import config
from app.services import payment_gateways as gw

SETTINGS = {
    "PAYOS_CLIENT_ID": "client",
    "PAYOS_API_KEY": "api",
    "PAYOS_CHECKSUM_KEY": "CHECKSUM",
    "PUBLIC_BASE_URL": "https://shop.example.com",
}


class GatewayTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.patches = [patch.object(config, key, value) for key, value in SETTINGS.items()]
        for item in self.patches:
            item.start()

    def tearDown(self) -> None:
        for item in self.patches:
            item.stop()


class PayOSTests(GatewayTestCase):
    def test_create_signature_order(self) -> None:
        signature = gw.payos_sign_create(100000, "https://c", "WA123", 42, "https://r")
        raw = "amount=100000&cancelUrl=https://c&description=WA123&orderCode=42&returnUrl=https://r"
        self.assertEqual(signature, hmac.new(b"CHECKSUM", raw.encode(), hashlib.sha256).hexdigest())

    def test_webhook_data_signing_matches_sdk_rules(self) -> None:
        data = {
            "orderCode": 42,
            "amount": 100000,
            "description": "WA123",
            "reference": "FT123",
            "code": "00",
            "desc": "success",
            "counterAccountName": None,
            "virtualAccountName": "null",
            "flag": True,
            "items": [{"quantity": 1, "name": "Gói"}],
        }
        raw = (
            "amount=100000&code=00&counterAccountName=&desc=success&description=WA123&flag=true"
            '&items=[{"name":"Gói","quantity":1}]&orderCode=42&reference=FT123&virtualAccountName='
        )
        expected = hmac.new(b"CHECKSUM", raw.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(gw.payos_sign_data(data), expected)

        body = {"code": "00", "desc": "success", "success": True, "data": data, "signature": expected}
        self.assertTrue(gw.payos_verify_webhook(body))
        self.assertFalse(gw.payos_verify_webhook({**body, "data": {**data, "amount": 1}}))
        result = gw.payos_webhook_result(body)
        self.assertEqual((result.paid, result.reference, result.amount), (True, "42", 100000))

    def test_status_results(self) -> None:
        self.assertIsNone(gw.payos_status_result({"orderCode": 42, "status": "PENDING"}))
        paid = gw.payos_status_result({"orderCode": 42, "status": "PAID", "amount": 100000, "amountPaid": 100000, "id": "pl"})
        self.assertTrue(paid.paid)
        self.assertEqual(paid.amount, 100000)
        self.assertFalse(gw.payos_status_result({"orderCode": 42, "status": "CANCELLED", "amount": 1}).paid)


class MethodTests(GatewayTestCase):
    def test_mock_requires_explicit_development_opt_in(self) -> None:
        self.assertFalse(config.payment_mock_enabled("development", None))
        self.assertFalse(config.payment_mock_enabled("production", "true"))
        self.assertFalse(config.payment_mock_enabled("staging", "true"))
        self.assertTrue(config.payment_mock_enabled("development", "true"))

    def test_mock_checkout_is_off_by_default_and_available_when_enabled(self) -> None:
        with patch.object(config, "PAYMENT_MOCK_ENABLED", False):
            self.assertNotIn("mock", [method["id"] for method in gw.enabled_methods()])
        with patch.object(config, "PAYMENT_MOCK_ENABLED", True):
            self.assertIn("mock", [method["id"] for method in gw.enabled_methods()])

    def test_only_configured_methods_are_offered(self) -> None:
        with patch.object(config, "PAYMENT_MOCK_ENABLED", False):
            self.assertEqual([m["id"] for m in gw.enabled_methods()], ["payos"])
            with patch.object(config, "PAYOS_CHECKSUM_KEY", None):
                self.assertEqual([m["id"] for m in gw.enabled_methods()], [])


if __name__ == "__main__":
    unittest.main()
