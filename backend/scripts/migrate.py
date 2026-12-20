"""
Apply database migrations.

    cd backend
    python -m scripts.migrate              # migrate the database in DB_NAME
    python -m scripts.migrate --create     # create DB_NAME first if missing

--create needs a MySQL user with CREATE privilege; otherwise create the
database yourself (see README) and run without it.
"""

import argparse
import sys

from app.config import ConfigError, get_settings
from app.db import get_connection
from app.migrations import apply_migrations


def create_database_if_missing(name: str) -> None:
    if not name.replace("_", "").isalnum():
        raise SystemExit("Database name may only contain letters, digits and underscores.")
    conn = get_connection(database="mysql")
    try:
        with conn.cursor() as cur:
            # Identifiers cannot be parameterised; the name was validated above.
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
        conn.commit()
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--create", action="store_true", help="create the database if it does not exist")
    args = parser.parse_args()

    try:
        settings = get_settings()
    except ConfigError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        return 1

    if args.create:
        create_database_if_missing(settings.db_name)

    conn = get_connection()
    try:
        apply_migrations(conn)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
