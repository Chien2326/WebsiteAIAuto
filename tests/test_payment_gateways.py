import hashlib
import hmac
import unittest
from datetime import datetime
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from app.core import config
from app.services import payment_gateways as gw
from app.services.payments import NewPayment

SETTINGS = {
    "VNPAY_TMN_CODE": "TESTCODE",
    "VNPAY_HASH_SECRET": "VNPAYSECRET",
    "MOMO_PARTNER_CODE": "MOMO",
    "MOMO_ACCESS_KEY": "ACCESS",
    "MOMO_SECRET_KEY": "MOMOSECRET",
    "PAYOS_CLIENT_ID": "client",
    "PAYOS_API_KEY": "api",
    "PAYOS_CHECKSUM_KEY": "CHECKSUM",
    "PUBLIC_BASE_URL": "https://shop.example.com",
}
PAYMENT_ID = "5f202bb9-11e7-48f5-914b-1e287e09509e"


def checkout() -> gw.Checkout:
    return gw.Checkout(
        payment=NewPayment(id=PAYMENT_ID, order_code=1731400000123456, amount=100_000),
        package_name="Phổ biến",
        client_ip="203.0.113.5",
    )


class GatewayTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.patches = [patch.object(config, key, value) for key, value in SETTINGS.items()]
        for item in self.patches:
            item.start()

    def tearDown(self) -> None:
        for item in self.patches:
            item.stop()


class VNPayTests(GatewayTestCase):
    def ipn_params(self, **overrides) -> dict[str, str]:
        params = {
            "vnp_Amount": "10000000",
            "vnp_BankCode": "NCB",
            "vnp_OrderInfo": "Mua goi credit C9Studio 1",
            "vnp_PayDate": "20261113101500",
            "vnp_ResponseCode": "00",
            "vnp_TmnCode": "TESTCODE",
            "vnp_TransactionNo": "14123456",
            "vnp_TransactionStatus": "00",
            "vnp_TxnRef": PAYMENT_ID.replace("-", ""),
            **overrides,
        }
        params["vnp_SecureHash"] = gw.vnpay_sign(params)
        params["vnp_SecureHashType"] = "HmacSHA512"
        return params

    def test_payment_url_is_signed_over_the_sent_query(self) -> None:
        url = gw.vnpay_payment_url(checkout(), datetime(2026, 11, 13, 10, 0, tzinfo=gw.VN_TZ))
        query = urlsplit(url).query
        signed_part, signature = query.rsplit("&vnp_SecureHash=", 1)
        expected = hmac.new(b"VNPAYSECRET", signed_part.encode(), hashlib.sha512).hexdigest()
        self.assertEqual(signature, expected)
        params = dict(parse_qsl(signed_part))
        self.assertEqual(params["vnp_Amount"], "10000000")
        self.assertEqual(params["vnp_CreateDate"], "20261113100000")
        self.assertEqual(params["vnp_ExpireDate"], "20261113101500")
        self.assertEqual(params["vnp_ReturnUrl"], "https://shop.example.com/api/payments/return/vnpay")
        self.assertEqual(list(params), sorted(params), "parameters must be sorted")
        self.assertIn("vnp_OrderInfo=Mua+goi+credit", signed_part, "spaces are encoded as +")
        self.assertTrue(gw.vnpay_verify(dict(parse_qsl(query))))

    def test_ipn_verification_and_result(self) -> None:
        params = self.ipn_params()
        self.assertTrue(gw.vnpay_verify(params))
        result = gw.vnpay_result(params)
        self.assertTrue(result.paid)
        self.assertEqual(result.amount, 100_000)
        self.assertEqual(result.reference, PAYMENT_ID.replace("-", ""))
        self.assertEqual(result.gateway_transaction_id, "14123456")
        self.assertNotIn("vnp_SecureHash", result.payload)

    def test_tampered_or_unsigned_ipn_is_rejected(self) -> None:
        params = self.ipn_params()
        self.assertFalse(gw.vnpay_verify({**params, "vnp_Amount": "1000"}))
        self.assertFalse(gw.vnpay_verify({k: v for k, v in params.items() if k != "vnp_SecureHash"}))
        with patch.object(config, "VNPAY_HASH_SECRET", None):
            self.assertFalse(gw.vnpay_verify(params))

    def test_paid_requires_both_codes(self) -> None:
        self.assertFalse(gw.vnpay_result(self.ipn_params(vnp_TransactionStatus="02")).paid)
        self.assertFalse(gw.vnpay_result(self.ipn_params(vnp_ResponseCode="24")).paid)


class MoMoTests(GatewayTestCase):
    def ipn(self, **overrides) -> dict[str, object]:
        data: dict[str, object] = {
            "partnerCode": "MOMO",
            "orderId": PAYMENT_ID.replace("-", ""),
            "requestId": "req-1",
            "amount": 100000,
            "orderInfo": "C9Studio - Phổ biến",
            "orderType": "momo_wallet",
            "transId": 4088878653,
            "resultCode": 0,
            "message": "Thành công.",
            "payType": "qr",
            "responseTime": 1731400000000,
            "extraData": "",
            **overrides,
        }
        raw = (
            "accessKey=ACCESS&amount={amount}&extraData={extraData}&message={message}"
            "&orderId={orderId}&orderInfo={orderInfo}&orderType={orderType}"
            "&partnerCode={partnerCode}&payType={payType}&requestId={requestId}"
            "&responseTime={responseTime}&resultCode={resultCode}&transId={transId}"
        ).format(**data)
        data["signature"] = hmac.new(b"MOMOSECRET", raw.encode(), hashlib.sha256).hexdigest()
        return data

    def test_ipn_signature_follows_the_documented_field_order(self) -> None:
        data = self.ipn()
        self.assertTrue(gw.momo_verify(data))
        result = gw.momo_result(data)
        self.assertTrue(result.paid)
        self.assertEqual((result.amount, result.gateway_transaction_id), (100000, "4088878653"))

    def test_rejects_tampering_and_other_partners(self) -> None:
        data = self.ipn()
        self.assertFalse(gw.momo_verify({**data, "amount": 1000}))
        self.assertFalse(gw.momo_verify({**data, "partnerCode": "OTHER"}))
        self.assertFalse(gw.momo_verify({k: v for k, v in data.items() if k != "payType"}))

    def test_unpaid_result_codes(self) -> None:
        self.assertFalse(gw.momo_result(self.ipn(resultCode=1006)).paid)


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
            self.assertEqual([m["id"] for m in gw.enabled_methods()], ["vnpay", "momo", "payos"])
            with patch.object(config, "MOMO_SECRET_KEY", None), patch.object(config, "VNPAY_TMN_CODE", None):
                self.assertEqual([m["id"] for m in gw.enabled_methods()], ["payos"])


if __name__ == "__main__":
    unittest.main()
