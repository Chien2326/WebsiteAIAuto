"""Administration queries: statistics, user management, contact messages, payments."""

from datetime import datetime

from psycopg_pool import ConnectionPool


ADMIN_ROLE_ID = "00000000-0000-0000-0000-000000000002"
USER_ROLE_ID = "00000000-0000-0000-0000-000000000001"
MAX_CREDIT_ADJUSTMENT = 100_000


class AdminError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def summary(pool: ConnectionPool) -> dict[str, object]:
    with pool.connection() as connection:
        users = connection.execute(
            """
            SELECT count(*),
                   count(*) FILTER (WHERE created_at > CURRENT_TIMESTAMP - interval '7 days'),
                   count(*) FILTER (WHERE NOT is_active)
            FROM users WHERE deleted_at IS NULL
            """
        ).fetchone()
        by_type = connection.execute(
            """
            SELECT type,
                   count(*) FILTER (WHERE status = 'completed'),
                   count(*) FILTER (WHERE status = 'failed'),
                   COALESCE(sum(cost_credits) FILTER (WHERE status = 'completed'), 0)
            FROM ai_generations
            WHERE created_at > CURRENT_TIMESTAMP - interval '30 days'
            GROUP BY type
            """
        ).fetchall()
        daily = connection.execute(
            """
            SELECT to_char(day, 'YYYY-MM-DD'), COALESCE(count(g.id), 0)
            FROM generate_series(
                date_trunc('day', now() AT TIME ZONE 'Asia/Ho_Chi_Minh') - interval '13 days',
                date_trunc('day', now() AT TIME ZONE 'Asia/Ho_Chi_Minh'),
                interval '1 day'
            ) AS day
            LEFT JOIN ai_generations AS g
              ON date_trunc('day', g.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh') = day
             AND g.status = 'completed'
            GROUP BY day ORDER BY day
            """
        ).fetchall()
        payments = connection.execute(
            """
            SELECT COALESCE(sum(amount) FILTER (
                       WHERE status = 'succeeded'
                         AND updated_at > CURRENT_TIMESTAMP - interval '30 days'), 0),
                   count(*) FILTER (WHERE status = 'succeeded'
                         AND updated_at > CURRENT_TIMESTAMP - interval '30 days'),
                   count(*) FILTER (WHERE status = 'pending')
            FROM transactions
            """
        ).fetchone()
        open_contacts = connection.execute(
            "SELECT count(*) FROM contact_messages WHERE handled_at IS NULL"
        ).fetchone()[0]
    return {
        "users": {"total": users[0], "new_7d": users[1], "locked": users[2]},
        "generations_30d": {
            row[0]: {"completed": row[1], "failed": row[2], "credits": row[3]} for row in by_type
        },
        "daily_generations": [{"day": row[0], "count": row[1]} for row in daily],
        "revenue_30d": float(payments[0]),
        "payments_30d": payments[1],
        "pending_payments": payments[2],
        "open_contacts": open_contacts,
    }


def list_users(
    pool: ConnectionPool, query: str, limit: int, offset: int
) -> tuple[list[dict[str, object]], int]:
    pattern = f"%{query.strip()}%" if query.strip() else "%"
    with pool.connection() as connection:
        total = connection.execute(
            """
            SELECT count(*) FROM users
            WHERE deleted_at IS NULL AND (email ILIKE %s OR COALESCE(full_name, '') ILIKE %s)
            """,
            (pattern, pattern),
        ).fetchone()[0]
        rows = connection.execute(
            """
            SELECT u.id::text, u.email, u.full_name, r.code, u.is_active, u.credits_balance,
                   u.created_at, u.last_login_at,
                   (SELECT count(*) FROM ai_generations g
                    WHERE g.user_id = u.id AND g.status = 'completed')
            FROM users AS u
            JOIN roles AS r ON r.id = u.role_id
            WHERE u.deleted_at IS NULL
              AND (u.email ILIKE %s OR COALESCE(u.full_name, '') ILIKE %s)
            ORDER BY u.created_at DESC
            LIMIT %s OFFSET %s
            """,
            (pattern, pattern, limit, offset),
        ).fetchall()
    return [
        {
            "id": row[0],
            "email": row[1],
            "full_name": row[2] or "",
            "role": row[3],
            "is_active": row[4],
            "credits_balance": row[5],
            "created_at": _iso(row[6]),
            "last_login_at": _iso(row[7]),
            "generation_count": row[8],
        }
        for row in rows
    ], total


