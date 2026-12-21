"""Account self-service: email verification, password reset/change, sessions,
data export and account deletion."""

import hashlib
import logging
import secrets
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.core.security import hash_password, verify_stored_password
from app.services import generations


logger = logging.getLogger(__name__)
VERIFY_TTL = timedelta(minutes=10)
VERIFY_CODE_LENGTH = 6
VERIFY_MAX_ATTEMPTS = 8
RESET_TTL = timedelta(minutes=45)


class AccountError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class Recipient:
    user_id: str
    email: str
    name: str


@dataclass(frozen=True)
class TokenGrant:
    recipient: Recipient
    token: str


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _issue(connection: Connection, user_id: str, email: str, purpose: str, ttl: timedelta) -> str:
    # Only the newest link of each kind works.
    connection.execute(
        """
        UPDATE user_tokens SET used_at = CURRENT_TIMESTAMP
        WHERE user_id = %s::uuid AND purpose = %s AND used_at IS NULL
        """,
        (user_id, purpose),
    )
    token = (
        f"{secrets.randbelow(10 ** VERIFY_CODE_LENGTH):0{VERIFY_CODE_LENGTH}d}"
        if purpose == "verify_email"
        else secrets.token_urlsafe(32)
    )
    connection.execute(
        """
        INSERT INTO user_tokens (user_id, purpose, token_hash, email, expires_at)
        VALUES (%s::uuid, %s, %s, %s, CURRENT_TIMESTAMP + %s)
        """,
        (user_id, purpose, _hash(token), email, ttl),
    )
    return token


def _consume(
    connection: Connection, token: str, purpose: str, user_id: str | None = None
) -> tuple[str, str] | None:
    """Mark a valid token used; returns (user_id, email it was sent to)."""
    if not token or len(token) > 200:
        return None
    if purpose == "verify_email" and user_id is not None:
        row = connection.execute(
            """
            UPDATE user_tokens
            SET attempts = attempts + 1,
                used_at = CASE WHEN token_hash = %s THEN CURRENT_TIMESTAMP ELSE used_at END
            WHERE user_id = %s::uuid AND purpose = %s AND used_at IS NULL
              AND expires_at > CURRENT_TIMESTAMP AND attempts < %s
            RETURNING user_id::text, email, token_hash
            """,
            (_hash(token), user_id, purpose, VERIFY_MAX_ATTEMPTS),
        ).fetchone()
        if row is None or row[2] != _hash(token):
            return None
        return row[0], row[1]
    row = connection.execute(
        """
        UPDATE user_tokens SET attempts = attempts + 1,
                               used_at = CURRENT_TIMESTAMP
        WHERE token_hash = %s AND purpose = %s AND used_at IS NULL
          AND expires_at > CURRENT_TIMESTAMP AND attempts < %s
          AND (%s::uuid IS NULL OR user_id = %s::uuid)
        RETURNING user_id::text, email
        """,
        (_hash(token), purpose, VERIFY_MAX_ATTEMPTS, user_id, user_id),
    ).fetchone()
    return (row[0], row[1]) if row else None


def _issue_password_reset(
    connection: Connection, user_id: str, email: str
) -> str:
    connection.execute(
        """
        UPDATE password_reset_tokens SET used_at = CURRENT_TIMESTAMP
        WHERE user_id = %s::uuid AND used_at IS NULL
        """,
        (user_id,),
    )
    token = secrets.token_urlsafe(32)
    connection.execute(
        """
        INSERT INTO password_reset_tokens (
            user_id, token_hash, email, expires_at
        )
        VALUES (%s::uuid, %s, %s, CURRENT_TIMESTAMP + %s)
        """,
        (user_id, _hash(token), email, RESET_TTL),
    )
    return token


def _consume_password_reset(connection: Connection, token: str) -> tuple[str, str] | None:
    if not token or len(token) > 200:
        return None
    row = connection.execute(
        """
        UPDATE password_reset_tokens
        SET attempts = attempts + 1,
            used_at = CURRENT_TIMESTAMP
        WHERE token_hash = %s AND used_at IS NULL
          AND expires_at > CURRENT_TIMESTAMP AND attempts < %s
        RETURNING user_id::text, email
        """,
        (_hash(token), VERIFY_MAX_ATTEMPTS),
    ).fetchone()
    return (row[0], row[1]) if row else None


# --- Email verification ------------------------------------------------------


def issue_verification(pool: ConnectionPool, user_id: str) -> TokenGrant | None:
    """None when the account is already verified or unavailable."""
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT email, COALESCE(full_name, '') FROM users
            WHERE id = %s::uuid AND deleted_at IS NULL AND is_active AND email_verified_at IS NULL
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        token = _issue(connection, user_id, row[0], "verify_email", VERIFY_TTL)
    return TokenGrant(Recipient(user_id, row[0], row[1]), token)


