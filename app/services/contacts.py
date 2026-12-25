import anyio
from psycopg import Error as PsycopgError
from psycopg_pool import ConnectionPool, PoolTimeout


class ContactPersistenceError(Exception):
    pass


class ContactContextError(Exception):
    pass


def _insert_contact_message(
    pool: ConnectionPool,
    name: str,
    email: str,
    subject: str,
    message: str,
    user_id: str | None = None,
    generation_id: str | None = None,
    transaction_id: str | None = None,
) -> str:
    with pool.connection() as connection:
        if generation_id:
            valid = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM ai_generations WHERE id=%s::uuid AND user_id=%s::uuid)",
                (generation_id, user_id),
            ).fetchone()[0]
            if not valid:
                raise ContactContextError("Lượt tạo không thuộc tài khoản hiện tại.")
        if transaction_id:
            valid = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM transactions WHERE id=%s::uuid AND user_id=%s::uuid)",
                (transaction_id, user_id),
            ).fetchone()[0]
            if not valid:
                raise ContactContextError("Giao dịch không thuộc tài khoản hiện tại.")
        row = connection.execute(
            """
            INSERT INTO contact_messages (name, email, subject, message, user_id, generation_id, transaction_id)
            VALUES (%s, %s, %s, %s, %s::uuid, %s::uuid, %s::uuid)
            RETURNING id::text
            """,
            (name, email, subject, message, user_id, generation_id, transaction_id),
        ).fetchone()

    if row is None:
        raise ContactPersistenceError("The contact message insert returned no id.")
    return row[0]


async def save_contact_message(
    pool: ConnectionPool,
    name: str,
    email: str,
    subject: str,
    message: str,
    user_id: str | None = None,
    generation_id: str | None = None,
    transaction_id: str | None = None,
) -> str:
    try:
        return await anyio.to_thread.run_sync(
            _insert_contact_message,
            pool,
            name,
            email,
            subject,
            message,
            user_id,
            generation_id,
            transaction_id,
        )
    except (PsycopgError, PoolTimeout) as error:
        raise ContactPersistenceError("Could not save the contact message.") from error


def _list_contact_options(pool: ConnectionPool, user_id: str) -> dict[str, list[dict[str, object]]]:
    with pool.connection() as connection:
        generations = connection.execute(
            """SELECT id::text, type, status, created_at FROM ai_generations
               WHERE user_id=%s::uuid AND hidden_at IS NULL ORDER BY created_at DESC LIMIT 10""",
            (user_id,),
        ).fetchall()
        transactions = connection.execute(
            """SELECT id::text, amount, currency, status, created_at FROM transactions
               WHERE user_id=%s::uuid ORDER BY created_at DESC LIMIT 10""",
            (user_id,),
        ).fetchall()
    return {
        "generations": [{"id": row[0], "type": row[1], "status": row[2], "created_at": row[3].isoformat()} for row in generations],
        "transactions": [{"id": row[0], "amount": float(row[1]), "currency": row[2], "status": row[3], "created_at": row[4].isoformat()} for row in transactions],
    }


async def list_contact_options(pool: ConnectionPool, user_id: str) -> dict[str, list[dict[str, object]]]:
    return await anyio.to_thread.run_sync(_list_contact_options, pool, user_id)
