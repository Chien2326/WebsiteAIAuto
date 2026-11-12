"""AI generation jobs: reserve credits, run the provider in the background, then complete or refund.

Lifecycle of one generation (the database row is the source of truth):

  queued      credits debited, spend ledger row written (one transaction)
  processing  a provider slot was acquired; the provider call is running
  completed   files written, assets inserted, unused credits refunded
  failed      error recorded and the whole cost refunded (at most once)

Jobs run as asyncio tasks in the web process. If the process stops, the job's
row stays queued/processing and recover_stale_generations fails and refunds it.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import anyio
from psycopg import Connection
from psycopg import Error as PsycopgError
from psycopg_pool import ConnectionPool, PoolTimeout

from app.services.ai_errors import AIProviderError


logger = logging.getLogger(__name__)
STORAGE_DIR = Path(__file__).resolve().parents[2] / "storage"

PROCESSING_STALE_MINUTES = 15
QUEUED_STALE_MINUTES = 30
MAX_CONCURRENT_GENERATIONS = 3
MAX_CONCURRENT_VIDEO_GENERATIONS = 1
# Provider calls allowed at once in this process, per type; others wait 'queued'.
PROVIDER_SLOTS = {"image": 4, "video": 2, "website": 4}
SPEND_TYPES = {
    "image": "spend_image",
    "video": "spend_video",
    "website": "spend_website",
}
UNEXPECTED_ERROR_MESSAGE = "Đã xảy ra lỗi không mong muốn khi tạo nội dung."
SAVE_ERROR_MESSAGE = "Không thể lưu kết quả vào hệ thống."
INTERRUPTED_MESSAGE = "Yêu cầu bị gián đoạn trước khi hoàn tất."


@dataclass(frozen=True)
class GenerationAsset:
    filename: str
    content_type: str
    content: bytes


@dataclass(frozen=True)
class GenerationOutput:
    assets: tuple[GenerationAsset, ...]
    # Credits to return because only part of the request was produced.
    refund_credits: int = 0


@dataclass(frozen=True)
class ReservedGeneration:
    id: str
    user_id: str
    cost: int


@dataclass(frozen=True)
class StartedGeneration:
    id: str
    credits_balance: int


class GenerationPersistenceError(Exception):
    pass


class InsufficientCreditsError(Exception):
    def __init__(self, required: int, balance: int) -> None:
        super().__init__(f"Required {required} credits, balance is {balance}.")
        self.required = required
        self.balance = balance


class GenerationLimitError(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def _validate_assets(assets: tuple[GenerationAsset, ...]) -> None:
    if not assets:
        raise ValueError("A completed generation must contain at least one asset.")
    if any(
        not asset.filename
        or asset.filename in {".", ".."}
        or "/" in asset.filename
        or "\\" in asset.filename
        for asset in assets
    ):
        raise ValueError("Generation asset filenames must be plain filenames.")
    if len({asset.filename for asset in assets}) != len(assets):
        raise ValueError("Generation asset filenames must be unique.")


def _refund(
    connection: Connection,
    user_id: str,
    generation_id: str,
    amount: int,
    description: str,
) -> None:
    connection.execute(
        "UPDATE users SET credits_balance = credits_balance + %s WHERE id = %s::uuid",
        (amount, user_id),
    )
    connection.execute(
        """
        INSERT INTO credit_transactions (
            user_id, amount, type, description, generation_id, idempotency_key
        )
        VALUES (%s::uuid, %s, 'generation_refund', %s, %s::uuid, %s)
        """,
        (user_id, amount, description, generation_id, f"refund:{generation_id}"),
    )


# --- Database steps (blocking; run in a worker thread) ----------------------


def _reserve_generation(
    pool: ConnectionPool,
    user_id: str,
    generation_type: str,
    prompt: str,
    settings: dict[str, object],
    cost: int,
) -> tuple[ReservedGeneration, int]:
    generation_id = str(uuid4())
    # pool.connection() commits on success and rolls back on any exception.
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT credits_balance FROM users
            WHERE id = %s::uuid AND deleted_at IS NULL AND is_active
            FOR UPDATE
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            raise GenerationPersistenceError("The user account is not available.")
        balance = row[0]
        if balance < cost:
            raise InsufficientCreditsError(cost, balance)

        # The user row lock above serializes this check per user.
        running = connection.execute(
            """
            SELECT count(*), count(*) FILTER (WHERE type = 'video')
            FROM ai_generations
            WHERE user_id = %s::uuid
              AND status IN ('queued', 'processing')
              AND created_at > CURRENT_TIMESTAMP - make_interval(mins => %s)
            """,
            (user_id, QUEUED_STALE_MINUTES),
        ).fetchone()
        running_total, running_videos = running if running else (0, 0)
        if generation_type == "video" and running_videos >= MAX_CONCURRENT_VIDEO_GENERATIONS:
            raise GenerationLimitError(
                "Bạn đang có một video đang được tạo. Vui lòng đợi video đó hoàn tất."
            )
        if running_total >= MAX_CONCURRENT_GENERATIONS:
            raise GenerationLimitError(
                "Bạn đang có quá nhiều yêu cầu đang xử lý. Vui lòng đợi rồi thử lại."
            )

        connection.execute(
            "UPDATE users SET credits_balance = credits_balance - %s WHERE id = %s::uuid",
            (cost, user_id),
        )
        connection.execute(
            """
            INSERT INTO ai_generations (
                id, user_id, type, prompt, status, cost_credits, settings
            )
            VALUES (%s::uuid, %s::uuid, %s, %s, 'queued', %s, %s::jsonb)
            """,
            (
                generation_id,
                user_id,
                generation_type,
                prompt,
                cost,
                json.dumps(settings, ensure_ascii=False),
            ),
        )
        connection.execute(
            """
            INSERT INTO credit_transactions (
                user_id, amount, type, description, generation_id, idempotency_key
            )
            VALUES (%s::uuid, %s, %s, %s, %s::uuid, %s)
            """,
            (
                user_id,
                -cost,
                SPEND_TYPES[generation_type],
                f"AI {generation_type} generation",
                generation_id,
                f"spend:{generation_id}",
            ),
        )
    return ReservedGeneration(id=generation_id, user_id=user_id, cost=cost), balance - cost


def _mark_processing(pool: ConnectionPool, reserved: ReservedGeneration) -> bool:
    with pool.connection() as connection:
        row = connection.execute(
            """
            UPDATE ai_generations
            SET status = 'processing', started_at = CURRENT_TIMESTAMP
            WHERE id = %s::uuid AND status = 'queued'
            RETURNING id
            """,
            (reserved.id,),
        ).fetchone()
    return row is not None


def _cleanup_generation_files(directory: Path, paths: list[Path]) -> None:
    for path in reversed(paths):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not remove incomplete generation asset %s", path)
    try:
        directory.rmdir()
    except FileNotFoundError:
        pass
    except OSError:
        logger.exception("Could not remove incomplete generation directory %s", directory)


def _complete_generation(
    pool: ConnectionPool,
    reserved: ReservedGeneration,
    output: GenerationOutput,
) -> tuple[str, ...]:
    refund = min(max(output.refund_credits, 0), reserved.cost)
    asset_ids = tuple(str(uuid4()) for _ in output.assets)
    generation_dir = STORAGE_DIR / "generations" / reserved.id
    written_paths: list[Path] = []
    records: list[tuple[str, str, str, int, int]] = []
    directory_created = False

    try:
        generation_dir.mkdir(parents=True, exist_ok=False)
        directory_created = True
        for position, (asset, asset_id) in enumerate(
            zip(output.assets, asset_ids, strict=True)
        ):
            path = generation_dir / asset.filename
            written_paths.append(path)
            path.write_bytes(asset.content)
            storage_url = Path("generations", reserved.id, asset.filename).as_posix()
            records.append(
                (asset_id, storage_url, asset.content_type, len(asset.content), position)
            )

        with pool.connection() as connection:
            for asset_id, storage_url, content_type, file_size, position in records:
                connection.execute(
                    """
                    INSERT INTO generation_assets (
                        id, generation_id, asset_type, storage_url, content_type,
                        file_size_bytes, position
                    )
                    VALUES (%s::uuid, %s::uuid, 'output', %s, %s, %s, %s)
                    """,
                    (
                        asset_id,
                        reserved.id,
                        storage_url,
                        content_type,
                        file_size,
                        position,
                    ),
                )
            updated = connection.execute(
                """
                UPDATE ai_generations
                SET status = 'completed', cost_credits = %s,
                    completed_at = CURRENT_TIMESTAMP
                WHERE id = %s::uuid AND status = 'processing'
                RETURNING id
                """,
                (reserved.cost - refund, reserved.id),
            ).fetchone()
            if updated is None:
                # Already failed (and refunded) by stale recovery; do not keep it.
                raise GenerationPersistenceError("The generation is no longer processing.")
            if refund > 0:
                _refund(
                    connection,
                    reserved.user_id,
                    reserved.id,
                    refund,
                    "Unused credits for a partially completed generation",
                )
    except (OSError, PsycopgError, PoolTimeout, GenerationPersistenceError) as error:
        if directory_created:
            _cleanup_generation_files(generation_dir, written_paths)
        logger.exception("Could not persist AI generation %s", reserved.id)
        raise GenerationPersistenceError(SAVE_ERROR_MESSAGE) from error

    return asset_ids


def _fail_generation(
    pool: ConnectionPool,
    reserved: ReservedGeneration,
    error_message: str,
) -> None:
    with pool.connection() as connection:
        row = connection.execute(
            """
            UPDATE ai_generations
            SET status = 'failed', error_message = %s, completed_at = CURRENT_TIMESTAMP
            WHERE id = %s::uuid AND status IN ('queued', 'processing')
            RETURNING cost_credits
            """,
            (error_message[:2000] or UNEXPECTED_ERROR_MESSAGE, reserved.id),
        ).fetchone()
        if row is not None and row[0] > 0:
            _refund(
                connection,
                reserved.user_id,
                reserved.id,
                row[0],
                "Refund for a failed generation",
            )


def _recover_stale_generations(pool: ConnectionPool) -> int:
    with pool.connection() as connection:
        rows = connection.execute(
            """
            UPDATE ai_generations
            SET status = 'failed', error_message = %s, completed_at = CURRENT_TIMESTAMP
            WHERE (status = 'processing'
                   AND started_at <= CURRENT_TIMESTAMP - make_interval(mins => %s))
               OR (status = 'queued'
                   AND created_at <= CURRENT_TIMESTAMP - make_interval(mins => %s))
            RETURNING id::text, user_id::text, cost_credits
            """,
            (INTERRUPTED_MESSAGE, PROCESSING_STALE_MINUTES, QUEUED_STALE_MINUTES),
        ).fetchall()
        for generation_id, user_id, cost in rows:
            if cost > 0:
                _refund(
                    connection,
                    user_id,
                    generation_id,
                    cost,
                    "Refund for an interrupted generation",
                )
    return len(rows)


async def recover_stale_generations(pool: ConnectionPool) -> int:
    return await anyio.to_thread.run_sync(_recover_stale_generations, pool)


# --- Background job runner ---------------------------------------------------

_provider_slots: dict[str, asyncio.Semaphore] = {}
_running_jobs: set[asyncio.Task] = set()


def _slot(generation_type: str) -> asyncio.Semaphore:
    if generation_type not in _provider_slots:
        _provider_slots[generation_type] = asyncio.Semaphore(PROVIDER_SLOTS[generation_type])
    return _provider_slots[generation_type]


async def _fail_quietly(pool: ConnectionPool, reserved: ReservedGeneration, message: str) -> None:
    # Shielded so a cancelled job (e.g. at shutdown) still records the refund.
    with anyio.CancelScope(shield=True):
        try:
            await anyio.to_thread.run_sync(_fail_generation, pool, reserved, message)
        except (PsycopgError, PoolTimeout):
            # The row stays queued/processing and stale recovery refunds it.
            logger.exception("Could not mark generation %s as failed", reserved.id)


async def _execute(
    pool: ConnectionPool,
    reserved: ReservedGeneration,
    generation_type: str,
    produce: Callable[[], Awaitable[GenerationOutput]],
) -> None:
    try:
        async with _slot(generation_type):
            if not await anyio.to_thread.run_sync(_mark_processing, pool, reserved):
                return  # already failed by stale recovery
            output = await produce()
            _validate_assets(output.assets)
            await anyio.to_thread.run_sync(_complete_generation, pool, reserved, output)
    except AIProviderError as error:
        logger.warning("AI generation %s failed: %s", reserved.id, error.detail)
        await _fail_quietly(pool, reserved, error.detail)
    except GenerationPersistenceError:
        await _fail_quietly(pool, reserved, SAVE_ERROR_MESSAGE)
    except asyncio.CancelledError:
        await _fail_quietly(pool, reserved, INTERRUPTED_MESSAGE)
        raise
    except Exception:
        logger.exception("Unexpected error in AI generation %s", reserved.id)
        await _fail_quietly(pool, reserved, UNEXPECTED_ERROR_MESSAGE)


async def start_generation(
    pool: ConnectionPool,
    user_id: str,
    generation_type: str,
    prompt: str,
    settings: dict[str, object],
    cost: int,
    produce: Callable[[], Awaitable[GenerationOutput]],
) -> StartedGeneration:
    """Charge `cost` credits and run `produce` in the background.

    Raises InsufficientCreditsError, GenerationLimitError or
    GenerationPersistenceError before anything is charged. Afterwards, every
    failure is recorded on the generation and its credits are refunded.
    """
    if generation_type not in SPEND_TYPES:
        raise ValueError(f"Unknown generation type: {generation_type}")
    if cost <= 0:
        raise ValueError("A generation must cost at least one credit.")

    try:
        reserved, balance = await anyio.to_thread.run_sync(
            _reserve_generation,
            pool,
            user_id,
            generation_type,
            prompt,
            settings,
            cost,
        )
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not reserve credits for a %s generation", generation_type)
        raise GenerationPersistenceError("Không thể giữ credit cho yêu cầu này.") from error

    task = asyncio.create_task(
        _execute(pool, reserved, generation_type, produce),
        name=f"generation-{reserved.id}",
    )
    _running_jobs.add(task)
    task.add_done_callback(_running_jobs.discard)
    return StartedGeneration(id=reserved.id, credits_balance=balance)


async def wait_for_jobs() -> None:
    """Wait for every running job (used by tests)."""
    while _running_jobs:
        await asyncio.gather(*list(_running_jobs), return_exceptions=True)


async def shutdown_jobs() -> None:
    """Cancel running jobs; each records itself as failed and refunds."""
    for task in list(_running_jobs):
        task.cancel()
    await asyncio.gather(*list(_running_jobs), return_exceptions=True)


# --- Reading generations -----------------------------------------------------


class GenerationBusyError(Exception):
    pass


def hide_generation(pool: ConnectionPool, user_id: str, generation_id: str) -> bool:
    """Remove a finished generation from the user's library and delete its files.

    The row stays (the credit ledger references it) but is hidden everywhere.
    Returns False if it does not exist; raises GenerationBusyError while running.
    """
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT status FROM ai_generations
            WHERE id = %s::uuid AND user_id = %s::uuid AND hidden_at IS NULL
            FOR UPDATE
            """,
            (generation_id, user_id),
        ).fetchone()
        if row is None:
            return False
        if row[0] in ("queued", "processing"):
            raise GenerationBusyError(generation_id)
        connection.execute(
            "UPDATE ai_generations SET hidden_at = CURRENT_TIMESTAMP WHERE id = %s::uuid",
            (generation_id,),
        )
        connection.execute(
            "DELETE FROM generation_assets WHERE generation_id = %s::uuid", (generation_id,)
        )
    # Files go only after the rows are committed.
    directory = STORAGE_DIR / "generations" / generation_id
    if directory.is_dir():
        for path in directory.iterdir():
            try:
                path.unlink()
            except OSError:
                logger.exception("Could not delete generation file %s", path)
        try:
            directory.rmdir()
        except OSError:
            logger.exception("Could not delete generation directory %s", directory)
    return True


