import logging
from typing import Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout

from app.core.dependencies import CurrentUser, DbPool
from app.services.generations import (
    GenerationBusyError,
    get_generation,
    get_generation_asset,
    hide_generation,
    list_generations,
)


router = APIRouter(prefix="/api/generations", tags=["generations"])
logger = logging.getLogger(__name__)
DATABASE_UNAVAILABLE = "Không thể truy cập dữ liệu đã lưu lúc này. Vui lòng thử lại."


@router.get("")
async def generation_history(
    user: CurrentUser,
    pool: DbPool,
    type: Literal["image", "video", "website"] | None = None,
    limit: int = Query(default=24, ge=1, le=60),
    before: UUID | None = None,
) -> dict[str, object]:
    try:
        items, next_before = await anyio.to_thread.run_sync(
            list_generations,
            pool,
            user.id,
            type,
            limit,
            str(before) if before else None,
        )
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not list generations")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    return {"items": items, "next_before": next_before}


@router.get("/{generation_id}")
async def generation_detail(
    generation_id: UUID,
    user: CurrentUser,
    pool: DbPool,
) -> dict[str, object]:
    try:
        generation = await anyio.to_thread.run_sync(
            get_generation,
            pool,
            user.id,
            str(generation_id),
        )
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not read a generation")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    if generation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy kết quả này.")
    return generation


@router.delete("/{generation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_generation(
    generation_id: UUID,
    user: CurrentUser,
    pool: DbPool,
) -> Response:
    try:
        found = await anyio.to_thread.run_sync(hide_generation, pool, user.id, str(generation_id))
    except GenerationBusyError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Kết quả này đang được tạo. Hãy đợi hoàn tất rồi xóa.",
        ) from error
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not delete a generation")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy kết quả này.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{generation_id}/assets/{asset_id}")
async def generation_asset(
    generation_id: UUID,
    asset_id: UUID,
    user: CurrentUser,
    pool: DbPool,
) -> FileResponse:
    try:
        asset = await anyio.to_thread.run_sync(
            get_generation_asset,
            pool,
            user.id,
            str(generation_id),
            str(asset_id),
        )
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not read generation asset metadata")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    except FileNotFoundError as error:
        logger.exception("A generation asset is missing from storage")
        raise HTTPException(
            status.HTTP_410_GONE,
            "Tệp kết quả không còn trên máy chủ.",
        ) from error

    if asset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy kết quả này.")

    asset_path, content_type = asset
    # Saved outputs never change; let the owner's browser cache them.
    return FileResponse(
        asset_path,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )
