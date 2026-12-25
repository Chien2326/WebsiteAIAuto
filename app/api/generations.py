import logging
from typing import Literal
import json
from uuid import UUID

import anyio
from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout

from app.core.dependencies import CurrentUser, DbPool
from app.services.generations import (
    GenerationBusyError,
    cancel_generation_task,
    get_generation,
    get_generation_asset,
    hide_generation,
    list_generations,
)
from app.services.site_builder import SiteSpec, Theme, render_site
from app.services.watermark import watermark_image, watermark_video
from starlette.background import BackgroundTask


router = APIRouter(prefix="/api/generations", tags=["generations"])
logger = logging.getLogger(__name__)
DATABASE_UNAVAILABLE = "Không thể truy cập dữ liệu đã lưu lúc này. Vui lòng thử lại."


@router.get("/{generation_id}/assets/{asset_id}/poster")
async def generation_video_poster(
    generation_id: UUID,
    asset_id: UUID,
    user: CurrentUser,
    pool: DbPool,
) -> Response:
    try:
        asset = await anyio.to_thread.run_sync(
            get_generation_asset, pool, user.id, str(generation_id), str(asset_id)
        )
        if asset is None or asset[1] != "video/mp4":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy video.")
        import imageio_ffmpeg
        from PIL import Image

        frames = imageio_ffmpeg.read_frames(str(asset[0]), pix_fmt="rgb24")
        try:
            metadata = next(frames)
            width, height = metadata["size"]
            frame = next(frames)
        finally:
            frames.close()
        output = __import__("io").BytesIO()
        Image.frombytes("RGB", (width, height), frame).save(output, format="JPEG", quality=82)
    except FileNotFoundError as error:
        logger.exception("A video is missing while creating its poster")
        raise HTTPException(status.HTTP_410_GONE, "Video không tải được vì tệp đã bị xóa.") from error
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not create generated video poster")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Chưa thể tạo ảnh xem trước video.") from error
    return Response(output.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("")
async def generation_history(
    user: CurrentUser,
    pool: DbPool,
    type: Literal["image", "video", "website"] | None = None,
    status_filter: Literal["completed", "processing", "failed", "all"] = Query(default="completed", alias="status"),
    search: str | None = Query(default=None, max_length=200),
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
            None if status_filter == "all" else status_filter,
            search,
        )
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not list generations")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    return {"items": items, "next_before": next_before}


@router.get("/{generation_id}/preview", response_class=Response)
async def generation_website_preview(
    generation_id: UUID,
    user: CurrentUser,
    pool: DbPool,
) -> Response:
    """Render a saved website generation as script-free HTML for a sandboxed iframe."""
    try:
        generation = await anyio.to_thread.run_sync(get_generation, pool, user.id, str(generation_id))
        if generation is None or generation["type"] != "website" or generation["status"] != "completed":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy bản xem trước.")
        json_asset = next((asset for asset in generation["assets"] if asset["content_type"] == "application/json"), None)
        if json_asset is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bản xem trước không còn khả dụng.")
        stored = await anyio.to_thread.run_sync(
            get_generation_asset, pool, user.id, str(generation_id), json_asset["id"]
        )
        if stored is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bản xem trước không còn khả dụng.")
        site = json.loads(stored[0].read_text(encoding="utf-8"))
        html = render_site(SiteSpec.model_validate(site["spec"]), Theme.model_validate(site["theme"]))
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not render generation website preview")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.exception("Could not read generation website preview")
        raise HTTPException(status.HTTP_410_GONE, "Bản xem trước không còn khả dụng.") from error
    return Response(
        html,
        media_type="text/html",
        headers={
            "X-Frame-Options": "SAMEORIGIN",
            "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
        },
    )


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


@router.post("/{generation_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_generation(
    generation_id: UUID,
    user: CurrentUser,
    pool: DbPool,
) -> Response:
    try:
        generation = await anyio.to_thread.run_sync(
            get_generation,
            pool,
            user.id,
            str(generation_id),
        )
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not read a generation before cancellation")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    if generation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tác vụ này.")
    if generation["status"] not in ("queued", "processing"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Tác vụ này đã kết thúc.")
    if not await cancel_generation_task(str(generation_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Tác vụ không còn chạy trên máy chủ.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{generation_id}/assets/{asset_id}")
async def generation_asset(
    generation_id: UUID,
    asset_id: UUID,
    user: CurrentUser,
    pool: DbPool,
    download: bool = False,
) -> Response:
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
    if download and content_type and content_type.startswith("image/"):
        try:
            content = await anyio.to_thread.run_sync(watermark_image, asset_path, content_type)
        except Exception as error:
            logger.exception("Could not watermark generated image download")
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Chưa thể chuẩn bị ảnh có watermark.") from error
        return Response(
            content=content,
            media_type=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="WebAutoC9-{asset_path.name}"',
                "Cache-Control": "private, no-store",
            },
        )
    if download and content_type == "video/mp4":
        try:
            output_path = await anyio.to_thread.run_sync(watermark_video, asset_path)
        except Exception as error:
            logger.exception("Could not watermark generated video download")
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Chưa thể chuẩn bị video có watermark.") from error
        return FileResponse(
            output_path,
            media_type="video/mp4",
            filename=f"WebAutoC9-{asset_path.name}",
            headers={"Cache-Control": "private, no-store"},
            background=BackgroundTask(output_path.unlink, missing_ok=True),
        )
    # Saved outputs never change; let the owner's browser cache them.
    return FileResponse(
        asset_path,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )
