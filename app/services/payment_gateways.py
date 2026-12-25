"""Signing, checkout creation and notification verification for payOS.

Protocol notes (checked against official docs/SDKs):
- payOS: HMAC-SHA256; webhook data is signed per the official SDK rules
  (sorted keys, None -> "", lists as compact JSON). Return URL params are NOT
  signed, so the status is always re-checked through the payOS API.
"""

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx

from app.core import config
from app.services.payments import GatewayResult, NewPayment, as_payload, payment_reference


VN_TZ = timezone(timedelta(hours=7))
HTTP_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
# Tests replace this with httpx.MockTransport.
transport: httpx.AsyncBaseTransport | None = None


class PaymentGatewayError(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True)
class Checkout:
    payment: NewPayment
    package_name: str
    client_ip: str

    @property
    def reference(self) -> str:
        return payment_reference(self.payment.id)


def _hmac(algorithm, key: str, message: str) -> str:
    return hmac.new(key.encode("utf-8"), message.encode("utf-8"), algorithm).hexdigest()


def _same(expected: str, received: object) -> bool:
    return isinstance(received, str) and hmac.compare_digest(expected.lower(), received.lower())


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT, transport=transport)


def return_url(gateway: str) -> str:
    return f"{config.PUBLIC_BASE_URL}/api/payments/return/{gateway}"


def enabled_methods() -> list[dict[str, str]]:
    methods = []
    if config.PAYMENT_MOCK_ENABLED:
        methods.append({"id": "mock", "name": "Thanh toán thử", "detail": "Chỉ dùng trong môi trường phát triển"})
    if config.PAYOS_CLIENT_ID and config.PAYOS_API_KEY and config.PAYOS_CHECKSUM_KEY:
        methods.append({"id": "payos", "name": "Chuyển khoản QR", "detail": "Quét VietQR qua payOS"})
    return methods


# --- payOS ---------------------------------------------------------------------------


def payos_sign_create(amount: int, cancel_url: str, description: str, order_code: int, return_to: str) -> str:
    raw = (
        f"amount={amount}&cancelUrl={cancel_url}&description={description}"
        f"&orderCode={order_code}&returnUrl={return_to}"
    )
    return _hmac(hashlib.sha256, config.PAYOS_CHECKSUM_KEY or "", raw)


def _payos_value(value: object) -> str:
    if value is None or value in ("null", "undefined"):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        normalized = [
            {key: item[key] for key in sorted(item)} if isinstance(item, dict) else item
            for item in value
        ]
        return json.dumps(normalized, separators=(",", ":"), ensure_ascii=False)
    return str(value)


def payos_sign_data(data: dict[str, object]) -> str:
    raw = "&".join(f"{key}={_payos_value(data[key])}" for key in sorted(data))
    return _hmac(hashlib.sha256, config.PAYOS_CHECKSUM_KEY or "", raw)


def _payos_headers() -> dict[str, str]:
    return {"x-client-id": config.PAYOS_CLIENT_ID or "", "x-api-key": config.PAYOS_API_KEY or ""}


async def payos_create(checkout: Checkout) -> tuple[str, dict[str, object]]:
    order_code = checkout.payment.order_code
    # Max 9 characters for bank accounts not linked through payOS.
    description = f"WA{order_code % 10**7}"
    back = return_url("payos")
    body = {
        "orderCode": order_code,
        "amount": checkout.payment.amount,
        "description": description,
        "returnUrl": back,
        "cancelUrl": back,
        "expiredAt": int((datetime.now(timezone.utc) + timedelta(minutes=30)).timestamp()),
        "items": [{"name": checkout.package_name, "quantity": 1, "price": checkout.payment.amount}],
        "signature": payos_sign_create(checkout.payment.amount, back, description, order_code, back),
    }
    try:
        async with _client() as client:
            response = await client.post(
                f"{config.PAYOS_API_URL}/v2/payment-requests", json=body, headers=_payos_headers()
            )
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise PaymentGatewayError("Không thể kết nối payOS. Vui lòng thử lại.") from error
    checkout_url = (data.get("data") or {}).get("checkoutUrl")
    if data.get("code") != "00" or not checkout_url:
        raise PaymentGatewayError(f"payOS từ chối tạo thanh toán: {str(data.get('desc', ''))[:200]}")
    return checkout_url, {"paymentLinkId": data["data"].get("paymentLinkId")}


async def payos_status(order_code: int) -> dict[str, object]:
    try:
        async with _client() as client:
            response = await client.get(
                f"{config.PAYOS_API_URL}/v2/payment-requests/{order_code}", headers=_payos_headers()
            )
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise PaymentGatewayError("Không thể kiểm tra trạng thái với payOS.") from error
    if data.get("code") != "00" or not isinstance(data.get("data"), dict):
        raise PaymentGatewayError("payOS không trả về trạng thái thanh toán.")
    return data["data"]


def payos_status_result(data: dict[str, object]) -> GatewayResult | None:
    """A result from the authenticated status API, or None while still open."""
    status = str(data.get("status", ""))
    if status in ("PENDING", "PROCESSING", "UNDERPAID"):
        return None
    paid = status == "PAID"
    return GatewayResult(
        gateway="payos",
        event_id=f"{data.get('orderCode')}:status:{status}",
        event_type=f"status.{status.lower()}",
        reference=str(data.get("orderCode", "")),
        paid=paid,
        amount=int(data.get("amountPaid") or 0) if paid else int(data.get("amount") or 0),
        gateway_transaction_id=str(data.get("id")) if paid and data.get("id") else None,
        payload=as_payload(data),
    )


def payos_verify_webhook(body: dict[str, object]) -> bool:
    data = body.get("data")
    if not config.PAYOS_CHECKSUM_KEY or not isinstance(data, dict):
        return False
    return _same(payos_sign_data(data), body.get("signature"))


def payos_webhook_result(body: dict[str, object]) -> GatewayResult:
    data = body["data"]
    paid = data.get("code") == "00" and body.get("code") == "00"
    reference = str(data.get("reference") or data.get("paymentLinkId") or "")
    return GatewayResult(
        gateway="payos",
        event_id=f"{data.get('orderCode')}:webhook:{reference}:{data.get('code')}",
        event_type="webhook.paid" if paid else f"webhook.{data.get('code')}",
        reference=str(data.get("orderCode", "")),
        paid=paid,
        amount=int(data.get("amount") or 0),
        gateway_transaction_id=reference or None,
        payload=as_payload(body),
    )


# --- Dispatch ------------------------------------------------------------------------


async def create_checkout(gateway: str, checkout: Checkout) -> tuple[str, dict[str, object]]:
    """Return (URL to send the user to, data to keep on the payment)."""
    if gateway == "payos":
        return await payos_create(checkout)
    if gateway == "mock":
        return f"/payments/mock/{checkout.payment.id}", {}
    raise PaymentGatewayError("Phương thức thanh toán không được hỗ trợ.")
