import logging
import time
from typing import Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from pydantic import BaseModel

from app.core import config
from app.core.billing import CreditPackage
from app.core.dependencies import CurrentUser, DbPool, VerifiedUser
from app.core.rate_limit import RateLimiter, client_ip, enforce
from app.database.connection import get_connection_pool
from app.services import payment_gateways as gateways
from app.services import payments
from app.services import admin as admin_service
from app.services import email_templates
from app.services.mailer import send_in_background
from app.services.payments import GatewayResult, PaymentOutcome

VN_TZ = gateways.VN_TZ
GATEWAY_LABELS = {"vnpay": "VNPay", "momo": "MoMo", "payos": "payOS", "mock": "Thanh toán thử"}


router = APIRouter(tags=["payments"])
logger = logging.getLogger(__name__)
checkout_limiter = RateLimiter(limit=10, window_seconds=10 * 60)
PAYOS_RECHECK_SECONDS = 5
_payos_last_check: dict[str, float] = {}
DATABASE_UNAVAILABLE = "Không thể truy cập dữ liệu thanh toán lúc này. Vui lòng thử lại."


class CheckoutPayload(BaseModel):
    package_id: str
    method: Literal["vnpay", "momo", "payos", "mock"]


class MockPayload(BaseModel):
    paid: bool


async def _db(function, *args):
    try:
        return await anyio.to_thread.run_sync(function, *args)
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Payment database operation failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error


async def _record(pool, result: GatewayResult) -> PaymentOutcome:
    outcome = await anyio.to_thread.run_sync(payments.record_payment_result, pool, result)
    log = logger.warning if outcome in (PaymentOutcome.AMOUNT_MISMATCH, PaymentOutcome.NOT_FOUND) else logger.info
    log("Payment event %s/%s: %s", result.gateway, result.event_id, outcome.value)
    if outcome is PaymentOutcome.CREDITED:
        await _send_receipt(pool, result)
    return outcome


async def _send_receipt(pool, result: GatewayResult) -> None:
    try:
        details = await anyio.to_thread.run_sync(
            payments.receipt_details, pool, result.gateway, result.reference
        )
    except (PsycopgError, PoolTimeout):
        logger.exception("Could not load receipt details")
        return
    if details is None:
        return
    paid_at = details["paid_at"].astimezone(VN_TZ).strftime("%H:%M %d/%m/%Y")
    send_in_background(email_templates.payment_receipt(
        details["email"], details["name"], details["package_name"], details["credits"],
        details["amount"], GATEWAY_LABELS.get(details["gateway"], details["gateway"]),
        details["payment_id"], paid_at,
    ))


# --- Catalogue and checkout --------------------------------------------------------


@router.get("/api/billing/packages")
async def packages(pool: DbPool) -> dict[str, object]:
    return {
        "packages": [package for package in await _db(admin_service.list_billing_packages, pool) if package["is_active"]],
        "methods": gateways.enabled_methods(),
    }


@router.post("/api/payments", status_code=status.HTTP_201_CREATED)
async def create_checkout(
    payload: CheckoutPayload,
    request: Request,
    user: VerifiedUser,
    pool: DbPool,
) -> dict[str, str]:
    if payload.method not in {method["id"] for method in gateways.enabled_methods()}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Phương thức thanh toán này chưa được bật.")
    enforce(checkout_limiter, f"user:{user.id}", "Bạn đã tạo quá nhiều lượt thanh toán. Vui lòng thử lại sau.")
    package_data = await _db(admin_service.get_billing_package, pool, payload.package_id)
    if package_data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gói credit không tồn tại hoặc đã ngừng bán.")
    package = CreditPackage(package_data["id"], package_data["name"], package_data["credits"],
                            package_data["price_vnd"], package_data["bonus_percent"], package_data["featured"])
    payment = await _db(payments.create_payment, pool, user.id, package, payload.method)
    checkout = gateways.Checkout(payment=payment, package_name=package.name, client_ip=client_ip(request))
    try:
        payment_url, data = await gateways.create_checkout(payload.method, checkout)
    except gateways.PaymentGatewayError as error:
        logger.warning(
            "Checkout creation failed for %s: %s",
            payload.method,
            type(error).__name__,
        )
        await _db(payments.mark_creation_failed, pool, payment.id, error.detail)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, error.detail) from error
    if data:
        await _db(payments.set_checkout_reference, pool, payment.id, data)
    return {"id": payment.id, "payment_url": payment_url}


@router.get("/api/payments")
async def my_payments(user: CurrentUser, pool: DbPool) -> dict[str, object]:
    return {"items": await _db(payments.list_payments, pool, user.id)}


@router.get("/api/credits/history")
async def my_credit_history(user: CurrentUser, pool: DbPool) -> dict[str, object]:
    return {"items": await _db(payments.credit_history, pool, user.id)}


async def _reconcile_payos(pool, payment: dict[str, object]) -> None:
    """payOS return URLs are unsigned: confirm through the authenticated status API."""
    if payment["gateway"] != "payos" or payment["status"] != "pending":
        return
    key = str(payment["id"])
    now = time.monotonic()
    if now - _payos_last_check.get(key, 0) < PAYOS_RECHECK_SECONDS:
        return
    _payos_last_check[key] = now
    try:
        result = gateways.payos_status_result(await gateways.payos_status(int(payment["order_code"])))
    except gateways.PaymentGatewayError as error:
        logger.warning("payOS status check failed: %s", type(error).__name__)
        return
    if result is not None:
        await _record(pool, result)


@router.get("/api/payments/{payment_id}")
async def payment_detail(payment_id: UUID, user: CurrentUser, pool: DbPool) -> dict[str, object]:
    payment = await _db(payments.get_payment, pool, user.id, str(payment_id))
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy giao dịch này.")
    if payment["gateway"] == "payos" and payment["status"] == "pending":
        try:
            await _reconcile_payos(pool, payment)
        except (PsycopgError, PoolTimeout):
            logger.exception("payOS reconciliation failed")
        payment = await _db(payments.get_payment, pool, user.id, str(payment_id))
    return payment


@router.post("/api/payments/{payment_id}/mock")
async def complete_mock_payment(
    payment_id: UUID,
    payload: MockPayload,
    user: CurrentUser,
    pool: DbPool,
) -> dict[str, object]:
    if not config.PAYMENT_MOCK_ENABLED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy giao dịch này.")
    payment = await _db(payments.get_payment, pool, user.id, str(payment_id))
    if payment is None or payment["gateway"] != "mock":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy giao dịch này.")
    reference = payments.payment_reference(str(payment_id))
    await _record(
        pool,
        GatewayResult(
            gateway="mock",
            event_id=f"{reference}:{'paid' if payload.paid else 'canceled'}",
            event_type="mock.paid" if payload.paid else "mock.canceled",
            reference=reference,
            paid=payload.paid,
            amount=int(payment["amount"]),
            gateway_transaction_id=f"MOCK-{reference[:12]}" if payload.paid else None,
            payload={"mock": True, "paid": payload.paid},
        ),
    )
    return await _db(payments.get_payment, pool, user.id, str(payment_id))


# --- Returning from the gateway ------------------------------------------------------


def _result_page(payment_id: str | None) -> RedirectResponse:
    target = f"/payments/{payment_id}" if payment_id else "/billing?payment=unknown"
    return RedirectResponse(f"{config.PUBLIC_BASE_URL}{target}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/api/payments/return/{gateway}", include_in_schema=False)
async def gateway_return(gateway: Literal["vnpay", "momo", "payos"], request: Request) -> RedirectResponse:
    """Where the gateway sends the user back. Only finds the payment to show;
    the order itself is updated by the server notification (or, for payOS, by
    the status API when the result page loads)."""
    params = dict(request.query_params)
    pool = get_connection_pool(request)
    if pool is None:
        return _result_page(None)
    if gateway == "vnpay":
        reference = params.get("vnp_TxnRef") if gateways.vnpay_verify(params) else None
    elif gateway == "momo":
        reference = params.get("orderId") if gateways.momo_verify(params) else None
    else:
        reference = params.get("orderCode")  # unsigned; only used to find the page
    if not reference:
        return _result_page(None)
    try:
        payment = await anyio.to_thread.run_sync(
            payments.get_payment_by_reference, pool, gateway, reference
        )
    except (PsycopgError, PoolTimeout):
        logger.exception("Could not look up a returning payment")
        payment = None
    return _result_page(str(payment["id"]) if payment else None)


# --- Server-to-server notifications ------------------------------------------------


@router.get("/api/payments/ipn/vnpay", include_in_schema=False)
async def vnpay_ipn(request: Request) -> JSONResponse:
    params = dict(request.query_params)
    if not gateways.vnpay_verify(params):
        return JSONResponse({"RspCode": "97", "Message": "Invalid signature"})
    pool = get_connection_pool(request)
    try:
        outcome = await _record(pool, gateways.vnpay_result(params))
    except Exception:
        logger.exception("VNPay IPN processing failed")
        return JSONResponse({"RspCode": "99", "Message": "Unknown error"})
    replies = {
        PaymentOutcome.NOT_FOUND: ("01", "Order not found"),
        PaymentOutcome.ALREADY_PROCESSED: ("02", "Order already confirmed"),
        PaymentOutcome.AMOUNT_MISMATCH: ("04", "Invalid amount"),
    }
    code, message = replies.get(outcome, ("00", "Confirm Success"))
    return JSONResponse({"RspCode": code, "Message": message})


@router.post("/api/payments/ipn/momo", include_in_schema=False)
async def momo_ipn(request: Request) -> Response:
    try:
        data = await request.json()
    except ValueError:
        return Response(status_code=status.HTTP_400_BAD_REQUEST)
    if not isinstance(data, dict) or not gateways.momo_verify(data):
        return Response(status_code=status.HTTP_400_BAD_REQUEST)
    try:
        await _record(get_connection_pool(request), gateways.momo_result(data))
    except Exception:
        logger.exception("MoMo IPN processing failed")
        return Response(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)  # MoMo retries
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/api/payments/webhook/payos", include_in_schema=False)
async def payos_webhook(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except ValueError:
        logger.warning("Rejected payOS webhook: request body is not valid JSON")
        return JSONResponse({"success": False}, status_code=status.HTTP_400_BAD_REQUEST)
    if not isinstance(body, dict):
        logger.warning("Rejected payOS webhook: JSON body is not an object")
        return JSONResponse({"success": False}, status_code=status.HTTP_400_BAD_REQUEST)
    if not gateways.payos_verify_webhook(body):
        data = body.get("data")
        data_keys = sorted(data) if isinstance(data, dict) else []
        logger.warning(
            "Rejected payOS webhook: signature mismatch or PAYOS_CHECKSUM_KEY is missing "
            "(top-level fields=%s, data fields=%s, signature_present=%s, checksum_configured=%s)",
            sorted(body), data_keys, bool(body.get("signature")), bool(config.PAYOS_CHECKSUM_KEY),
        )
        return JSONResponse(
            {"success": False, "message": "Invalid webhook signature or checksum key."},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    try:
        # Unknown orders (including payOS's test webhook) are acknowledged.
        await _record(get_connection_pool(request), gateways.payos_webhook_result(body))
    except Exception:
        logger.exception("payOS webhook processing failed")
        return JSONResponse({"success": False}, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
    return JSONResponse({"success": True})
