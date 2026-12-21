from collections.abc import Awaitable, Callable

import anyio
from fastapi import HTTPException, status
from psycopg import Error as PsycopgError
from psycopg_pool import ConnectionPool, PoolTimeout

from app.core.rate_limit import enforce, generation_limiter
from app.models.user import User
from app.services.generations import (
    GenerationLimitError,
    GenerationOutput,
    GenerationPersistenceError,
    InsufficientCreditsError,
    get_generation,
    start_generation,
)


async def start_generation_or_http_error(
    pool: ConnectionPool,
    user: User,
    generation_type: str,
    prompt: str,
    settings: dict[str, object],
    cost: int,
    produce: Callable[[], Awaitable[GenerationOutput]],
    request_id: str,
) -> dict[str, object]:
    """Charge credits, queue the job, and return the new generation (HTTP 202)."""
    enforce(
        generation_limiter,
        f"user:{user.id}",
        "Bạn đã gửi quá nhiều yêu cầu tạo nội dung. Vui lòng thử lại sau ít phút.",
    )
    try:
        started = await start_generation(
            pool,
            user.id,
            generation_type,
            prompt,
            settings,
            cost,
            produce,
            request_id,
        )
    except InsufficientCreditsError as error:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Bạn cần {error.required} credit cho yêu cầu này "
                f"nhưng chỉ còn {error.balance} credit."
            ),
        ) from error
    except GenerationLimitError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=error.detail,
        ) from error
    except GenerationPersistenceError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Không thể bắt đầu yêu cầu lúc này. Credit của bạn không bị trừ, vui lòng thử lại.",
        ) from error

    fallback = {
        "id": started.id,
        "type": generation_type,
        "prompt": prompt,
        "status": "queued",
        "cost_credits": cost,
        "settings": settings,
        "error_message": None,
        "assets": [],
    }
    try:
        generation = await anyio.to_thread.run_sync(get_generation, pool, user.id, started.id)
    except (PsycopgError, PoolTimeout):
        generation = None
    return {**(generation or fallback), "credits_balance": started.credits_balance}
