"""Preview or apply the C9Studio post-brand and slug migration.

Default mode is read-only. Run with --apply only after reviewing its preview.
"""
import argparse
import re

import psycopg
from app.core.config import DATABASE_URL

BRAND = re.compile(r"WebAiAuto", re.IGNORECASE)
SLUG_BRAND = re.compile(r"webai-?auto", re.IGNORECASE)

def branded(value):
    return BRAND.sub("C9Studio", value or "")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="write the reviewed changes")
    args = parser.parse_args()
    if not DATABASE_URL:
        raise SystemExit("DATABASE_URL is not configured")
    with psycopg.connect(DATABASE_URL) as connection:
        if not args.apply:
            connection.execute("SET TRANSACTION READ ONLY")
        rows = connection.execute(
            "SELECT id::text, slug, title, excerpt, body FROM posts "
            "WHERE title ILIKE %s OR excerpt ILIKE %s OR body ILIKE %s OR slug ILIKE %s "
            "ORDER BY slug", ("%WebAiAuto%", "%WebAiAuto%", "%WebAiAuto%", "%webai-auto%")
        ).fetchall()
        if not rows:
            print("No matching post records. No changes proposed.")
            return
        changes = []
        for post_id, slug, title, excerpt, body in rows:
            new_slug = SLUG_BRAND.sub("c9studio", slug)
            change = (post_id, slug, new_slug, title, branded(title), excerpt, branded(excerpt), body, branded(body))
            changes.append(change)
            print(f"\nID: {post_id}")
            print(f"Slug: {slug} -> {new_slug}")
            print(f"Title: {title} -> {branded(title)}")
            print(f"Excerpt: {excerpt!r} -> {branded(excerpt)!r}")
            if body != branded(body):
                print("Body before:")
                print(body)
                print("Body after:")
                print(branded(body))
        if not args.apply:
            print(f"\nPreview only: {len(changes)} record(s); database was not modified.")
            return
        exists = connection.execute(
            "SELECT to_regclass('public.post_slug_redirects') IS NOT NULL"
        ).fetchone()[0]
        if not exists:
            raise SystemExit("Apply the post slug redirect migration first, then review this preview again.")
        for post_id, slug, new_slug, title, new_title, excerpt, new_excerpt, body, new_body in changes:
            if new_slug != slug:
                connection.execute(
                    "INSERT INTO post_slug_redirects (old_slug, post_id) VALUES (%s, %s::uuid) "
                    "ON CONFLICT (old_slug) DO UPDATE SET post_id = EXCLUDED.post_id", (slug, post_id)
                )
            connection.execute(
                "UPDATE posts SET slug=%s, title=%s, excerpt=%s, body=%s WHERE id=%s::uuid",
                (new_slug, new_title, new_excerpt, new_body, post_id)
            )
        connection.commit()
        print(f"Applied {len(changes)} record(s), preserving old slugs as redirects.")

if __name__ == "__main__":
    main()