def update_user(
    pool: ConnectionPool,
    admin_id: str,
    user_id: str,
    is_active: bool | None,
    role: str | None,
) -> None:
    if user_id == admin_id and (is_active is False or role == "user"):
        raise AdminError(400, "Bạn không thể khóa hoặc hạ quyền chính tài khoản của mình.")
    with pool.connection() as connection:
        row = connection.execute(
            """
            UPDATE users
            SET is_active = COALESCE(%s, is_active),
                role_id = COALESCE(%s::uuid, role_id)
            WHERE id = %s::uuid AND deleted_at IS NULL
            RETURNING id
            """,
            (
                is_active,
                None if role is None else (ADMIN_ROLE_ID if role == "admin" else USER_ROLE_ID),
                user_id,
            ),
        ).fetchone()
    if row is None:
        raise AdminError(404, "Không tìm thấy người dùng này.")


def adjust_credits(
    pool: ConnectionPool,
    admin_id: str,
    user_id: str,
    amount: int,
    reason: str,
) -> int:
    if amount == 0 or abs(amount) > MAX_CREDIT_ADJUSTMENT:
        raise AdminError(400, f"Số credit điều chỉnh phải khác 0 và không quá {MAX_CREDIT_ADJUSTMENT}.")
    with pool.connection() as connection:
        row = connection.execute(
            """
            UPDATE users SET credits_balance = credits_balance + %s
            WHERE id = %s::uuid AND deleted_at IS NULL AND credits_balance + %s >= 0
            RETURNING credits_balance
            """,
            (amount, user_id, amount),
        ).fetchone()
        if row is None:
            exists = connection.execute(
                "SELECT 1 FROM users WHERE id = %s::uuid AND deleted_at IS NULL", (user_id,)
            ).fetchone()
            if exists is None:
                raise AdminError(404, "Không tìm thấy người dùng này.")
            raise AdminError(400, "Số dư credit không thể âm.")
        connection.execute(
            """
            INSERT INTO credit_transactions (user_id, amount, type, description)
            VALUES (%s::uuid, %s, 'adjustment', %s)
            """,
            (user_id, amount, f"Admin {admin_id}: {reason}"[:1000]),
        )
    return row[0]


def list_contacts(pool: ConnectionPool, handled: bool, limit: int) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows = connection.execute(
            f"""
            SELECT id, name, email, subject, message, created_at, handled_at
            FROM contact_messages
            WHERE handled_at IS {"NOT NULL" if handled else "NULL"}
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "id": row[0],
            "name": row[1],
            "email": row[2],
            "subject": row[3],
            "message": row[4],
            "created_at": _iso(row[5]),
            "handled_at": _iso(row[6]),
        }
        for row in rows
    ]


def set_contact_handled(pool: ConnectionPool, contact_id: int, handled: bool) -> None:
    with pool.connection() as connection:
        row = connection.execute(
            """
            UPDATE contact_messages
            SET handled_at = CASE WHEN %s THEN CURRENT_TIMESTAMP ELSE NULL END
            WHERE id = %s RETURNING id
            """,
            (handled, contact_id),
        ).fetchone()
    if row is None:
        raise AdminError(404, "Không tìm thấy tin nhắn này.")


def list_payments(pool: ConnectionPool, status: str | None, limit: int) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows = connection.execute(
            """
            SELECT t.id::text, u.email, t.amount, t.currency, t.gateway, t.status,
                   t.gateway_transaction_id, t.metadata, t.created_at, t.updated_at
            FROM transactions AS t
            JOIN users AS u ON u.id = t.user_id
            WHERE %s::text IS NULL OR t.status = %s
            ORDER BY t.created_at DESC
            LIMIT %s
            """,
            (status, status, limit),
        ).fetchall()
    return [
        {
            "id": row[0],
            "email": row[1],
            "amount": float(row[2]),
            "currency": row[3],
            "gateway": row[4],
            "status": row[5],
            "gateway_transaction_id": row[6],
            "package": (row[7] or {}).get("package_name"),
            "credits": (row[7] or {}).get("credits"),
            "created_at": _iso(row[8]),
            "updated_at": _iso(row[9]),
        }
        for row in rows
    ]