def verify_email(pool: ConnectionPool, token: str, user_id: str | None = None) -> str | None:
    """Returns the verified user's id, or None for an invalid/expired link."""
    with pool.connection() as connection:
        consumed = _consume(connection, token, "verify_email", user_id)
        if consumed is None:
            return None
        user_id, email = consumed
        row = connection.execute(
            """
            UPDATE users SET email_verified_at = COALESCE(email_verified_at, CURRENT_TIMESTAMP)
            WHERE id = %s::uuid AND lower(email) = lower(%s) AND deleted_at IS NULL
            RETURNING id::text
            """,
            (user_id, email),
        ).fetchone()
    return row[0] if row else None


# --- Passwords ---------------------------------------------------------------


def issue_password_reset(pool: ConnectionPool, email: str) -> TokenGrant | None:
    """None when no active account uses this email (the caller must not reveal that)."""
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT id::text, email, COALESCE(full_name, '') FROM users
            WHERE lower(email) = lower(%s) AND deleted_at IS NULL AND is_active
            """,
            (email.strip(),),
        ).fetchone()
        if row is None:
            return None
        token = _issue_password_reset(connection, row[0], row[1])
    return TokenGrant(Recipient(row[0], row[1], row[2]), token)


def issue_password_reset_for_user(
    pool: ConnectionPool, user_id: str
) -> TokenGrant | None:
    """Issue a reset link for a known user selected by an administrator."""
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT id::text, email, COALESCE(full_name, '') FROM users
            WHERE id = %s::uuid AND deleted_at IS NULL AND is_active
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        token = _issue_password_reset(connection, row[0], row[1])
    return TokenGrant(Recipient(row[0], row[1], row[2]), token)


def reset_password(pool: ConnectionPool, token: str, new_password: str) -> Recipient | None:
    """Set a new password from a reset link. Signs out every session."""
    password_hash = hash_password(new_password)
    with pool.connection() as connection:
        consumed = _consume_password_reset(connection, token)
        if consumed is None:
            return None
        user_id, email = consumed
        row = connection.execute(
            """
            UPDATE users
            SET password_hash = %s,
                session_version = session_version + 1,
                -- Opening the link proves the user controls this address.
                email_verified_at = COALESCE(email_verified_at, CURRENT_TIMESTAMP)
            WHERE id = %s::uuid AND lower(email) = lower(%s) AND deleted_at IS NULL AND is_active
            RETURNING email, COALESCE(full_name, '')
            """,
            (password_hash, user_id, email),
        ).fetchone()
    return Recipient(user_id, row[0], row[1]) if row else None


def change_password(
    pool: ConnectionPool, user_id: str, current_password: str | None, new_password: str
) -> tuple[Recipient, int]:
    """Returns (recipient, new session_version)."""
    password_hash = hash_password(new_password)
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT password_hash, email, COALESCE(full_name, '') FROM users
            WHERE id = %s::uuid AND deleted_at IS NULL FOR UPDATE
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            raise AccountError(404, "Không tìm thấy tài khoản.")
        if row[0] is not None and not verify_stored_password(current_password or "", row[0]):
            raise AccountError(400, "Mật khẩu hiện tại không đúng.")
        version = connection.execute(
            """
            UPDATE users SET password_hash = %s, session_version = session_version + 1
            WHERE id = %s::uuid RETURNING session_version
            """,
            (password_hash, user_id),
        ).fetchone()[0]
    return Recipient(user_id, row[1], row[2]), version


def sign_out_everywhere(pool: ConnectionPool, user_id: str) -> int:
    with pool.connection() as connection:
        return connection.execute(
            """
            UPDATE users SET session_version = session_version + 1
            WHERE id = %s::uuid RETURNING session_version
            """,
            (user_id,),
        ).fetchone()[0]


# --- Profile, export, deletion ----------------------------------------------------


def account_info(pool: ConnectionPool, user_id: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT u.email, u.full_name, u.email_verified_at, u.password_hash IS NOT NULL,
                   u.created_at, u.credits_balance
            FROM users AS u
            WHERE u.id = %s::uuid AND u.deleted_at IS NULL
            """,
            (user_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "email": row[0],
        "full_name": row[1] or "",
        "email_verified": row[2] is not None,
        "has_password": row[3],
        "created_at": _iso(row[4]),
        "credits_balance": row[5],
    }


def update_profile(pool: ConnectionPool, user_id: str, full_name: str) -> None:
    with pool.connection() as connection:
        connection.execute(
            "UPDATE users SET full_name = %s WHERE id = %s::uuid AND deleted_at IS NULL",
            (full_name, user_id),
        )


