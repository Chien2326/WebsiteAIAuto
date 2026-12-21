"""News and guide posts."""

import math
import re
from datetime import datetime

from psycopg.errors import UniqueViolation
from psycopg_pool import ConnectionPool


SLUG_PATTERN = re.compile(r"^[a-z0-9]([a-z0-9-]{0,118}[a-z0-9])?$")
WORDS_PER_MINUTE = 200


class PostError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _reading_minutes(body: str) -> int:
    return max(1, math.ceil(len(body.split()) / WORDS_PER_MINUTE))


_SUMMARY = "id::text, slug, title, excerpt, category, status, published_at, updated_at, body, cover_image_url"


def _summary(row: tuple) -> dict[str, object]:
    return {
        "id": row[0],
        "slug": row[1],
        "title": row[2],
        "excerpt": row[3],
        "category": row[4],
        "status": row[5],
        "published_at": _iso(row[6]),
        "updated_at": _iso(row[7]),
        "reading_minutes": _reading_minutes(row[8]),
        "cover_image_url": row[9],
    }


def list_published(
    pool: ConnectionPool, category: str | None, limit: int, offset: int, search: str | None = None
) -> tuple[list[dict[str, object]], int]:
    query = (search or "").strip()
    pattern = f"%{query}%"
    with pool.connection() as connection:
        total = connection.execute(
            """
            SELECT count(*) FROM posts
            WHERE status = 'published'
              AND (%s::text IS NULL OR category = %s)
              AND (%s = '' OR title ILIKE %s OR excerpt ILIKE %s)
            """,
            (category, category, query, pattern, pattern),
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT {_SUMMARY} FROM posts
            WHERE status = 'published'
              AND (%s::text IS NULL OR category = %s)
              AND (%s = '' OR title ILIKE %s OR excerpt ILIKE %s)
            ORDER BY published_at DESC
            LIMIT %s OFFSET %s
            """,
            (category, category, query, pattern, pattern, limit, offset),
        ).fetchall()
    return [_summary(row) for row in rows], total


def published_categories(pool: ConnectionPool) -> list[dict[str, object]]:
    with pool.connection() as connection:
        rows = connection.execute(
            """SELECT category, count(*) FROM posts
               WHERE status = 'published' GROUP BY category ORDER BY category"""
        ).fetchall()
    return [{"category": row[0], "count": row[1]} for row in rows]


def get_published(pool: ConnectionPool, slug: str) -> dict[str, object] | None:
    if not SLUG_PATTERN.match(slug):
        return None
    with pool.connection() as connection:
        row = connection.execute(
            f"SELECT {_SUMMARY} FROM posts WHERE slug = %s AND status = 'published'",
            (slug,),
        ).fetchone()
        if row is None:
            return None
        related = connection.execute(
            f"""
            SELECT {_SUMMARY} FROM posts
            WHERE status = 'published' AND id <> %s::uuid
            ORDER BY (category = %s) DESC, published_at DESC
            LIMIT 3
            """,
            (row[0], row[4]),
        ).fetchall()
    post = _summary(row)
    post["body"] = row[8]
    post["related"] = [_summary(item) for item in related]
    return post


def list_all(
    pool: ConnectionPool, limit: int, offset: int,
    search: str | None = None, category: str | None = None, status: str | None = None,
) -> tuple[list[dict[str, object]], int]:
    query = (search or "").strip()
    pattern = f"%{query}%"
    with pool.connection() as connection:
        filters = "(%s = '' OR title ILIKE %s) AND (%s::text IS NULL OR category = %s) AND (%s::text IS NULL OR status = %s)"
        params = (query, pattern, category, category, status, status)
        total = connection.execute(f"SELECT count(*) FROM posts WHERE {filters}", params).fetchone()[0]
        rows = connection.execute(
            f"SELECT {_SUMMARY} FROM posts WHERE {filters} ORDER BY COALESCE(published_at, created_at) DESC LIMIT %s OFFSET %s",
            (*params, limit, offset),
        ).fetchall()
    return [_summary(row) for row in rows], total


def get_slug_redirect(pool: ConnectionPool, slug: str) -> str | None:
    if not SLUG_PATTERN.match(slug):
        return None
    with pool.connection() as connection:
        row = connection.execute(
            "SELECT p.slug FROM post_slug_redirects r JOIN posts p ON p.id = r.post_id "
            "WHERE r.old_slug = %s AND p.status = 'published'", (slug,)
        ).fetchone()
    return row[0] if row else None


def get_any(pool: ConnectionPool, post_id: str) -> dict[str, object] | None:
    with pool.connection() as connection:
        row = connection.execute(
            f"SELECT {_SUMMARY} FROM posts WHERE id = %s::uuid", (post_id,)
        ).fetchone()
    if row is None:
        return None
    post = _summary(row)
    post["body"] = row[8]
    return post


def save_post(
    pool: ConnectionPool,
    author_id: str,
    post_id: str | None,
    data: dict[str, object],
) -> str:
    """Create (post_id None) or update a post; returns its id."""
    if not SLUG_PATTERN.match(str(data["slug"])):
        raise PostError(400, "Đường dẫn chỉ gồm chữ thường không dấu, số và dấu gạch ngang.")
    published = data["status"] == "published"
    try:
        with pool.connection() as connection:
            if post_id is None:
                row = connection.execute(
                    """
                    INSERT INTO posts (slug, title, excerpt, body, category, status, published_at, author_id, cover_image_url)
                    VALUES (%s, %s, %s, %s, %s, %s,
                            CASE WHEN %s THEN CURRENT_TIMESTAMP END, %s::uuid, %s)
                    RETURNING id::text
                    """,
                    (data["slug"], data["title"], data["excerpt"], data["body"],
                     data["category"], data["status"], published, author_id, data.get("cover_image_url") or None),
                ).fetchone()
            else:
                previous = connection.execute(
                    "SELECT slug FROM posts WHERE id = %s::uuid FOR UPDATE", (post_id,)
                ).fetchone()
                if previous is None:
                    raise PostError(404, "Post not found.")
                if previous[0] != data["slug"]:
                    connection.execute(
                        "INSERT INTO post_slug_redirects (old_slug, post_id) VALUES (%s, %s::uuid) "
                        "ON CONFLICT (old_slug) DO UPDATE SET post_id = EXCLUDED.post_id",
                        (previous[0], post_id),
                    )
                # Keep the first publication date when re-publishing an edit.
                row = connection.execute(
                    """
                    UPDATE posts
                    SET slug = %s, title = %s, excerpt = %s, body = %s, category = %s, status = %s,
                        cover_image_url = %s,
                        published_at = CASE WHEN %s THEN COALESCE(published_at, CURRENT_TIMESTAMP) END
                    WHERE id = %s::uuid
                    RETURNING id::text
                    """,
                    (data["slug"], data["title"], data["excerpt"], data["body"],
                     data["category"], data["status"], data.get("cover_image_url") or None, published, post_id),
                ).fetchone()
    except UniqueViolation as error:
        raise PostError(409, "Đường dẫn này đã được dùng cho bài viết khác.") from error
    if row is None:
        raise PostError(404, "Không tìm thấy bài viết này.")
    return row[0]


def delete_post(pool: ConnectionPool, post_id: str) -> None:
    with pool.connection() as connection:
        row = connection.execute(
            "DELETE FROM posts WHERE id = %s::uuid RETURNING id", (post_id,)
        ).fetchone()
    if row is None:
        raise PostError(404, "Không tìm thấy bài viết này.")
