"""Saved websites: immutable versions on disk and publishing at /s/{slug}/.

Each save writes a new bundle to storage/sites/{website_id}/v{n}/ and a
website_versions row (whose metadata holds the spec and theme), then points the
website at it. A published website always serves its current version.
"""

import logging
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from psycopg import Connection
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.services import generations
from app.services.site_builder import SiteSpec, Theme, build_bundle
from app.services.site_builder import render_site


logger = logging.getLogger(__name__)
MAX_SITES_PER_USER = 10
SLUG_PATTERN = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
PUBLIC_FILE_PATTERN = re.compile(r"^(index\.html|hero\.(png|jpg|webp))$")
IMAGE_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


class SiteError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _sites_dir() -> Path:
    # Read at call time so tests can point STORAGE_DIR elsewhere.
    return generations.STORAGE_DIR / "sites"


def validate_slug(slug: str) -> str:
    slug = slug.strip().lower()
    if not SLUG_PATTERN.match(slug):
        raise SiteError(
            400,
            "Đường dẫn chỉ gồm chữ thường không dấu, số và dấu gạch ngang (tối đa 63 ký tự).",
        )
    return slug


def resolve_hero_image(
    pool: ConnectionPool,
    user_id: str,
    spec: SiteSpec,
) -> tuple[bytes, str] | None:
    """Load the spec's hero image, which must be one of the user's own image assets."""
    if spec.hero_image is None:
        return None
    try:
        asset = generations.get_generation_asset(
            pool,
            user_id,
            str(spec.hero_image.generation_id),
            str(spec.hero_image.asset_id),
        )
    except FileNotFoundError as error:
        raise SiteError(410, "Ảnh hero không còn trên máy chủ. Hãy chọn ảnh khác.") from error
    if asset is None or asset[1] not in IMAGE_EXTENSIONS:
        raise SiteError(400, "Ảnh hero không hợp lệ. Hãy chọn một ảnh trong Thư viện của bạn.")
    path, content_type = asset
    return path.read_bytes(), IMAGE_EXTENSIONS[content_type]


def _write_bundle(directory: Path, files: dict[str, bytes]) -> int:
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        (directory / name).write_bytes(content)
    return sum(len(content) for content in files.values())


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _insert_version(
    connection: Connection,
    website_id: str,
    version_no: int,
    files: dict[str, bytes],
    spec: SiteSpec,
    theme: Theme,
    generation_id: str | None,
) -> tuple[str, Path]:
    version_id = str(uuid4())
    directory = _sites_dir() / website_id / f"v{version_no}"
    size = _write_bundle(directory, files)
    try:
        connection.execute(
            """
            INSERT INTO website_versions (
                id, website_id, generation_id, version_no, bundle_url, file_size_bytes, metadata
            )
            VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s)
            """,
            (
                version_id,
                website_id,
                generation_id,
                version_no,
                Path("sites", website_id, f"v{version_no}").as_posix(),
                size,
                Jsonb({"spec": spec.model_dump(mode="json"), "theme": theme.model_dump()}),
            ),
        )
    except Exception:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return version_id, directory


def _owned_generation_id(
    connection: Connection, user_id: str, generation_id: str | None
) -> str | None:
    if generation_id is None:
        return None
    row = connection.execute(
        "SELECT id::text FROM ai_generations WHERE id = %s::uuid AND user_id = %s::uuid",
        (generation_id, user_id),
    ).fetchone()
    return row[0] if row else None


def create_site(
    pool: ConnectionPool,
    user_id: str,
    name: str,
    slug: str,
    spec: SiteSpec,
    theme: Theme,
    generation_id: str | None,
) -> str:
    slug = validate_slug(slug)
    files = build_bundle(spec, theme, resolve_hero_image(pool, user_id, spec))
    website_id = str(uuid4())
    directory: Path | None = None
    try:
        with pool.connection() as connection:
            count = connection.execute(
                "SELECT count(*) FROM websites WHERE user_id = %s::uuid AND deleted_at IS NULL",
                (user_id,),
            ).fetchone()[0]
            if count >= MAX_SITES_PER_USER:
                raise SiteError(
                    409, f"Mỗi tài khoản được lưu tối đa {MAX_SITES_PER_USER} website."
                )
            # Drafts may have no version yet; version 1 is attached below in
            # the same transaction.
            connection.execute(
                """
                INSERT INTO websites (id, user_id, name, slug)
                VALUES (%s::uuid, %s::uuid, %s, %s)
                """,
                (website_id, user_id, name, slug),
            )
            created_id, directory = _insert_version(
                connection,
                website_id,
                1,
                files,
                spec,
                theme,
                _owned_generation_id(connection, user_id, generation_id),
            )
            connection.execute(
                "UPDATE websites SET current_version_id = %s::uuid WHERE id = %s::uuid",
                (created_id, website_id),
            )
    except UniqueViolation as error:
        if directory is not None:
            shutil.rmtree(directory.parent, ignore_errors=True)
        raise SiteError(409, "Đường dẫn này đã có người dùng. Hãy chọn đường dẫn khác.") from error
    except Exception:
        if directory is not None:
            shutil.rmtree(directory.parent, ignore_errors=True)
        raise
    return website_id


