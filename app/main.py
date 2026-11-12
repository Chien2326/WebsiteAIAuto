import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import anyio
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import Error as PsycopgError
from psycopg_pool import ConnectionPool, PoolTimeout
from starlette.middleware.sessions import SessionMiddleware

from app.api.auth import router as auth_api_router
from app.api.contact import router as contact_api_router
from app.api.generations import router as generations_router
from app.api.image_gen import router as image_gen_router
from app.api.payments import router as payments_router
from app.api.sites import public_router as public_sites_router
from app.api.sites import router as sites_router
from app.api.video_gen import router as video_gen_router
from app.api.website_gen import router as website_gen_router
from app.core.config import AUTO_MIGRATE, DATABASE_URL, SESSION_HTTPS_ONLY, SESSION_SECRET
from app.database.connection import create_connection_pool
from app.migrate import migrate
from app.routers.admin import router as admin_router
from app.routers.pages import router as pages_router
from app.services.generations import recover_stale_generations, shutdown_jobs

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
STALE_RECOVERY_INTERVAL_SECONDS = 5 * 60
SESSION_MAX_AGE_SECONDS = 7 * 24 * 60 * 60
logger = logging.getLogger(__name__)


async def _recover_stale_generations_forever(pool: ConnectionPool) -> None:
    """Fail and refund generations left queued/processing by a stopped process."""
    while True:
        try:
            recovered = await recover_stale_generations(pool)
            if recovered:
                logger.warning("Refunded %s interrupted AI generations", recovered)
        except (PsycopgError, PoolTimeout):
            logger.exception("Could not recover interrupted AI generations")
        await asyncio.sleep(STALE_RECOVERY_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = create_connection_pool()
    app.state.db_pool = pool

    if pool is None:
        yield
        return

    if AUTO_MIGRATE:
        applied = await anyio.to_thread.run_sync(migrate, DATABASE_URL)
        if applied:
            logger.warning("Applied database migrations: %s", ", ".join(applied))
    await anyio.to_thread.run_sync(lambda: pool.open(wait=True, timeout=30))
    recovery_task = asyncio.create_task(_recover_stale_generations_forever(pool))
    try:
        yield
    finally:
        recovery_task.cancel()
        with suppress(asyncio.CancelledError):
            await recovery_task
        # Running generation jobs record themselves as failed and refund
        # before the pool closes.
        await shutdown_jobs()
        await anyio.to_thread.run_sync(pool.close)


app = FastAPI(
    title="WebAiAuto",
    description="Nền tảng AI tạo hình ảnh, video và website",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    same_site="lax",
    https_only=SESSION_HTTPS_ONLY,
    max_age=SESSION_MAX_AGE_SECONDS,
)


@app.get("/api/health", include_in_schema=False)
async def health(request: Request) -> JSONResponse:
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        return JSONResponse({"status": "ok", "database": "not configured"})

    def ping() -> None:
        with pool.connection(timeout=3) as connection:
            connection.execute("SELECT 1")

    try:
        await anyio.to_thread.run_sync(ping)
    except (PsycopgError, PoolTimeout):
        return JSONResponse({"status": "error", "database": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ok", "database": "ok"})


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.mount(
    "/assets",
    StaticFiles(directory=str(FRONTEND_DIST / "assets"), check_dir=False),
    name="frontend-assets",
)

app.include_router(auth_api_router)
app.include_router(contact_api_router)
app.include_router(generations_router)
app.include_router(image_gen_router)
app.include_router(video_gen_router)
app.include_router(website_gen_router)
app.include_router(sites_router)
app.include_router(payments_router)
app.include_router(public_sites_router)
app.include_router(admin_router)
# Must stay last: it contains the /api 404 fallback and the SPA catch-all.
app.include_router(pages_router)
