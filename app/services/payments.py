"""Credit purchases: payment records, gateway notifications and crediting.

Flow: create a 'pending' transactions row → redirect the user to the gateway →
the gateway reports the result (server notification and/or signed return) →
record_payment_result() credits the user exactly once.

Gateway-specific signing lives in payment_gateways.py; this module only sees
verified results. Every notification is stored in payment_events, and its
(gateway, event_id) uniqueness makes repeated notifications harmless.
"""

import json
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.core.billing import CreditPackage


class PaymentOutcome(str, Enum):
    CREDITED = "credited"
    ALREADY_PROCESSED = "already_processed"
    NOT_FOUND = "not_found"
    AMOUNT_MISMATCH = "amount_mismatch"
    FAILED = "failed"


@dataclass(frozen=True)
class NewPayment:
    id: str
    order_code: int
    amount: int


@dataclass(frozen=True)
class GatewayResult:
    """A verified payment result reported by a gateway."""

    gateway: str
    event_id: str
    event_type: str
    # Our reference: the transaction id (hex) or, for payOS, the numeric order code.
    reference: str
    paid: bool
    amount: int
    gateway_transaction_id: str | None
    payload: dict[str, object]


def new_order_code() -> int:
    # payOS needs a unique positive integer (≤ 2^53). Millisecond time plus
    # random digits keeps it unique without a database sequence.
    return int(time.time() * 1000) % 10**12 * 1000 + secrets.randbelow(1000)


def create_payment(
    pool: ConnectionPool,
    user_id: str,
    package: CreditPackage,
    gateway: str,
) -> NewPayment:
    order_code = new_order_code()
    with pool.connection() as connection:
        row = connection.execute(
            """
            INSERT INTO transactions (user_id, amount, currency, gateway, status, metadata)
            VALUES (%s::uuid, %s, 'VND', %s, 'pending', %s)
            RETURNING id::text
            """,
            (
                user_id,
                package.price_vnd,
                gateway,
                Jsonb(
                    {
                        "kind": "credit_package",
                        "package_id": package.id,
                        "package_name": package.name,
                        "credits": package.credits,
                        "order_code": order_code,
                    }
                ),
            ),
        ).fetchone()
    return NewPayment(id=row[0], order_code=order_code, amount=package.price_vnd)


def set_checkout_reference(pool: ConnectionPool, payment_id: str, data: dict[str, object]) -> None:
    """Remember gateway data returned when the checkout was created."""
    with pool.connection() as connection:
        connection.execute(
            "UPDATE transactions SET metadata = metadata || %s WHERE id = %s::uuid",
            (Jsonb({"checkout": data}), payment_id),
        )


def mark_creation_failed(pool: ConnectionPool, payment_id: str, message: str) -> None:
    with pool.connection() as connection:
        connection.execute(
            """
            UPDATE transactions
            SET status = 'failed', metadata = metadata || %s
            WHERE id = %s::uuid AND status = 'pending'
            """,
            (Jsonb({"error": message[:500]}), payment_id),
        )


def _find_transaction_sql(gateway: str, table: str = "") -> str:
    """WHERE condition matching a gateway reference; table is an optional alias like "t."."""
    if gateway == "payos":
        return f"{table}metadata->>'order_code' = %s"
    return f"replace({table}id::text, '-', '') = %s"