def add_version(
    pool: ConnectionPool,
    user_id: str,
    website_id: str,
    spec: SiteSpec,
    theme: Theme,
    generation_id: str | None,
) -> None:
    files = build_bundle(spec, theme, resolve_hero_image(pool, user_id, spec))
    directory: Path | None = None
    try:
        with pool.connection() as connection:
            row = connection.execute(
                """
                SELECT id FROM websites
                WHERE id = %s::uuid AND user_id = %s::uuid AND deleted_at IS NULL
                FOR UPDATE
                """,
                (website_id, user_id),
            ).fetchone()
            if row is None:
                raise SiteError(404, "Không tìm thấy website này.")
            version_no = connection.execute(
                "SELECT COALESCE(max(version_no), 0) + 1 FROM website_versions WHERE website_id = %s::uuid",
                (website_id,),
            ).fetchone()[0]
            version_id, directory = _insert_version(
                connection,
                website_id,
                version_no,
                files,
                spec,
                theme,
                _owned_generation_id(connection, user_id, generation_id),
            )
            connection.execute(
                "UPDATE websites SET current_version_id = %s::uuid WHERE id = %s::uuid",
                (version_id, website_id),
            )
    except Exception:
        if directory is not None:
            shutil.rmtree(directory, ignore_errors=True)
        raise


def set_published(pool: ConnectionPool, user_id: str, website_id: str, published: bool) -> None:
    with pool.connection() as connection:
        existing = connection.execute(
            "SELECT status FROM websites WHERE id = %s::uuid AND user_id = %s::uuid AND deleted_at IS NULL",
            (website_id, user_id),
        ).fetchone()
        if existing is None:
            raise SiteError(404, "Không tìm thấy website này.")
        if existing[0] == "suspended":
            raise SiteError(403, "Website đã bị quản trị viên gỡ xuất bản. Hãy liên hệ hỗ trợ nếu cần xem xét lại.")
        row = connection.execute(
            """
            UPDATE websites
            SET status = %s,
                published_at = CASE WHEN %s THEN CURRENT_TIMESTAMP ELSE published_at END
            WHERE id = %s::uuid AND user_id = %s::uuid AND deleted_at IS NULL
              AND status <> 'suspended'
            RETURNING id
            """,
            ("published" if published else "unpublished", published, website_id, user_id),
        ).fetchone()
    if row is None:
        raise SiteError(404, "Không tìm thấy website này.")


def admin_unpublish(pool: ConnectionPool, website_id: str, admin_id: str, reason: str) -> dict[str, object]:
    reason = reason.strip()
    if not reason:
        raise SiteError(400, "Vui lòng nhập lý do gỡ xuất bản.")
    with pool.connection() as connection:
        with connection.transaction():
            row = connection.execute(
                """UPDATE websites
                   SET status='suspended', admin_unpublished_at=CURRENT_TIMESTAMP,
                       admin_unpublished_by=%s::uuid, admin_unpublish_reason=%s,
                       updated_at=CURRENT_TIMESTAMP
                   WHERE id=%s::uuid AND deleted_at IS NULL AND status='published'
                   RETURNING id::text, name, slug, admin_unpublished_at""",
                (admin_id, reason, website_id),
            ).fetchone()
            if row is None:
                raise SiteError(409, "Website không còn ở trạng thái đã xuất bản.")
            connection.execute(
                """INSERT INTO admin_activity_logs(actor_user_id, action, entity, details)
                   VALUES (%s::uuid, 'unpublish', 'website', %s::jsonb)""",
                (admin_id, Jsonb({"website_id": row[0], "name": row[1], "slug": row[2], "reason": reason})),
            )
    return {"id": row[0], "name": row[1], "slug": row[2], "unpublished_at": _isoformat(row[3]), "reason": reason}


