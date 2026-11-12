"""Apply database migrations: `python -m app.migrate`.

Migrations are the numbered .sql files in /migrations, applied in order, each
in its own transaction, and recorded in schema_migrations. A database created
earlier from database.txt (the old name of 0001_initial.sql) is detected and
0001 is recorded as applied without running it again.
"""

import logging
import sys
from pathlib import Path

import psycopg

from app.core.config import DATABASE_URL


MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
BASELINE = "0001_initial"
# Any constant; serializes concurrent `migrate` runs (e.g. several containers).
ADVISORY_LOCK_ID = 74_211_903
logger = logging.getLogger("app.migrate")


def migration_files(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    return sorted(directory.glob("[0-9][0-9][0-9][0-9]_*.sql"))


def migrate(database_url: str, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations and return the versions that were applied."""
    applied_now: list[str] = []
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("SELECT pg_advisory_lock(%s)", (ADVISORY_LOCK_ID,))
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR(255) PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            applied = {
                row[0] for row in connection.execute("SELECT version FROM schema_migrations")
            }
            if not applied and connection.execute(
                "SELECT to_regclass('public.users') IS NOT NULL"
            ).fetchone()[0]:
                # Created from database.txt before migrations existed.
                connection.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)", (BASELINE,)
                )
                applied.add(BASELINE)
                logger.info("Existing schema detected; recorded %s as applied", BASELINE)

            for path in migration_files(directory):
                version = path.stem
                if version in applied:
                    continue
                logger.info("Applying %s", version)
                with connection.transaction():
                    # No parameters: the file is sent as-is (multiple statements).
                    connection.execute(path.read_text(encoding="utf-8"))
                    connection.execute(
                        "INSERT INTO schema_migrations (version) VALUES (%s)", (version,)
                    )
                applied_now.append(version)
        finally:
            connection.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_ID,))
    return applied_now


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if DATABASE_URL is None:
        logger.error("DATABASE_URL is not configured.")
        return 1
    applied = migrate(DATABASE_URL)
    logger.info("Applied: %s" % ", ".join(applied) if applied else "Database is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
