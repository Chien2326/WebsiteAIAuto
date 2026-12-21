import logging
from typing import Annotated, Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field, field_validator

from app.core.dependencies import DbPool, require_admin
from app.models.user import User
from app.services import posts


router = APIRouter(tags=["posts"])
logger = logging.getLogger(__name__)
CurrentAdmin = Annotated[User, Depends(require_admin)]
Category = Literal["news", "guide", "update"]


class PostPayload(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=120)
    excerpt: str = Field(default="", max_length=400)
    cover_image_url: str = Field(default="", max_length=500)
    body: str = Field(min_length=1, max_length=50_000)
    category: Category = "news"
    status: Literal["draft", "published"] = "draft"

    @field_validator("title", "body")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Trường này không được để trống.")
        return value.strip()

    @field_validator("slug", "excerpt")
    @classmethod
    def strip(cls, value: str) -> str:
        return value.strip()

    @field_validator("cover_image_url")
    @classmethod
    def safe_cover_image_url(cls, value: str) -> str:
        value = value.strip()
        if value and not value.startswith(("/", "https://")):
            raise ValueError("Ảnh bìa cần dùng URL HTTPS hoặc đường dẫn nội bộ.")
        return value


async def _run(function, *args):
    try:
        return await anyio.to_thread.run_sync(function, *args)
    except posts.PostError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Post database operation failed")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Không thể tải bài viết lúc này."
        ) from error


# --- Public -----------------------------------------------------------------


@router.get("/api/posts")
async def published_posts(
    pool: DbPool,
    category: Category | None = None,
    limit: int = Query(default=9, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
) -> dict[str, object]:
    items, total = await _run(posts.list_published, pool, category, limit, offset, search)
    return {"items": items, "total": total}


@router.get("/api/posts/categories")
async def published_post_categories(pool: DbPool) -> dict[str, object]:
    return {"items": await _run(posts.published_categories, pool)}


@router.get("/api/posts/{slug}")
async def published_post(slug: str, pool: DbPool) -> dict[str, object]:
    post = await _run(posts.get_published, pool, slug)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy bài viết này.")
    return post


@router.get("/news/{slug}", include_in_schema=False)
async def old_post_url(slug: str, pool: DbPool) -> RedirectResponse:
    new_slug = await _run(posts.get_slug_redirect, pool, slug)
    if new_slug is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy bài viết này.")
    return RedirectResponse(url=f"/news/{new_slug}", status_code=status.HTTP_301_MOVED_PERMANENTLY)


# --- Admin ------------------------------------------------------------------


@router.get("/api/admin/posts")
async def all_posts(
    admin: CurrentAdmin,
    pool: DbPool,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
    category: Category | None = None,
    post_status: Literal["draft", "published"] | None = Query(default=None, alias="status"),
) -> dict[str, object]:
    items, total = await _run(posts.list_all, pool, limit, offset, search, category, post_status)
    return {"items": items, "total": total}


@router.get("/api/admin/posts/{post_id}")
async def any_post(post_id: UUID, admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    post = await _run(posts.get_any, pool, str(post_id))
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy bài viết này.")
    return post


@router.post("/api/admin/posts", status_code=status.HTTP_201_CREATED)
async def create_post(payload: PostPayload, admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    post_id = await _run(posts.save_post, pool, admin.id, None, payload.model_dump())
    return await _run(posts.get_any, pool, post_id)


@router.put("/api/admin/posts/{post_id}")
async def update_post(
    post_id: UUID, payload: PostPayload, admin: CurrentAdmin, pool: DbPool
) -> dict[str, object]:
    await _run(posts.save_post, pool, admin.id, str(post_id), payload.model_dump())
    return await _run(posts.get_any, pool, str(post_id))


@router.delete("/api/admin/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_post(post_id: UUID, admin: CurrentAdmin, pool: DbPool) -> Response:
    await _run(posts.delete_post, pool, str(post_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