def asset_url(generation_id: str, asset_id: str) -> str:
    return f"/api/generations/{generation_id}/assets/{asset_id}"


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


_GENERATION_COLUMNS = """
    id::text, type, prompt, status, cost_credits, settings, error_message,
    created_at, started_at, completed_at
"""


def _serialize_rows(connection: Connection, rows: list[tuple]) -> list[dict[str, object]]:
    ids = [row[0] for row in rows]
    assets: dict[str, list[dict[str, object]]] = {generation_id: [] for generation_id in ids}
    if ids:
        for generation_id, asset_id, content_type in connection.execute(
            """
            SELECT generation_id::text, id::text, content_type
            FROM generation_assets
            WHERE generation_id = ANY(%s::uuid[]) AND asset_type = 'output'
            ORDER BY generation_id, position
            """,
            (ids,),
        ).fetchall():
            assets[generation_id].append(
                {
                    "id": asset_id,
                    "url": asset_url(generation_id, asset_id),
                    "content_type": content_type,
                }
            )
    return [
        {
            "id": row[0],
            "type": row[1],
            "prompt": row[2],
            "status": row[3],
            "cost_credits": row[4],
            "settings": row[5] if isinstance(row[5], dict) else {},
            "error_message": row[6],
            "created_at": _isoformat(row[7]),
            "started_at": _isoformat(row[8]),
            "completed_at": _isoformat(row[9]),
            "assets": assets[row[0]],
        }
        for row in rows
    ]


def get_generation(
    pool: ConnectionPool,
    user_id: str,
    generation_id: str,
) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            f"""
            SELECT {_GENERATION_COLUMNS}
            FROM ai_generations
            WHERE id = %s::uuid AND user_id = %s::uuid AND hidden_at IS NULL
            """,
            (generation_id, user_id),
        ).fetchone()
        if row is None:
            return None
        generation = _serialize_rows(connection, [row])[0]
        balance = connection.execute(
            "SELECT credits_balance FROM users WHERE id = %s::uuid",
            (user_id,),
        ).fetchone()
    generation["credits_balance"] = balance[0] if balance else None
    return generation


def list_generations(
    pool: ConnectionPool,
    user_id: str,
    generation_type: str | None,
    limit: int,
    before_id: str | None,
) -> tuple[list[dict[str, object]], str | None]:
    """Newest first. Returns (page, id to pass as before_id for the next page)."""
    conditions = ["user_id = %s::uuid", "hidden_at IS NULL"]
    params: list[object] = [user_id]
    if generation_type is not None:
        conditions.append("type = %s")
        params.append(generation_type)
    if before_id is not None:
        conditions.append(
            """(created_at, id) < (
                SELECT created_at, id FROM ai_generations
                WHERE id = %s::uuid AND user_id = %s::uuid
            )"""
        )
        params.extend([before_id, user_id])
    params.append(limit + 1)

    with pool.connection() as connection:
        rows = connection.execute(
            f"""
            SELECT {_GENERATION_COLUMNS}
            FROM ai_generations
            WHERE {" AND ".join(conditions)}
            ORDER BY created_at DESC, id DESC
            LIMIT %s
            """,
            tuple(params),
        ).fetchall()
        page = _serialize_rows(connection, rows[:limit])
    next_before = page[-1]["id"] if len(rows) > limit else None
    return page, next_before


def get_generation_asset(
    pool: ConnectionPool,
    user_id: str,
    generation_id: str,
    asset_id: str,
) -> tuple[Path, str | None] | None:
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT asset.storage_url, asset.content_type
            FROM generation_assets AS asset
            JOIN ai_generations AS generation
                ON generation.id = asset.generation_id
            WHERE generation.id = %s::uuid
              AND asset.id = %s::uuid
              AND generation.user_id = %s::uuid
              AND generation.hidden_at IS NULL
            """,
            (generation_id, asset_id, user_id),
        ).fetchone()

    if row is None:
        return None

    storage_root = STORAGE_DIR.resolve()
    asset_path = (storage_root / row[0]).resolve()
    try:
        asset_path.relative_to(storage_root)
    except ValueError:
        logger.error("Generation asset path escapes storage root: %s", row[0])
        return None
    if not asset_path.is_file():
        raise FileNotFoundError(f"Stored generation asset is missing: {asset_path}")
    return asset_path, row[1]
