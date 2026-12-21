import logging
from typing import Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse, RedirectResponse, Response
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field, field_validator

from app.core.dependencies import CurrentUser, DbPool, VerifiedUser
from app.database.connection import get_connection_pool
from app.services import sites
from app.services.generations import asset_url
from app.services.site_builder import (
    SiteSpec,
    Theme,
    build_bundle,
    render_site,
    sample_spec,
    zip_bundle,
)


router = APIRouter(tags=["websites"])
public_router = APIRouter(include_in_schema=False)
logger = logging.getLogger(__name__)
DATABASE_UNAVAILABLE = "Không thể truy cập dữ liệu website lúc này. Vui lòng thử lại."
# Published pages are static HTML/CSS: allow nothing else to load or run.
PUBLIC_SITE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Cache-Control": "no-cache",
}


class SitePayload(BaseModel):
    spec: SiteSpec
    theme: Theme


class CreateSitePayload(SitePayload):
    name: str = Field(min_length=1, max_length=150)
    slug: str = Field(min_length=1, max_length=63)
    generation_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, name: str) -> str:
        name = name.strip()
        if not name:
            raise ValueError("Vui lòng nhập tên website.")
        return name


class VersionPayload(SitePayload):
    generation_id: UUID | None = None


class PublishPayload(BaseModel):
    published: bool


async def _run(function, *args):
    """Run a blocking sites call, turning its errors into HTTP responses."""
    try:
        return await anyio.to_thread.run_sync(function, *args)
    except sites.SiteError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Website database operation failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error


def _zip_response(content: bytes, slug: str) -> Response:
    return Response(
        content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{slug}.zip"'},
    )


# --- Editor helpers ------------------------------------------------------------


@router.get("/api/website/sample")
async def website_sample(
    user: CurrentUser,
    style: Literal["general", "culture", "coffee", "portfolio", "agency", "restaurant"] = "general",
    language: Literal["Tiếng Việt", "English"] = "Tiếng Việt",
) -> dict[str, object]:
    return {"spec": sample_spec(style, language).model_dump(mode="json")}


@router.post("/api/website/render")
async def website_render(payload: SitePayload, user: CurrentUser) -> dict[str, str]:
    image = payload.spec.hero_image
    src = asset_url(str(image.generation_id), str(image.asset_id)) if image else None
    return {"html": render_site(payload.spec, payload.theme, src)}


@router.post("/api/website/export")
async def website_export(payload: SitePayload, user: CurrentUser, pool: DbPool) -> Response:
    hero = await _run(sites.resolve_hero_image, pool, user.id, payload.spec)
    files = build_bundle(payload.spec, payload.theme, hero)
    return _zip_response(zip_bundle(files), "website")


# --- Saved websites ----------------------------------------------------------------


@router.get("/api/sites")
async def list_sites(user: CurrentUser, pool: DbPool) -> dict[str, object]:
    return {
        "items": await _run(sites.list_sites, pool, user.id),
        "max_sites": sites.MAX_SITES_PER_USER,
    }


@router.post("/api/sites", status_code=status.HTTP_201_CREATED)
async def create_site(payload: CreateSitePayload, user: CurrentUser, pool: DbPool) -> dict[str, object]:
    website_id = await _run(
        sites.create_site,
        pool,
        user.id,
        payload.name,
        payload.slug,
        payload.spec,
        payload.theme,
        str(payload.generation_id) if payload.generation_id else None,
    )
    return await _run(sites.get_site, pool, user.id, website_id)


@router.get("/api/sites/{website_id}")
async def get_site(website_id: UUID, user: CurrentUser, pool: DbPool) -> dict[str, object]:
    site = await _run(sites.get_site, pool, user.id, str(website_id))
    if site is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy website này.")
    return site


@router.post("/api/sites/{website_id}/versions")
async def save_version(
    website_id: UUID,
    payload: VersionPayload,
    user: CurrentUser,
    pool: DbPool,
) -> dict[str, object]:
    await _run(
        sites.add_version,
        pool,
        user.id,
        str(website_id),
        payload.spec,
        payload.theme,
        str(payload.generation_id) if payload.generation_id else None,
    )
    return await _run(sites.get_site, pool, user.id, str(website_id))


@router.post("/api/sites/{website_id}/publish")
async def publish_site(
    website_id: UUID,
    payload: PublishPayload,
    user: VerifiedUser,
    pool: DbPool,
) -> dict[str, object]:
    await _run(sites.set_published, pool, user.id, str(website_id), payload.published)
    return await _run(sites.get_site, pool, user.id, str(website_id))


@router.delete("/api/sites/{website_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_site(website_id: UUID, user: CurrentUser, pool: DbPool) -> Response:
    await _run(sites.delete_site, pool, user.id, str(website_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/sites/{website_id}/download")
async def download_site(website_id: UUID, user: CurrentUser, pool: DbPool) -> Response:
    bundle = await _run(sites.site_bundle_files, pool, user.id, str(website_id))
    if bundle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy website này.")
    slug, files = bundle
    return _zip_response(zip_bundle(files), slug)


# --- Public pages --------------------------------------------------------------------


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy website này.")


@public_router.get("/s/{slug}")
async def public_site_redirect(slug: str) -> RedirectResponse:
    # Relative asset paths (hero.jpg) need the trailing slash.
    return RedirectResponse(f"/s/{slug}/", status_code=status.HTTP_308_PERMANENT_REDIRECT)


@public_router.get("/s/{slug}/")
@public_router.get("/s/{slug}/{filename}")
async def public_site_file(request: Request, slug: str, filename: str = "index.html") -> FileResponse:
    pool = get_connection_pool(request)
    if pool is None:
        raise _not_found()
    try:
        path = await anyio.to_thread.run_sync(sites.published_file, pool, slug, filename)
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Could not load a published website")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_UNAVAILABLE) from error
    if path is None:
        raise _not_found()
    return FileResponse(path, headers=PUBLIC_SITE_HEADERS)


@public_router.get("/s/{slug}/{rest:path}")
async def public_site_unknown(slug: str, rest: str) -> None:
    # Nested or encoded paths are never part of a site; don't fall through to the SPA.
    raise _not_found()