def record_payment_result(pool: ConnectionPool, result: GatewayResult) -> PaymentOutcome:
    """Apply a verified gateway result. Safe to call repeatedly for the same event."""
    with pool.connection() as connection:
        event = connection.execute(
            """
            INSERT INTO payment_events (gateway, event_id, event_type, payload)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (gateway, event_id) DO NOTHING
            RETURNING id
            """,
            (result.gateway, result.event_id[:255], result.event_type, Jsonb(result.payload)),
        ).fetchone()
        if event is None:
            return PaymentOutcome.ALREADY_PROCESSED

        def finish_event(status: str, error: str | None = None, transaction_id: str | None = None) -> None:
            connection.execute(
                """
                UPDATE payment_events
                SET status = %s, error_message = %s, transaction_id = %s::uuid,
                    processed_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (status, error, transaction_id, event[0]),
            )

        transaction = connection.execute(
            f"""
            SELECT id::text, user_id::text, amount, status, metadata
            FROM transactions
            WHERE gateway = %s AND {_find_transaction_sql(result.gateway)}
            FOR UPDATE
            """,
            (result.gateway, result.reference),
        ).fetchone()
        if transaction is None:
            finish_event("ignored", "Unknown payment reference")
            return PaymentOutcome.NOT_FOUND
        transaction_id, user_id, amount, status, metadata = transaction

        if status in ("succeeded", "refunded"):
            finish_event("ignored", "Payment already completed", transaction_id)
            return PaymentOutcome.ALREADY_PROCESSED

        if not result.paid:
            if status == "pending":
                connection.execute(
                    """
                    UPDATE transactions SET status = 'failed', metadata = metadata || %s
                    WHERE id = %s::uuid
                    """,
                    (Jsonb({"failure": result.event_type}), transaction_id),
                )
            finish_event("processed", None, transaction_id)
            return PaymentOutcome.FAILED

        if Decimal(result.amount) != Decimal(amount):
            finish_event("failed", f"Amount {result.amount} does not match {amount}", transaction_id)
            return PaymentOutcome.AMOUNT_MISMATCH

        # Money was received: credit it even if the payment had been marked
        # failed or canceled earlier (e.g. a late notification).
        credits = int(metadata["credits"])
        connection.execute(
            """
            UPDATE transactions
            SET status = 'succeeded',
                gateway_transaction_id = COALESCE(%s, gateway_transaction_id)
            WHERE id = %s::uuid
            """,
            (result.gateway_transaction_id, transaction_id),
        )
        connection.execute(
            "UPDATE users SET credits_balance = credits_balance + %s WHERE id = %s::uuid",
            (credits, user_id),
        )
        connection.execute(
            """
            INSERT INTO credit_transactions (
                user_id, amount, type, description, payment_transaction_id, idempotency_key
            )
            VALUES (%s::uuid, %s, 'topup', %s, %s::uuid, %s)
            """,
            (
                user_id,
                credits,
                f"Mua gói {metadata.get('package_name', '')} qua {result.gateway}",
                transaction_id,
                f"payment:{transaction_id}",
            ),
        )
        finish_event("processed", None, transaction_id)
    return PaymentOutcome.CREDITED


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _serialize(row: tuple) -> dict[str, object]:
    metadata = row[6] if isinstance(row[6], dict) else {}
    return {
        "id": row[0],
        "amount": float(row[1]),
        "currency": row[2],
        "gateway": row[3],
        "status": row[4],
        "package_id": metadata.get("package_id"),
        "package_name": metadata.get("package_name"),
        "credits": metadata.get("credits"),
        "order_code": metadata.get("order_code"),
        "created_at": _iso(row[5]),
        "updated_at": _iso(row[7]),
    }


_COLUMNS = "id::text, amount, currency, gateway, status, created_at, metadata, updated_at"


def get_payment(pool: ConnectionPool, user_id: str, payment_id: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            f"SELECT {_COLUMNS} FROM transactions WHERE id = %s::uuid AND user_id = %s::uuid",
            (payment_id, user_id),
        ).fetchone()
    return _serialize(row) if row else None


def get_payment_by_reference(pool: ConnectionPool, gateway: str, reference: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            f"""
            SELECT {_COLUMNS}, user_id::text FROM transactions
            WHERE gateway = %s AND {_find_transaction_sql(gateway)}
            """,
            (gateway, reference),
        ).fetchone()
    if row is None:
        return None
    payment = _serialize(row)
    payment["user_id"] = row[8]
    return payment


def list_payments(pool: ConnectionPool, user_id: str, limit: int = 50) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows = connection.execute(
            f"""
            SELECT {_COLUMNS} FROM transactions
            WHERE user_id = %s::uuid
              AND (status <> 'pending' OR created_at > CURRENT_TIMESTAMP - interval '1 day')
            ORDER BY created_at DESC LIMIT %s
            """,
            (user_id, limit),
        ).fetchall()
    return [_serialize(row) for row in rows]


def credit_history(pool: ConnectionPool, user_id: str, limit: int = 100) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows = connection.execute(
            """
            SELECT id::text, amount, type, description, created_at
            FROM credit_transactions
            WHERE user_id = %s::uuid
            ORDER BY created_at DESC LIMIT %s
            """,
            (user_id, limit),
        ).fetchall()
    return [
        {"id": row[0], "amount": row[1], "type": row[2], "description": row[3], "created_at": _iso(row[4])}
        for row in rows
    ]


def receipt_details(pool: ConnectionPool, gateway: str, reference: str) -> dict[str, object] | None:
    """Data for the receipt email of a succeeded payment."""
    with pool.connection() as connection:
        row = connection.execute(
            f"""
            SELECT t.id::text, t.amount, t.gateway, t.metadata, t.updated_at,
                   u.email, COALESCE(u.full_name, '')
            FROM transactions AS t JOIN users AS u ON u.id = t.user_id
            WHERE t.gateway = %s AND {_find_transaction_sql(gateway, "t.")}
              AND t.status = 'succeeded' AND u.deleted_at IS NULL
            """,
            (gateway, reference),
        ).fetchone()
    if row is None:
        return None
    metadata = row[3] if isinstance(row[3], dict) else {}
    return {
        "payment_id": row[0],
        "amount": int(row[1]),
        "gateway": row[2],
        "package_name": metadata.get("package_name", ""),
        "credits": int(metadata.get("credits", 0)),
        "paid_at": row[4],
        "email": row[5],
        "name": row[6],
    }


def payment_reference(payment_id: str) -> str:
    """Transaction UUID without dashes, used as the reference for mock payments."""
    return payment_id.replace("-", "")


def as_payload(data: dict[str, object]) -> dict[str, object]:
    """A JSON-safe copy of gateway data for payment_events.payload."""
    return json.loads(json.dumps(data, default=str))
