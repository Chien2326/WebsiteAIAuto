"""Administration queries: statistics, user management, contact messages, payments."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from psycopg_pool import ConnectionPool

from app.core.security import verify_stored_password
from app.services.generations import public_generation_error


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


def summary(pool: ConnectionPool, from_date: date | None = None, to_date: date | None = None) -> dict[str, object]:
    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    to_date = to_date or today
    from_date = from_date or (to_date - timedelta(days=29))
    days_count = (to_date - from_date).days + 1
    if from_date > to_date or days_count > 366:
        raise AdminError(422, "Khoảng ngày không hợp lệ (tối đa 366 ngày).")
    previous_to = from_date - timedelta(days=1)
    previous_from = previous_to - timedelta(days=days_count - 1)
    local_tz = ZoneInfo("Asia/Ho_Chi_Minh")
    start_ts = datetime.combine(from_date, datetime.min.time(), local_tz).astimezone(timezone.utc)
    end_ts = datetime.combine(to_date + timedelta(days=1), datetime.min.time(), local_tz).astimezone(timezone.utc)
    previous_start_ts = datetime.combine(previous_from, datetime.min.time(), local_tz).astimezone(timezone.utc)
    with pool.connection() as connection:
        users = connection.execute(
            """
            SELECT count(*),
                   count(*) FILTER (WHERE created_at >= %s AND created_at < %s),
                   count(*) FILTER (WHERE NOT is_active)
            FROM users WHERE deleted_at IS NULL
            """, (start_ts, end_ts)
        ).fetchone()
        by_type = connection.execute(
            """
            SELECT type,
                   count(*) FILTER (WHERE status = 'completed' AND created_at >= %s),
                   count(*) FILTER (WHERE status = 'failed' AND created_at >= %s),
                   count(*) FILTER (WHERE status IN ('completed', 'failed') AND created_at >= %s),
                   COALESCE(sum(cost_credits) FILTER (WHERE status = 'completed' AND created_at >= %s), 0),
                   count(*) FILTER (WHERE status = 'completed' AND created_at >= %s AND created_at < %s)
            FROM ai_generations
            WHERE created_at >= %s AND created_at < %s
            GROUP BY type
            """, (start_ts, start_ts, start_ts, start_ts, previous_start_ts, start_ts, previous_start_ts, end_ts)
        ).fetchall()
        error_reasons = connection.execute(
            """
            SELECT COALESCE(error_code, 'UNKNOWN'), count(*)
            FROM ai_generations
            WHERE status = 'failed'
              AND created_at >= %s AND created_at < %s
            GROUP BY COALESCE(error_code, 'UNKNOWN')
            ORDER BY count(*) DESC, COALESCE(error_code, 'UNKNOWN')
            LIMIT 5
            """, (start_ts, end_ts)
        ).fetchall()
        daily = connection.execute(
            """
            SELECT to_char(day, 'YYYY-MM-DD'),
                   count(g.id) FILTER (WHERE g.status = 'completed'),
                   count(g.id) FILTER (WHERE g.status = 'completed' AND g.type = 'image'),
                   count(g.id) FILTER (WHERE g.status = 'completed' AND g.type = 'video'),
                   count(g.id) FILTER (WHERE g.status = 'completed' AND g.type = 'website')
            FROM generate_series(
                %s::date,
                %s::date,
                interval '1 day'
            ) AS day
            LEFT JOIN ai_generations AS g
              ON g.created_at >= day AT TIME ZONE 'Asia/Ho_Chi_Minh'
             AND g.created_at < (day + interval '1 day') AT TIME ZONE 'Asia/Ho_Chi_Minh'
            GROUP BY day ORDER BY day
            """, (from_date, to_date)
        ).fetchall()
        revenue_daily = connection.execute(
            """
            SELECT to_char(day, 'YYYY-MM-DD'), COALESCE(sum(t.amount), 0)
            FROM generate_series(
                %s::date,
                %s::date, interval '1 day'
            ) AS day
            LEFT JOIN transactions t
              ON t.updated_at >= day AT TIME ZONE 'Asia/Ho_Chi_Minh'
             AND t.updated_at < (day + interval '1 day') AT TIME ZONE 'Asia/Ho_Chi_Minh'
             AND t.status = 'succeeded'
             AND t.gateway <> 'mock'
            GROUP BY day ORDER BY day
            """, (from_date, to_date)
        ).fetchall()
        performance = connection.execute(
            """
            SELECT count(*) FILTER (WHERE status = 'completed'),
                   count(*) FILTER (WHERE status = 'failed'),
                   count(*) FILTER (WHERE status IN ('completed', 'failed')),
                   COALESCE(avg(EXTRACT(EPOCH FROM (completed_at - started_at)))
                       FILTER (WHERE status = 'completed' AND started_at IS NOT NULL), 0)
            FROM ai_generations
            WHERE created_at >= %s AND created_at < %s
            """, (start_ts, end_ts)
        ).fetchone()
        payments = connection.execute(
            """
            SELECT COALESCE(sum(amount) FILTER (
                       WHERE status = 'succeeded'
                         AND gateway <> 'mock'
                         AND updated_at >= %s AND updated_at < %s), 0),
                   count(*) FILTER (WHERE status = 'succeeded'
                         AND gateway <> 'mock'
                         AND updated_at >= %s AND updated_at < %s),
                   count(*) FILTER (WHERE status = 'pending' AND gateway <> 'mock')
                   , COALESCE(sum(amount) FILTER (WHERE status = 'succeeded' AND gateway <> 'mock' AND updated_at >= %s AND updated_at < %s), 0)
                   , count(*) FILTER (WHERE status = 'succeeded' AND gateway <> 'mock' AND updated_at >= %s AND updated_at < %s)
            FROM transactions
            """, (start_ts, end_ts, start_ts, end_ts, previous_start_ts, start_ts, previous_start_ts, start_ts)
        ).fetchone()
        open_contacts = connection.execute(
            "SELECT count(*) FROM contact_messages WHERE handled_at IS NULL"
        ).fetchone()[0]
    generations = {
        row[0]: {"completed": row[1], "failed": row[2], "total": row[3], "credits": row[4], "previous_completed": row[5] if len(row) > 5 else 0} for row in by_type
    }
    return {
        "users": {"total": users[0], "new_in_range": users[1], "locked": users[2]},
        "from": from_date.isoformat(), "to": to_date.isoformat(),
        "previous_from": previous_from.isoformat(), "previous_to": previous_to.isoformat(),
        "days": days_count,
        "generations": generations,
        "error_reasons": [{"code": row[0], "count": row[1]} for row in error_reasons],
        "daily_generations": [
            {"day": row[0], "count": row[1], "image": row[2], "video": row[3], "website": row[4]}
            for row in daily
        ],
        "revenue_daily": [{"day": row[0], "amount": float(row[1])} for row in revenue_daily],
        "performance": {
            "completed": performance[0], "failed": performance[1], "total": performance[2],
            "success_rate": round(performance[0] * 100 / performance[2], 1) if performance[2] else 0,
            "avg_processing_seconds": round(float(performance[3]), 1),
        },
        "revenue": float(payments[0]),
        "payments": payments[1],
        "previous_revenue": float(payments[3]) if len(payments) > 3 else 0,
        "previous_payments": payments[4] if len(payments) > 4 else 0,
        "pending_payments": payments[2],
        "open_contacts": open_contacts,
    }


def list_users(
    pool: ConnectionPool,
    query: str,
    limit: int,
    offset: int,
    role: str | None = None,
    status: str | None = None,
    never_login: bool = False,
    sort: str = "created_at",
) -> tuple[list[dict[str, object]], int]:
    pattern = f"%{query.strip()}%" if query.strip() else "%"
    conditions = [
        "u.deleted_at IS NULL",
        "(u.email ILIKE %s OR COALESCE(u.full_name, '') ILIKE %s)",
    ]
    params: list[object] = [pattern, pattern]
    if role:
        conditions.append("r.code = %s")
        params.append(role)
    if status:
        conditions.append("u.status = %s")
        params.append(status)
    if never_login:
        conditions.append("u.last_login_at IS NULL")
    where = " AND ".join(conditions)
    order_by = {
        "created_at": "u.created_at DESC",
        "credits": "u.credits_balance DESC",
        "last_login": "u.last_login_at DESC NULLS LAST",
    }.get(sort, "u.created_at DESC")

    with pool.connection() as connection:
        total = connection.execute(
            f"""
            SELECT count(*)
            FROM users AS u
            JOIN roles AS r ON r.id = u.role_id
            WHERE {where}
            """,
            tuple(params),
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT u.id::text, u.email, u.full_name, r.code, u.is_active, u.credits_balance,
                   u.created_at, u.last_login_at,
                   (SELECT count(*) FROM ai_generations g
                    WHERE g.user_id = u.id AND g.status = 'completed')
            FROM users AS u
            JOIN roles AS r ON r.id = u.role_id
            WHERE {where}
            ORDER BY {order_by}
            LIMIT %s OFFSET %s
            """,
            tuple(params + [limit, offset]),
        ).fetchall()
    return [
        {
            "id": row[0],
            "email": row[1],
            "full_name": (
                row[2].strip()
                if row[2] and row[2].strip() and row[2].strip().casefold() != row[1].casefold()
                else ""
            ),
            "role": row[3],
            "is_active": row[4],
            "status": "BANNED" if not row[4] else "ACTIVE",
            "credits_balance": row[5],
            "created_at": _iso(row[6]),
            "last_login_at": _iso(row[7]),
            "generation_count": row[8],
        }
        for row in rows
    ], total