def export_data(pool: ConnectionPool, user_id: str) -> dict[str, object]:
    """Everything stored about the user, as JSON-safe data (files are linked, not embedded)."""
    def rows(connection: Connection, query: str) -> list[dict[str, object]]:
        cursor = connection.execute(query, (user_id,))
        names = [column.name for column in cursor.description]
        return [
            {name: (value.isoformat() if isinstance(value, datetime) else value)
             for name, value in zip(names, row, strict=True)}
            for row in cursor.fetchall()
        ]

    with pool.connection() as connection:
        profile = rows(connection, """
            SELECT id::text, email, full_name, credits_balance, email_verified_at, created_at, last_login_at
            FROM users WHERE id = %s::uuid""")
        data = {
            "profile": profile[0] if profile else None,
            "linked_accounts": rows(connection, """
                SELECT provider, email, created_at, last_login_at
                FROM user_identities WHERE user_id = %s::uuid"""),
            "generations": rows(connection, """
                SELECT id::text, type, prompt, status, cost_credits, settings, error_message, created_at
                FROM ai_generations WHERE user_id = %s::uuid AND hidden_at IS NULL ORDER BY created_at"""),
            "websites": rows(connection, """
                SELECT id::text, name, slug, status, published_at, created_at
                FROM websites WHERE user_id = %s::uuid AND deleted_at IS NULL ORDER BY created_at"""),
            "payments": rows(connection, """
                SELECT id::text, amount::text, currency, gateway, status, metadata, created_at
                FROM transactions WHERE user_id = %s::uuid ORDER BY created_at"""),
            "credit_history": rows(connection, """
                SELECT amount, type, description, created_at
                FROM credit_transactions WHERE user_id = %s::uuid ORDER BY created_at"""),
        }
    for generation in data["generations"]:
        generation["files"] = f"/api/generations/{generation['id']}"
    return data


def delete_account(
    pool: ConnectionPool,
    user_id: str,
    password: str | None,
    confirm_email: str,
    confirm_text: str,
) -> None:
    """Anonymize the account and delete its content.

    The row, payments and credit ledger stay (accounting records), but no
    longer identify the person. Generated files and websites are deleted.
    """
    with pool.connection() as connection:
        row = connection.execute(
            "SELECT email, password_hash FROM users WHERE id = %s::uuid AND deleted_at IS NULL FOR UPDATE",
            (user_id,),
        ).fetchone()
        if row is None:
            raise AccountError(404, "Không tìm thấy tài khoản.")
        if confirm_email.strip().lower() != row[0].lower():
            raise AccountError(400, "Email xác nhận không khớp với email tài khoản.")
        normalized_confirm_text = unicodedata.normalize("NFC", confirm_text).strip()
        if normalized_confirm_text != "XÓA":
            raise AccountError(400, "Chữ xác nhận không đúng.")
        if row[1] is not None and not verify_stored_password(password or "", row[1]):
            raise AccountError(400, "Mật khẩu không đúng.")
        running = connection.execute(
            """
            SELECT count(*) FROM ai_generations
            WHERE user_id = %s::uuid AND status IN ('queued', 'processing')
            """,
            (user_id,),
        ).fetchone()[0]
        if running:
            raise AccountError(409, "Bạn đang có yêu cầu tạo nội dung chưa xong. Hãy đợi hoàn tất rồi thử lại.")

        generation_ids = [
            item[0] for item in connection.execute(
                """
                UPDATE ai_generations SET hidden_at = CURRENT_TIMESTAMP
                WHERE user_id = %s::uuid AND hidden_at IS NULL
                RETURNING id::text
                """,
                (user_id,),
            ).fetchall()
        ]
        connection.execute(
            """
            DELETE FROM generation_assets
            WHERE generation_id IN (SELECT id FROM ai_generations WHERE user_id = %s::uuid)
            """,
            (user_id,),
        )
        website_ids = [
            item[0] for item in connection.execute(
                """
                UPDATE websites
                SET deleted_at = CURRENT_TIMESTAMP, status = 'unpublished',
                    slug = 'deleted-' || replace(id::text, '-', '')
                WHERE user_id = %s::uuid AND deleted_at IS NULL
                RETURNING id::text
                """,
                (user_id,),
            ).fetchall()
        ]
        connection.execute("DELETE FROM user_identities WHERE user_id = %s::uuid", (user_id,))
        connection.execute("DELETE FROM user_tokens WHERE user_id = %s::uuid", (user_id,))
        connection.execute(
            """
            UPDATE users
            SET email = 'deleted-' || replace(id::text, '-', '') || '@deleted.invalid',
                full_name = NULL, password_hash = NULL, email_verified_at = NULL,
                is_active = FALSE, deleted_at = CURRENT_TIMESTAMP,
                session_version = session_version + 1
            WHERE id = %s::uuid
            """,
            (user_id,),
        )

    # Files go only after the database changes are committed.
    for generation_id in generation_ids:
        shutil.rmtree(generations.STORAGE_DIR / "generations" / generation_id, ignore_errors=True)
    for website_id in website_ids:
        shutil.rmtree(generations.STORAGE_DIR / "sites" / website_id, ignore_errors=True)
    logger.info("Deleted account %s (%s generations, %s websites)", user_id, len(generation_ids), len(website_ids))