def generation_preview_for_admin(pool: ConnectionPool, generation_id: str) -> str | None:
    with pool.connection() as connection:
        row = connection.execute(
            """SELECT asset.id::text
               FROM ai_generations generation
               JOIN generation_assets asset ON asset.generation_id=generation.id
               WHERE generation.id=%s::uuid AND generation.type='website'
                 AND generation.status='completed' AND asset.asset_type='output'
                 AND asset.content_type='application/json'
               ORDER BY asset.position LIMIT 1""",
            (generation_id,),
        ).fetchone()
    if row is None:
        return None
    stored = generations.get_generation_asset_for_admin(pool, generation_id, row[0])
    if stored is None:
        return None
    payload = json.loads(stored[0].read_text(encoding="utf-8"))
    return render_site(SiteSpec.model_validate(payload["spec"]), Theme.model_validate(payload["theme"]))


def delete_site(pool: ConnectionPool, user_id: str, website_id: str) -> None:
    # Soft delete; free the slug so it can be used again.
    with pool.connection() as connection:
        row = connection.execute(
            """
            UPDATE websites
            SET deleted_at = CURRENT_TIMESTAMP, status = 'unpublished',
                slug = 'deleted-' || replace(id::text, '-', '')
            WHERE id = %s::uuid AND user_id = %s::uuid AND deleted_at IS NULL
            RETURNING id
            """,
            (website_id, user_id),
        ).fetchone()
    if row is None:
        raise SiteError(404, "Không tìm thấy website này.")


_SITE_COLUMNS = """
    w.id::text, w.name, w.slug, w.status, w.published_at, w.created_at, w.updated_at,
    v.version_no, v.created_at, v.metadata, v.generation_id::text
"""


def _serialize_site(row: tuple, include_content: bool) -> dict[str, object]:
    site = {
        "id": row[0],
        "name": row[1],
        "slug": row[2],
        "status": row[3],
        "published_at": _isoformat(row[4]),
        "created_at": _isoformat(row[5]),
        "updated_at": _isoformat(row[6]),
        "version_no": row[7],
        "version_created_at": _isoformat(row[8]),
        "public_path": f"/s/{row[2]}/",
    }
    metadata = row[9] if isinstance(row[9], dict) else {}
    if include_content:
        site["spec"] = metadata.get("spec")
        site["theme"] = metadata.get("theme")
        site["generation_id"] = row[10]
    else:
        site["hero_image"] = (metadata.get("spec") or {}).get("hero_image")
    return site


def list_sites(pool: ConnectionPool, user_id: str) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows = connection.execute(
            f"""
            SELECT {_SITE_COLUMNS}
            FROM websites AS w
            JOIN website_versions AS v ON v.id = w.current_version_id
            WHERE w.user_id = %s::uuid AND w.deleted_at IS NULL
            ORDER BY w.updated_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [_serialize_site(row, include_content=False) for row in rows]


def get_site(pool: ConnectionPool, user_id: str, website_id: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            f"""
            SELECT {_SITE_COLUMNS}
            FROM websites AS w
            JOIN website_versions AS v ON v.id = w.current_version_id
            WHERE w.id = %s::uuid AND w.user_id = %s::uuid AND w.deleted_at IS NULL
            """,
            (website_id, user_id),
        ).fetchone()
    return _serialize_site(row, include_content=True) if row else None


def _bundle_path(bundle_url: str, filename: str) -> Path | None:
    root = generations.STORAGE_DIR.resolve()
    path = (root / bundle_url / filename).resolve()
    try:
        path.relative_to(root / "sites")
    except ValueError:
        logger.error("Website bundle path escapes storage: %s/%s", bundle_url, filename)
        return None
    return path if path.is_file() else None


def published_file(pool: ConnectionPool, slug: str, filename: str) -> Path | None:
    if not SLUG_PATTERN.match(slug) or not PUBLIC_FILE_PATTERN.match(filename):
        return None
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT v.bundle_url
            FROM websites AS w
            JOIN website_versions AS v ON v.id = w.current_version_id
            WHERE w.slug = %s AND w.status = 'published' AND w.deleted_at IS NULL
            """,
            (slug,),
        ).fetchone()
    return _bundle_path(row[0], filename) if row else None


def site_bundle_files(pool: ConnectionPool, user_id: str, website_id: str) -> tuple[str, dict[str, bytes]] | None:
    """(slug, files) of the website's current version, for the owner's ZIP download."""
    with pool.connection() as connection:
        row = connection.execute(
            """
            SELECT w.slug, v.bundle_url
            FROM websites AS w
            JOIN website_versions AS v ON v.id = w.current_version_id
            WHERE w.id = %s::uuid AND w.user_id = %s::uuid AND w.deleted_at IS NULL
            """,
            (website_id, user_id),
        ).fetchone()
    if row is None:
        return None
    files: dict[str, bytes] = {}
    for name in ("index.html", "site.json", "hero.png", "hero.jpg", "hero.webp"):
        path = _bundle_path(row[1], name)
        if path is not None:
            files[name] = path.read_bytes()
    return row[0], files
