"""Signing, checkout creation and notification verification for each gateway.

Protocol notes (checked against official docs/SDKs):
- VNPay 2.1.0: HMAC-SHA512 over the sorted, quote_plus-encoded query string.
  Only the IPN may update an order; the signed return URL is for display.
  Paid only when vnp_ResponseCode == "00" AND vnp_TransactionStatus == "00".
- MoMo v2 captureWallet: HMAC-SHA256 over fixed "key=value&..." raw strings
  (values not encoded). IPN expects HTTP 204. The IPN field list comes from
  MoMo's official sample code; confirm it in the MoMo sandbox before launch.
- payOS: HMAC-SHA256; webhook data is signed per the official SDK rules
  (sorted keys, None -> "", lists as compact JSON). Return URL params are NOT
  signed, so the status is always re-checked through the payOS API.
"""

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus
from uuid import uuid4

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
    if config.VNPAY_TMN_CODE and config.VNPAY_HASH_SECRET:
        methods.append({"id": "vnpay", "name": "VNPay", "detail": "Thẻ ATM, QR ngân hàng, thẻ quốc tế"})
    if config.MOMO_PARTNER_CODE and config.MOMO_ACCESS_KEY and config.MOMO_SECRET_KEY:
        methods.append({"id": "momo", "name": "Ví MoMo", "detail": "Thanh toán bằng ứng dụng MoMo"})
    if config.PAYOS_CLIENT_ID and config.PAYOS_API_KEY and config.PAYOS_CHECKSUM_KEY:
        methods.append({"id": "payos", "name": "Chuyển khoản QR", "detail": "Quét VietQR qua payOS"})
    if config.PAYMENT_MOCK_ENABLED:
        methods.append({"id": "mock", "name": "Thanh toán thử", "detail": "Chỉ dùng khi phát triển, không trừ tiền"})
    return methods


# --- VNPay ---------------------------------------------------------------------------


def vnpay_query(params: dict[str, object]) -> str:
    """Sorted, encoded query string; it is both what is signed and what is sent."""
    return "&".join(
        f"{quote_plus(key)}={quote_plus(str(value))}"
        for key, value in sorted(params.items())
        if value is not None and str(value) != ""
    )


def vnpay_sign(params: dict[str, object]) -> str:
    return _hmac(hashlib.sha512, config.VNPAY_HASH_SECRET or "", vnpay_query(params))


def vnpay_payment_url(checkout: Checkout, now: datetime | None = None) -> str:
    now = (now or datetime.now(VN_TZ)).astimezone(VN_TZ)
    params = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": config.VNPAY_TMN_CODE,
        "vnp_Amount": checkout.payment.amount * 100,
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": checkout.reference,
        # Unaccented, no special characters (VNPay requirement).
        "vnp_OrderInfo": f"Mua goi credit WebAiAuto {checkout.payment.order_code}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": return_url("vnpay"),
        "vnp_IpAddr": checkout.client_ip,
        "vnp_CreateDate": now.strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": (now + timedelta(minutes=15)).strftime("%Y%m%d%H%M%S"),
    }
    query = vnpay_query(params)
    signature = _hmac(hashlib.sha512, config.VNPAY_HASH_SECRET or "", query)
    return f"{config.VNPAY_PAYMENT_URL}?{query}&vnp_SecureHash={signature}"


def vnpay_verify(params: dict[str, str]) -> bool:
    if not config.VNPAY_HASH_SECRET:
        return False
    data = {key: value for key, value in params.items() if key.startswith("vnp_")}
    received = data.pop("vnp_SecureHash", None)
    data.pop("vnp_SecureHashType", None)
    return _same(vnpay_sign(data), received)