def get_user_detail(pool: ConnectionPool, user_id: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT u.id::text, u.email, COALESCE(u.full_name, ''), r.code,
                   u.is_active, u.status, u.banned_reason, u.banned_at,
                   u.credits_balance, u.created_at, u.last_login_at,
                   u.email_verified_at IS NOT NULL
            FROM users AS u
            JOIN roles AS r ON r.id = u.role_id
            WHERE u.id = %s::uuid AND u.deleted_at IS NULL
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        credit_rows = connection.execute(
            """
            SELECT c.created_at, c.amount, c.balance_before, c.balance_after,
                   c.reason, c.description, c.admin_id::text
            FROM credit_transactions AS c
            WHERE c.user_id = %s::uuid
            ORDER BY c.created_at DESC
            LIMIT 100
            """,
            (user_id,),
        ).fetchall()
        generation_rows = connection.execute(
            """
            SELECT g.id::text, g.type, g.status, g.prompt, g.cost_credits,
                   g.created_at, g.completed_at
            FROM ai_generations AS g
            WHERE g.user_id = %s::uuid
            ORDER BY g.created_at DESC
            LIMIT 100
            """,
            (user_id,),
        ).fetchall()
        audit_rows = connection.execute(
            """
            SELECT l.id, l.action, l.metadata, l.ip::text, l.user_agent,
                   l.created_at, actor.email
            FROM audit_logs AS l
            LEFT JOIN users AS actor ON actor.id = l.actor_id
            WHERE l.target_user_id = %s::uuid
            ORDER BY l.created_at DESC
            LIMIT 100
            """,
            (user_id,),
        ).fetchall()

    return {
        "id": row[0],
        "email": row[1],
        "full_name": row[2],
        "role": row[3],
        "is_active": row[4],
        "status": row[5],
        "banned_reason": row[6],
        "banned_at": _iso(row[7]),
        "credits_balance": row[8],
        "created_at": _iso(row[9]),
        "last_login_at": _iso(row[10]),
        "email_verified": row[11],
        "credit_history": [
            {
                "created_at": _iso(item[0]),
                "amount": item[1],
                "balance_before": item[2],
                "balance_after": item[3],
                "reason": item[4] or item[5] or "",
                "admin_id": item[6],
            }
            for item in credit_rows
        ],
        "generations": [
            {
                "id": item[0],
                "type": item[1],
                "status": item[2],
                "prompt": item[3],
                "cost_credits": item[4],
                "created_at": _iso(item[5]),
                "completed_at": _iso(item[6]),
            }
            for item in generation_rows
        ],
        "admin_history": [
            {
                "id": item[0],
                "action": item[1],
                "metadata": item[2],
                "ip": item[3],
                "user_agent": item[4],
                "created_at": _iso(item[5]),
                "actor": item[6] or "Hệ thống",
            }
            for item in audit_rows
        ],
    }


def update_user(
    pool: ConnectionPool,
    admin_id: str,
    user_id: str,
    is_active: bool | None,
    role: str | None,
    current_password: str | None = None,
    banned_reason: str | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> dict[str, object]:
    if user_id == admin_id and (is_active is False or role == "user"):
        raise AdminError(400, "Bạn không thể khóa hoặc hạ quyền chính tài khoản của mình.")
    with pool.connection() as connection:
        target = connection.execute(
            """
            SELECT r.code, u.is_active, u.status, u.email
            FROM users AS u
            JOIN roles AS r ON r.id = u.role_id
            WHERE u.id = %s::uuid AND u.deleted_at IS NULL
            FOR UPDATE
            """,
            (user_id,),
        ).fetchone()
        if target is None:
            raise AdminError(404, "Không tìm thấy người dùng này.")

        old_role, old_active, old_status, target_email = target
        if role == "admin":
            admin_row = connection.execute(
                "SELECT password_hash FROM users WHERE id = %s::uuid AND deleted_at IS NULL",
                (admin_id,),
            ).fetchone()
            if admin_row is None or admin_row[0] is None:
                raise AdminError(400, "Tài khoản quản trị này chưa có mật khẩu để xác thực.")
            if not verify_stored_password(current_password or "", admin_row[0]):
                raise AdminError(400, "Mật khẩu quản trị không đúng.")

        if is_active is False and (banned_reason is None or not banned_reason.strip()):
            raise AdminError(400, "Vui lòng nhập lý do khóa tài khoản.")

        new_active = is_active if is_active is not None else old_active
        new_status = "BANNED" if new_active is False else "ACTIVE"
        new_role = role or old_role
        row = connection.execute(
            """
            UPDATE users
            SET is_active = COALESCE(%s, is_active),
                role_id = COALESCE(%s::uuid, role_id),
                status = %s,
                banned_reason = CASE WHEN %s = 'BANNED'
                    THEN COALESCE(%s, banned_reason) ELSE NULL END,
                banned_at = CASE WHEN %s = 'BANNED'
                    THEN COALESCE(banned_at, CURRENT_TIMESTAMP) ELSE NULL END,
                session_version = CASE WHEN %s = 'BANNED' THEN session_version + 1 ELSE session_version END
            WHERE id = %s::uuid AND deleted_at IS NULL
            RETURNING id::text
            """,
            (
                is_active,
                None if role is None else (ADMIN_ROLE_ID if role == "admin" else USER_ROLE_ID),
                new_status,
                new_status,
                banned_reason.strip() if banned_reason else None,
                new_status,
                new_status,
                user_id,
            ),
        ).fetchone()
        if row is None:
            raise AdminError(404, "Không tìm thấy người dùng này.")

        if new_status == "BANNED":
            connection.execute("DELETE FROM sessions WHERE user_id = %s::uuid", (user_id,))
            connection.execute("DELETE FROM user_tokens WHERE user_id = %s::uuid", (user_id,))

        action = "grant_admin" if role == "admin" and old_role != "admin" else (
            "revoke_admin" if role == "user" and old_role != "user" else (
                "ban_user" if is_active is False and old_status != "BANNED" else (
                    "unban_user" if is_active is True and old_status != "ACTIVE" else "update_user"
                )
            )
        )
        _record_audit(
            connection,
            admin_id,
            action,
            user_id,
            {
                "role_before": old_role,
                "role_after": new_role,
                "status_before": old_status,
                "status_after": new_status,
                **({"banned_reason": banned_reason.strip()} if is_active is False else {}),
            },
            ip,
            user_agent,
        )
    return {
        "email": target_email,
        "role_before": old_role,
        "role_after": new_role,
        "status_before": old_status,
        "status_after": new_status,
    }


def adjust_credits(
    pool: ConnectionPool,
    admin_id: str,
    user_id: str,
    amount: int,
    reason: str,
    ip: str | None = None,
    user_agent: str | None = None,
) -> int:
    if amount == 0 or abs(amount) > MAX_CREDIT_ADJUSTMENT:
        raise AdminError(400, f"Số credit điều chỉnh phải khác 0 và không quá {MAX_CREDIT_ADJUSTMENT}.")
    with pool.connection() as connection:
        current = connection.execute(
            """
            SELECT credits_balance FROM users
            WHERE id = %s::uuid AND deleted_at IS NULL
            FOR UPDATE
            """,
            (user_id,),
        ).fetchone()
        if current is None:
            raise AdminError(404, "Không tìm thấy người dùng này.")
        balance_before = current[0]
        balance_after = balance_before + amount
        if balance_after < 0:
            raise AdminError(400, "Số dư credit không thể âm.")
        row = connection.execute(
            """
            UPDATE users SET credits_balance = %s
            WHERE id = %s::uuid AND deleted_at IS NULL
            RETURNING credits_balance
            """,
            (balance_after, user_id),
        ).fetchone()
        if row is None:
            raise AdminError(404, "Không tìm thấy người dùng này.")
        connection.execute(
            """
            INSERT INTO credit_transactions (
                user_id, admin_id, amount, type, description,
                balance_before, balance_after, reason
            )
            VALUES (%s::uuid, %s::uuid, %s, 'adjustment', %s, %s, %s, %s)
            """,
            (user_id, admin_id, amount, reason[:1000], balance_before, balance_after, reason),
        )
        _record_audit(
            connection,
            admin_id,
            "adjust_credit",
            user_id,
            {
                "amount": amount,
                "balance_before": balance_before,
                "balance_after": balance_after,
                "reason": reason,
            },
            ip,
            user_agent,
        )
    return balance_after


def count_open_contacts(pool: ConnectionPool) -> int:
    with pool.connection() as connection:
        return connection.execute(
            "SELECT count(*) FROM contact_messages WHERE handled_at IS NULL"
        ).fetchone()[0]


def list_contacts(
    pool: ConnectionPool, handled: bool | None, query: str, limit: int, offset: int
) -> tuple[list[dict[str, object]], int]:
    conditions = ["(%s::boolean IS NULL OR (c.handled_at IS NOT NULL) = %s)"]
    params: list[object] = [handled, handled]
    if query.strip():
        conditions.append("(c.name ILIKE %s OR c.email ILIKE %s OR c.subject ILIKE %s)")
        pattern = f"%{query.strip()}%"
        params.extend([pattern, pattern, pattern])
    where = " AND ".join(conditions)
    with pool.connection() as connection:
        total = connection.execute(
            f"SELECT count(*) FROM contact_messages c WHERE {where}", tuple(params)
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT c.id, c.name, c.email, c.subject, c.message, c.created_at, c.handled_at,
                   c.reply_message, c.replied_at, c.user_id::text,
                   c.generation_id::text, c.transaction_id::text,
                   (SELECT u.id::text FROM users u WHERE u.deleted_at IS NULL
                    AND lower(u.email) = lower(c.email) LIMIT 1)
            FROM contact_messages c
            WHERE {where}
            ORDER BY c.handled_at ASC NULLS FIRST, c.created_at DESC
            LIMIT %s OFFSET %s
            """,
            tuple(params + [limit, offset]),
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
            "reply_message": row[7],
            "replied_at": _iso(row[8]),
            "sender_verified": row[9] is not None,
            "user_id": row[9],
            "generation_id": row[10],
            "transaction_id": row[11],
            "matched_user_id": row[12],
        }
        for row in rows
    ], total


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


def save_contact_reply(pool: ConnectionPool, admin_id: str, contact_id: int, reply_message: str) -> None:
    with pool.connection() as connection:
        row = connection.execute("""
            UPDATE contact_messages
            SET reply_message=%s, replied_at=CURRENT_TIMESTAMP, replied_by=%s::uuid,
                handled_at=CURRENT_TIMESTAMP
            WHERE id=%s RETURNING id
        """, (reply_message, admin_id, contact_id)).fetchone()
    if row is None:
        raise AdminError(404, "Contact message not found.")


def get_contact(pool: ConnectionPool, contact_id: int) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            "SELECT id,name,email,subject,message FROM contact_messages WHERE id=%s", (contact_id,)
        ).fetchone()
    if row is None:
        return None
    return {"id": row[0], "name": row[1], "email": row[2], "subject": row[3], "message": row[4]}


def list_payments(
    pool: ConnectionPool,
    status: str | None,
    query: str,
    start_date: date | None,
    end_date: date | None,
    limit: int,
    offset: int,
) -> dict[str, object]:
    conditions = ["(%s::text IS NULL OR t.status = %s)"]
    params: list[object] = [status, status]
    if query.strip():
        conditions.append("(u.email ILIKE %s OR t.id::text ILIKE %s OR COALESCE(t.gateway_transaction_id, '') ILIKE %s OR COALESCE(t.metadata->>'order_code', '') ILIKE %s)")
        pattern = f"%{query.strip()}%"
        params.extend([pattern, pattern, pattern, pattern])
    if start_date:
        conditions.append("t.created_at >= %s::date")
        params.append(start_date)
    if end_date:
        conditions.append("t.created_at < (%s::date + interval '1 day')")
        params.append(end_date)
    where = " AND ".join(conditions)
    with pool.connection() as connection:
        totals = connection.execute(
            f"""SELECT count(*),
                       count(*) FILTER (WHERE t.status='succeeded' AND t.gateway <> 'mock'),
                       COALESCE(sum(t.amount) FILTER (WHERE t.status='succeeded' AND t.gateway <> 'mock'), 0)
                FROM transactions t JOIN users u ON u.id=t.user_id WHERE {where}""",
            params,
        ).fetchone()
        rows = connection.execute(
            f"""
            SELECT t.id::text, u.email, t.amount, t.currency, t.gateway, t.status,
                   t.gateway_transaction_id, t.metadata, t.created_at, t.updated_at
            FROM transactions AS t
            JOIN users AS u ON u.id = t.user_id
            WHERE {where}
            ORDER BY t.created_at DESC
            LIMIT %s OFFSET %s
            """,
            [*params, limit, offset],
        ).fetchall()
    items = [
        {
            "id": row[0],
            "email": row[1],
            "amount": float(row[2]),
            "currency": row[3],
            "gateway": row[4],
            "status": row[5],
            "gateway_transaction_id": row[6],
            "gateway_reference": (row[7] or {}).get("order_code"),
            "is_mock": row[4] == "mock",
            "package": (row[7] or {}).get("package_name"),
            "credits": (row[7] or {}).get("credits"),
            "created_at": _iso(row[8]),
            "updated_at": _iso(row[9]),
        }
        for row in rows
    ]
    return {"items": items, "total": totals[0], "successful_count": totals[1], "successful_total": float(totals[2])}


def get_payment_for_admin(pool: ConnectionPool, payment_id: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            "SELECT id::text, gateway, status, metadata FROM transactions WHERE id=%s::uuid",
            (payment_id,),
        ).fetchone()
    if row is None:
        return None
    metadata = row[3] or {}
    return {"id": row[0], "gateway": row[1], "status": row[2], "order_code": metadata.get("order_code")}


def list_plans(pool: ConnectionPool) -> dict[str, list[dict[str, object]]]:
    with pool.connection() as connection:
        plans = connection.execute("""
            SELECT p.id::text, p.code, p.name, p.description, p.price_amount, p.currency,
                   p.billing_interval, p.credits_per_period, p.max_daily_generations, p.is_active,
                   count(DISTINCT s.id) FILTER (WHERE s.status IN ('active','trialing','past_due'))
            FROM plans p LEFT JOIN subscriptions s ON s.plan_id = p.id
            GROUP BY p.id ORDER BY p.price_amount, p.name
        """).fetchall()
        subscriptions = connection.execute("""
            SELECT u.email, p.name, s.status, s.current_period_start, s.current_period_end,
                   s.cancel_at_period_end
            FROM subscriptions s JOIN users u ON u.id=s.user_id JOIN plans p ON p.id=s.plan_id
            ORDER BY s.created_at DESC LIMIT 100
        """).fetchall()
    return {
        "plans": [{"id": r[0], "code": r[1], "name": r[2], "description": r[3] or "",
                   "price_amount": float(r[4]), "currency": r[5], "billing_interval": r[6],
                   "credits_per_period": r[7], "max_daily_generations": r[8], "is_active": r[9],
                   "active_subscribers": r[10]} for r in plans],
        "subscriptions": [{"email": r[0], "plan": r[1], "status": r[2],
                           "period_start": _iso(r[3]), "period_end": _iso(r[4]),
                           "cancel_at_period_end": r[5]} for r in subscriptions],
    }


def list_billing_packages(pool: ConnectionPool) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows = connection.execute("""SELECT p.id,p.name,p.credits,p.price_vnd,p.bonus_percent,p.featured,p.is_active,
            count(t.id) FILTER (WHERE t.status='succeeded' AND t.gateway <> 'mock')
            FROM billing_packages p LEFT JOIN transactions t
              ON t.metadata->>'package_id'=p.id AND t.status='succeeded' AND t.gateway <> 'mock'
            GROUP BY p.id ORDER BY p.price_vnd""").fetchall()
    return [{"id":r[0],"name":r[1],"credits":r[2],"price_vnd":r[3],"bonus_percent":r[4],
             "featured":r[5],"is_active":r[6],"payments_count":r[7]} for r in rows]


def save_billing_package(
    pool: ConnectionPool, package_id: str, data: dict[str, object]
) -> dict[str, object]:
    with pool.connection() as connection:
        with connection.transaction():
            previous = connection.execute(
                """SELECT id,name,credits,price_vnd,bonus_percent,featured,is_active
                   FROM billing_packages WHERE id=%s FOR UPDATE""",
                (package_id,),
            ).fetchone()
            connection.execute("""INSERT INTO billing_packages(id,name,credits,price_vnd,bonus_percent,featured,is_active)
            VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name,
            credits=EXCLUDED.credits,price_vnd=EXCLUDED.price_vnd,bonus_percent=EXCLUDED.bonus_percent,
            featured=EXCLUDED.featured,is_active=EXCLUDED.is_active,updated_at=CURRENT_TIMESTAMP""",
            (package_id,data["name"],data["credits"],data["price_vnd"],data["bonus_percent"],data["featured"],data["is_active"]))
    before = None if previous is None else {
        "id": previous[0], "name": previous[1], "credits": previous[2],
        "price_vnd": previous[3], "bonus_percent": previous[4],
        "featured": previous[5], "is_active": previous[6],
    }
    return {"before": before, "after": {"id": package_id, **data}}


def get_billing_package(pool: ConnectionPool, package_id: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row=connection.execute("SELECT id,name,credits,price_vnd,bonus_percent,featured,is_active FROM billing_packages WHERE id=%s AND is_active",(package_id,)).fetchone()
    return None if row is None else {"id":row[0],"name":row[1],"credits":row[2],"price_vnd":row[3],"bonus_percent":row[4],"featured":row[5],"is_active":row[6]}


def save_plan(pool: ConnectionPool, plan_id: str | None, data: dict[str, object]) -> str:
    with pool.connection() as connection:
        if plan_id:
            row = connection.execute("""
                UPDATE plans SET code=%s,name=%s,description=%s,price_amount=%s,currency=%s,
                    billing_interval=%s,credits_per_period=%s,max_daily_generations=%s,is_active=%s
                WHERE id=%s::uuid RETURNING id::text
            """, (data["code"],data["name"],data["description"],data["price_amount"],data["currency"],
                  data["billing_interval"],data["credits_per_period"],data["max_daily_generations"],data["is_active"],plan_id)).fetchone()
        else:
            row = connection.execute("""
                INSERT INTO plans(code,name,description,price_amount,currency,billing_interval,
                                  credits_per_period,max_daily_generations,is_active)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id::text
            """, (data["code"],data["name"],data["description"],data["price_amount"],data["currency"],
                  data["billing_interval"],data["credits_per_period"],data["max_daily_generations"],data["is_active"])).fetchone()
    if row is None:
        raise AdminError(404, "KhÃ´ng tÃ¬m tháº¥y gÃ³i dá»‹ch vá»¥ nÃ y.")
    return row[0]


def list_generations(
    pool: ConnectionPool,
    generation_type: str | None,
    limit: int,
    offset: int,
    error_code: str | None = None,
    status_filter: str | None = None,
    model: str | None = None,
    email: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    generation_id: str | None = None,
) -> tuple[list[dict[str, object]], int]:
    conditions = [
        "(%s::text IS NULL OR g.type=%s)",
        "(%s::text IS NULL OR (g.status='failed' AND COALESCE(g.error_code, 'UNKNOWN')=%s))",
        "(%s::text IS NULL OR COALESCE(m.name, g.settings->>'model', '') ILIKE %s OR g.settings->>'model' ILIKE %s)",
        "(%s::text IS NULL OR u.email ILIKE %s)",
    ]
    params: list[object] = [
        generation_type, generation_type, error_code, error_code,
        f"%{model.strip()}%" if model and model.strip() else None,
        f"%{model.strip()}%" if model and model.strip() else None,
        f"%{model.strip()}%" if model and model.strip() else None,
        f"%{email.strip()}%" if email and email.strip() else None,
        f"%{email.strip()}%" if email and email.strip() else None,
    ]
    if status_filter == "unrefunded":
        conditions.append("g.status='failed' AND g.cost_credits > COALESCE((SELECT sum(ct.amount) FROM credit_transactions ct WHERE ct.generation_id=g.id AND ct.type='generation_refund'), 0)")
    elif status_filter == "processing":
        conditions.append("g.status IN ('queued', 'processing')")
    elif status_filter:
        conditions.append("g.status=%s")
        params.append(status_filter)
    if start_date:
        conditions.append("g.created_at >= %s::date")
        params.append(start_date)
    if end_date:
        conditions.append("g.created_at < (%s::date + interval '1 day')")
        params.append(end_date)
    if generation_id:
        conditions.append("g.id = %s::uuid")
        params.append(generation_id)
    where = " AND ".join(conditions)
    with pool.connection() as connection:
        total = connection.execute(
            f"SELECT count(*) FROM ai_generations g JOIN users u ON u.id=g.user_id LEFT JOIN ai_models m ON m.id=g.model_id WHERE {where}",
            params,
        ).fetchone()[0]
        rows = connection.execute(f"""
            SELECT g.id::text,g.type,g.status,g.prompt,g.cost_credits,g.created_at,g.started_at,
                   g.completed_at,g.error_message,g.error_code,g.request_id,u.email,
                   COALESCE(m.name, NULLIF(g.settings->>'model', ''), 'Kh\u00f4ng r\u00f5'),
                   COALESCE(refunds.amount, 0), preview.id::text, preview.content_type,
                   video_preview.id::text, NULLIF(g.settings->>'duration', '')::int,
                   NULLIF(g.settings->>'aspect_ratio', ''), saved_site.id::text,
                   saved_site.slug, saved_site.status, saved_site.published_at,
                   saved_site.admin_unpublished_at, saved_site.admin_unpublish_reason
            FROM ai_generations g
            JOIN users u ON u.id=g.user_id
            LEFT JOIN ai_models m ON m.id=g.model_id
            LEFT JOIN LATERAL (
                SELECT COALESCE(sum(ct.amount), 0) AS amount
                FROM credit_transactions ct
                WHERE ct.generation_id=g.id AND ct.type='generation_refund'
            ) refunds ON true
            LEFT JOIN LATERAL (
                SELECT ga.id, ga.content_type FROM generation_assets ga
                WHERE ga.generation_id=g.id AND ga.asset_type='output' AND ga.content_type LIKE 'image/%%'
                ORDER BY ga.position LIMIT 1
            ) preview ON true
            LEFT JOIN LATERAL (
                SELECT ga.id FROM generation_assets ga
                WHERE ga.generation_id=g.id AND ga.asset_type='output' AND ga.content_type LIKE 'video/%%'
                ORDER BY ga.position LIMIT 1
            ) video_preview ON true
            LEFT JOIN LATERAL (
                SELECT w.id, w.slug, w.status, w.published_at,
                       w.admin_unpublished_at, w.admin_unpublish_reason
                FROM website_versions version
                JOIN websites w ON w.id=version.website_id
                WHERE version.generation_id=g.id AND w.deleted_at IS NULL
                ORDER BY (version.id=w.current_version_id) DESC, version.version_no DESC
                LIMIT 1
            ) saved_site ON true
            WHERE {where}
            ORDER BY g.created_at DESC LIMIT %s OFFSET %s
        """, (*params, limit, offset)).fetchall()
    items = []
    for row in rows:
        duration = None
        if row[6] is not None:
            finished_at = row[7] or datetime.now(row[6].tzinfo)
            duration = max(0, round((finished_at - row[6]).total_seconds()))
        items.append({
            "id": row[0], "type": row[1], "status": row[2], "prompt": row[3], "credits": row[4],
            "created_at": _iso(row[5]), "started_at": _iso(row[6]), "completed_at": _iso(row[7]),
            "duration_seconds": duration,
            "error": public_generation_error(row[9], row[8]) if row[2] == "failed" else None,
            "error_code": row[9], "request_id": row[10], "email": row[11], "model": row[12],
            "refunded_credits": int(row[13]),
            "thumbnail_url": f"/api/admin/generations/{row[0]}/assets/{row[14]}" if row[14] else None,
            "thumbnail_content_type": row[15],
            "video_url": f"/api/admin/generations/{row[0]}/assets/{row[16]}" if len(row) > 16 and row[16] else None,
            "video_duration_seconds": row[17] if len(row) > 17 else None,
            "aspect_ratio": row[18] if len(row) > 18 else None,
            "website": ({
                "id": row[19], "slug": row[20], "status": row[21],
                "published_at": _iso(row[22]), "admin_unpublished_at": _iso(row[23]),
                "admin_unpublish_reason": row[24],
                "public_url": f"/s/{row[20]}/" if row[21] == "published" else None,
            } if len(row) > 19 and row[19] else None),
        })
    return items, total


def list_generation_models(pool: ConnectionPool, generation_type: str | None) -> list[str]:
    with pool.connection() as connection:
        rows = connection.execute(
            """SELECT DISTINCT COALESCE(m.name, NULLIF(g.settings->>'model', '')) AS model_name
               FROM ai_generations g LEFT JOIN ai_models m ON m.id=g.model_id
               WHERE (%s::text IS NULL OR g.type=%s)
                 AND COALESCE(m.name, NULLIF(g.settings->>'model', '')) IS NOT NULL
               ORDER BY model_name""",
            (generation_type, generation_type),
        ).fetchall()
    return [str(row[0]) for row in rows]


_SECRET_KEY_NAME = re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|password|authorization|credential)")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|password|authorization|credential)([\"']?\s*[:=]\s*[\"']?)([^\"'\s,;&}\]]+)"
)
_BEARER_VALUE = re.compile(r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/-]+=*")
_QUERY_SECRET = re.compile(r"(?i)([?&](?:api[_-]?key|access[_-]?token|token|secret|password)=)[^&#\s]+")


def _redact_sensitive(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _SECRET_KEY_NAME.search(str(key)) else _redact_sensitive(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_sensitive(item) for item in value]
    if isinstance(value, str):
        redacted = _BEARER_VALUE.sub(r"\1[REDACTED]", value)
        redacted = _SECRET_ASSIGNMENT.sub(r"\1\2[REDACTED]", redacted)
        return _QUERY_SECRET.sub(r"\1[REDACTED]", redacted)
    return value


def get_generation_error_detail(
    pool: ConnectionPool,
    generation_id: str,
) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute("""
            SELECT error_code, status_code, real_message, stack_trace,
                   input_data, request_id, created_at
            FROM error_logs
            WHERE generation_id = %s::uuid
            ORDER BY created_at DESC
            LIMIT 1
        """, (generation_id,)).fetchone()
    if row is None:
        return None
    return _redact_sensitive({
        "error_code": row[0],
        "status_code": row[1],
        "real_message": row[2],
        "stack_trace": row[3],
        "input_data": row[4],
        "request_id": row[5],
        "created_at": _iso(row[6]),
    })


CREDIT_TYPE_LABELS = {
    "topup": "Nạp credit",
    "spend_image": "Tạo ảnh",
    "spend_video": "Tạo video",
    "spend_website": "Tạo website",
    "subscription_credit": "Credit gói",
    "bonus": "Credit tặng",
    "refund": "Hoàn tiền",
    "generation_refund": "Hoàn credit lượt tạo",
    "adjustment": "Điều chỉnh admin",
}
_CREDIT_DESCRIPTION_LABELS = {
    "Signup credits": "Credit đăng ký",
    "AI image generation": "Tạo hình ảnh bằng AI",
    "AI video generation": "Tạo video bằng AI",
    "AI website generation": "Tạo website bằng AI",
    "Generation failed or canceled": "Hoàn credit do lượt tạo thất bại hoặc bị hủy",
}


def _credit_email_label(user_id: str, email: str) -> str:
    prefix, suffix = "deleted-", "@deleted.invalid"
    if email.startswith(prefix) and email.endswith(suffix):
        code = user_id.replace("-", "")[:8].upper()
        return f"Tài khoản đã xóa · {code}"
    return email


def list_credit_ledger(
    pool: ConnectionPool,
    limit: int,
    offset: int,
    email: str = "",
    type_filter: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, object]:
    conditions: list[str] = []
    params: list[object] = []
    if email.strip():
        conditions.append("email ILIKE %s")
        params.append(f"%{email.strip()}%")
    if type_filter:
        conditions.append("type = %s")
        params.append(type_filter)
    if start_date:
        conditions.append("created_at >= %s::date")
        params.append(start_date)
    if end_date:
        conditions.append("created_at < (%s::date + interval '1 day')")
        params.append(end_date)
    where = " AND ".join(conditions) or "TRUE"
    ledger = """WITH ledger AS (
        SELECT c.id::text AS id, c.user_id::text AS user_id, u.email, c.created_at,
               c.type, c.amount, c.description, c.payment_transaction_id::text AS payment_id,
               c.generation_id::text AS generation_id,
               COALESCE(c.balance_after, SUM(c.amount) OVER (
                   PARTITION BY c.user_id ORDER BY c.created_at, c.id
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               )) AS balance_after
        FROM credit_transactions c JOIN users u ON u.id=c.user_id
    )"""
    with pool.connection() as connection:
        totals = connection.execute(
            f"""{ledger}
                SELECT count(*), COALESCE(sum(amount) FILTER (WHERE amount > 0), 0),
                       COALESCE(-sum(amount) FILTER (WHERE amount < 0), 0), COALESCE(sum(amount), 0)
                FROM ledger WHERE {where}""",
            params,
        ).fetchone()
        rows = connection.execute(
            f"""{ledger}
                SELECT id, user_id, email, created_at, type, amount, description,
                       balance_after, generation_id, payment_id
                FROM ledger WHERE {where}
                ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s""",
            (*params, limit, offset),
        ).fetchall()
    items = []
    for row in rows:
        items.append({
            "id": row[0], "user_id": row[1], "email": _credit_email_label(row[1], row[2]),
            "created_at": _iso(row[3]), "type": row[4],
            "type_label": CREDIT_TYPE_LABELS.get(row[4], row[4]), "amount": row[5],
            "description": _CREDIT_DESCRIPTION_LABELS.get(row[6], row[6] or ""),
            "balance_after": row[7], "generation_id": row[8], "payment_id": row[9],
        })
    return {
        "items": items, "total": totals[0], "total_added": totals[1],
        "total_deducted": totals[2], "net": totals[3],
        "types": [{"value": key, "label": label} for key, label in CREDIT_TYPE_LABELS.items()],
    }


def list_settings(pool: ConnectionPool) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows=connection.execute("SELECT key,value,description,updated_at FROM system_settings ORDER BY key").fetchall()
    return [{"key":r[0],"value":r[1],"description":r[2] or "","updated_at":_iso(r[3])} for r in rows]


def save_setting(pool: ConnectionPool, key: str, value: str, description: str) -> None:
    with pool.connection() as connection:
        connection.execute("""INSERT INTO system_settings(key,value,description) VALUES(%s,%s,%s)
            ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value,description=EXCLUDED.description,updated_at=CURRENT_TIMESTAMP""",
            (key,value,description))


def record_activity(pool: ConnectionPool, admin_id: str, action: str, entity: str, details: dict[str, object]) -> None:
    with pool.connection() as connection:
        connection.execute("""INSERT INTO admin_activity_logs(actor_user_id,action,entity,details)
            VALUES(%s::uuid,%s,%s,%s::jsonb)""", (admin_id,action,entity,json.dumps(details, ensure_ascii=False)))


def record_audit_log(
    pool: ConnectionPool,
    actor_id: str,
    action: str,
    target_user_id: str,
    metadata: dict[str, object],
    ip: str | None,
    user_agent: str | None,
) -> None:
    with pool.connection() as connection:
        _record_audit(
            connection,
            actor_id,
            action,
            target_user_id,
            metadata,
            ip,
            user_agent,
        )


def _record_audit(
    connection,
    actor_id: str,
    action: str,
    target_user_id: str,
    metadata: dict[str, object],
    ip: str | None,
    user_agent: str | None,
) -> None:
    connection.execute(
        """
        INSERT INTO audit_logs (actor_id, action, target_user_id, metadata, ip, user_agent)
        VALUES (%s::uuid, %s, %s::uuid, %s::jsonb, %s::inet, %s)
        """,
        (
            actor_id,
            action,
            target_user_id,
            json.dumps(metadata, ensure_ascii=False),
            ip,
            user_agent,
        ),
    )


def _activity_summary(action: str, entity: str, details: dict[str, object], target_email: str | None) -> tuple[str, bool]:
    """Render known audit fields without inferring missing values in old rows."""
    details = details if isinstance(details, dict) else {}
    if entity == "ai_model":
        name = str(details.get("model_name") or details.get("model_id") or "model")
        before, after = details.get("enabled_before"), details.get("enabled_after", details.get("enabled"))
        if before is not None and after is not None:
            return (f"{'Bật' if after else 'Tắt'} model {details.get('generation_type', details.get('type', 'AI'))} {name}", False)
        return (f"Cập nhật model {name}", False)
    if entity == "user":
        email = str(details.get("email") or target_email or details.get("id") or "người dùng")
        if action in {"grant_admin", "revoke_admin"}:
            before, after = details.get("role_before"), details.get("role_after")
            msg = f"Đổi vai trò {email}"
            if before is not None and after is not None:
                msg += f": {before} → {after}"
            return msg, action == "grant_admin"
        if action in {"ban_user", "unban_user"}:
            return (f"{'Khóa' if action == 'ban_user' else 'Mở khóa'} tài khoản {email}", False)
        if action == "adjust_credit":
            return (f"Điều chỉnh credit {email}: {details.get('amount', 'không rõ')}", False)
        before, after = details.get("role_before"), details.get("role_after")
        if before is not None and after is not None and before != after:
            return f"Đổi vai trò {email}: {before} → {after}", after == "admin"
        return f"Cập nhật tài khoản {email}", False
    if entity == "billing_package":
        name = details.get("name") or details.get("id") or ""
        before, after = details.get("before") or {}, details.get("after") or {}
        changes = []
        for field, label in (("price_vnd", "giá"), ("credits", "credit")):
            if field in before and field in after and before[field] != after[field]:
                changes.append(f"{label} {before[field]} → {after[field]}")
        suffix = f": {', '.join(changes)}" if changes else ""
        return f"Cập nhật gói {name}{suffix}", False
    if entity == "provider_api_key":
        verb = {"save": "Đổi", "update": "Đổi", "delete": "Xóa", "check": "Kiểm tra"}.get(action, "Thao tác với")
        return f"{verb} key {details.get('provider', 'nhà cung cấp')} ({details.get('slot', 'mặc định')})", action in {"save", "update", "delete"}
    if entity in {"website", "site"} and action in {"unpublish", "unpublish_site"}:
        return "Gỡ xuất bản website", True
    if entity == "contact":
        email = details.get("email")
        if action == "reply":
            return f"Phản hồi liên hệ{f' từ {email}' if email else ''}", False
        if action == "update":
            return ("Đánh dấu liên hệ đã xử lý" if details.get("handled") else "Đánh dấu liên hệ chưa xử lý"), False
        return "Cập nhật liên hệ", False
    if entity == "setting":
        return f"Cập nhật cài đặt {details.get('key', '')}".strip(), False
    if entity == "plan":
        return f"Cập nhật gói dịch vụ {details.get('name') or details.get('id') or ''}".strip(), False
    labels = {"create": "Tạo", "update": "Cập nhật", "delete": "Xóa", "save": "Lưu", "reply": "Phản hồi", "check": "Kiểm tra", "adjust_credit": "Điều chỉnh credit"}
    entities = {"user": "tài khoản", "billing_package": "gói credit", "ai_model": "model AI", "provider_api_key": "key nhà cung cấp", "website": "website", "contact": "liên hệ", "setting": "cài đặt", "plan": "gói dịch vụ"}
    return f"{labels.get(action, 'Thao tác')} {entities.get(entity, 'đối tượng')}" , False


def list_activity(
    pool: ConnectionPool, limit: int, offset: int, admin_email: str = "",
    entity: str = "", start_date: str = "", end_date: str = "",
) -> tuple[list[dict[str, object]], int]:
    clauses, params = [], []
    if admin_email:
        clauses.append("actor ILIKE %s")
        params.append(f"%{admin_email}%")
    if entity:
        clauses.append("entity = %s")
        params.append(entity)
    if start_date:
        clauses.append("created_at::date >= %s::date")
        params.append(start_date)
    if end_date:
        clauses.append("created_at::date <= %s::date")
        params.append(end_date)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    base = """WITH entries AS (
        SELECT 'activity-' || l.id::text id, l.created_at, COALESCE(u.email, 'System') actor,
               l.action, l.entity, l.details, NULL::text target_email
          FROM admin_activity_logs l LEFT JOIN users u ON u.id=l.actor_user_id
         WHERE NOT (l.entity='user' AND l.action IN ('update','adjust_credit'))
        UNION ALL
        SELECT 'audit-' || a.id::text, a.created_at, COALESCE(actor_user.email, 'System'),
               a.action, 'user', a.metadata, target.email
          FROM audit_logs a LEFT JOIN users actor_user ON actor_user.id=a.actor_id
          LEFT JOIN users target ON target.id=a.target_user_id
    )"""
    with pool.connection() as connection:
        total = connection.execute(f"{base} SELECT count(*) FROM entries{where}", params).fetchone()[0]
        rows = connection.execute(
            f"{base} SELECT id,created_at,actor,action,entity,details,target_email FROM entries{where} ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s",
            (*params, limit, offset),
        ).fetchall()
    items = []
    for row in rows:
        details = row[5] or {}
        summary, highlight = _activity_summary(row[3], row[4], details, row[6])
        items.append({"id": row[0], "created_at": _iso(row[1]), "admin": row[2], "action": row[3],
                      "entity": row[4], "details": details, "target_email": row[6],
                      "summary": summary, "highlight": highlight})
    return items, total
