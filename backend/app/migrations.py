"""
A small migration runner.

Each file in backend/migrations/ named NNN_description.sql is one migration.
Applied versions are recorded in the schema_migrations table, so running
the migrations again only applies new files. Files are applied in name
order and must never be edited once applied - add a new file instead.

Note: MySQL commits DDL statements (CREATE/ALTER) implicitly, so a
migration that fails halfway is NOT rolled back. Keep each file small and
fix forward with a new migration.
"""

import re
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
FILE_PATTERN = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")


def split_statements(sql: str) -> list[str]:
    """Splits a .sql file on semicolons that end a line, dropping comments."""
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    text = "\n".join(lines)
    parts = re.split(r";\s*(?:\n|$)", text)
    return [p.strip() for p in parts if p.strip()]


def migration_files() -> list[tuple[str, Path]]:
    files = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        match = FILE_PATTERN.match(path.name)
        if not match:
            raise ValueError(f"Bad migration file name: {path.name} (expected NNN_name.sql)")
        files.append((match.group(1), path))
    return files


def apply_migrations(conn, log=print) -> list[str]:
    """Applies pending migrations on an open PyMySQL connection."""
    applied_now = []
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
              version     VARCHAR(32) PRIMARY KEY,
              applied_at  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            ) ENGINE=InnoDB
            """
        )
        cur.execute("SELECT version FROM schema_migrations")
        done = {row["version"] for row in cur.fetchall()}

        for version, path in migration_files():
            if version in done:
                continue
            log(f"Applying {path.name} ...")
            for statement in split_statements(path.read_text(encoding="utf-8")):
                cur.execute(statement)
            cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            conn.commit()
            applied_now.append(version)

    if not applied_now:
        log("Database is up to date.")
    return applied_now