def vnpay_result(params: dict[str, str]) -> GatewayResult:
    """Interpret already-verified VNPay parameters."""
    raw_amount = int(params.get("vnp_Amount", "0"))
    paid = params.get("vnp_ResponseCode") == "00" and params.get("vnp_TransactionStatus") == "00"
    transaction_no = params.get("vnp_TransactionNo") or None
    return GatewayResult(
        gateway="vnpay",
        event_id=":".join(
            str(params.get(key, ""))
            for key in ("vnp_TxnRef", "vnp_TransactionNo", "vnp_ResponseCode", "vnp_TransactionStatus")
        ),
        event_type="ipn.paid" if paid else f"ipn.{params.get('vnp_ResponseCode', 'unknown')}",
        reference=params.get("vnp_TxnRef", ""),
        paid=paid,
        amount=raw_amount // 100 if raw_amount % 100 == 0 else -1,
        gateway_transaction_id=transaction_no if paid else None,
        payload=as_payload({k: v for k, v in params.items() if k != "vnp_SecureHash"}),
    )


# --- MoMo ----------------------------------------------------------------------------

MOMO_CREATE_FIELDS = (
    "accessKey", "amount", "extraData", "ipnUrl", "orderId", "orderInfo",
    "partnerCode", "redirectUrl", "requestId", "requestType",
)
MOMO_RESULT_FIELDS = (
    "accessKey", "amount", "extraData", "message", "orderId", "orderInfo", "orderType",
    "partnerCode", "payType", "requestId", "responseTime", "resultCode", "transId",
)


def momo_sign(values: dict[str, object], fields: tuple[str, ...]) -> str:
    raw = "&".join(f"{field}={values.get(field, '')}" for field in fields)
    return _hmac(hashlib.sha256, config.MOMO_SECRET_KEY or "", raw)


async def momo_create(checkout: Checkout) -> tuple[str, dict[str, object]]:
    body: dict[str, object] = {
        "partnerCode": config.MOMO_PARTNER_CODE,
        "accessKey": config.MOMO_ACCESS_KEY,
        "requestId": str(uuid4()),
        "amount": checkout.payment.amount,
        "orderId": checkout.reference,
        "orderInfo": f"WebAiAuto - {checkout.package_name}",
        "redirectUrl": return_url("momo"),
        "ipnUrl": f"{config.PUBLIC_BASE_URL}/api/payments/ipn/momo",
        "extraData": "",
        "requestType": "captureWallet",
    }
    body["signature"] = momo_sign(body, MOMO_CREATE_FIELDS)
    del body["accessKey"]  # signed, but not sent
    body["lang"] = "vi"
    try:
        async with _client() as client:
            response = await client.post(config.MOMO_ENDPOINT, json=body)
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise PaymentGatewayError("Không thể kết nối MoMo. Vui lòng thử lại.") from error
    if data.get("resultCode") != 0 or not data.get("payUrl"):
        raise PaymentGatewayError(f"MoMo từ chối tạo thanh toán: {str(data.get('message', ''))[:200]}")
    return data["payUrl"], {"requestId": body["requestId"]}


def momo_verify(data: dict[str, object]) -> bool:
    if not config.MOMO_SECRET_KEY or data.get("partnerCode") != config.MOMO_PARTNER_CODE:
        return False
    values = {**data, "accessKey": config.MOMO_ACCESS_KEY}
    if any(field not in values for field in MOMO_RESULT_FIELDS):
        return False
    return _same(momo_sign(values, MOMO_RESULT_FIELDS), data.get("signature"))


def momo_result(data: dict[str, object]) -> GatewayResult:
    result_code = str(data.get("resultCode", ""))
    paid = result_code == "0"
    trans_id = str(data.get("transId", "")) or None
    return GatewayResult(
        gateway="momo",
        event_id=f"{data.get('orderId')}:{trans_id}:{result_code}",
        event_type="ipn.paid" if paid else f"ipn.{result_code}",
        reference=str(data.get("orderId", "")),
        paid=paid,
        amount=int(data.get("amount", 0)),
        gateway_transaction_id=trans_id if paid else None,
        payload=as_payload({k: v for k, v in data.items() if k != "signature"}),
    )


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
    if gateway == "vnpay":
        return vnpay_payment_url(checkout), {}
    if gateway == "momo":
        return await momo_create(checkout)
    if gateway == "payos":
        return await payos_create(checkout)
    if gateway == "mock":
        return f"/payments/mock/{checkout.payment.id}", {}
    raise PaymentGatewayError("Phương thức thanh toán không được hỗ trợ.")
