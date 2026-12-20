"""
MySQL access. Keeps the same contract as the old psycopg2 database.py:
`with get_cursor(commit=True) as cur:` gives one unit of work that is
committed on success, rolled back on any exception, and always closed.

Rows come back as dicts (DictCursor). Every connection runs in UTC, so
DATETIME values written with UTC_TIMESTAMP() and read back are both UTC.
"""

from contextlib import contextmanager
from datetime import datetime, timezone

import pymysql
from pymysql.cursors import DictCursor

from app.config import get_settings

# Errors that mean "the database is unreachable or broken", as opposed to a
# bug in our SQL. The API maps these to 503 Service Unavailable.
DatabaseUnavailable = (pymysql.err.OperationalError, pymysql.err.InterfaceError)

# MySQL error code for a duplicate key in a UNIQUE index.
ER_DUP_ENTRY = 1062


def get_connection(database: str | None = None):
    settings = get_settings()
    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=database or settings.db_name,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
        connect_timeout=5,
        init_command="SET time_zone = '+00:00'",
    )


@contextmanager
def get_cursor(commit: bool = False):
    """
    Yields a cursor for one unit of work. Commits if commit=True and the
    block finishes without an exception; otherwise rolls back.
    """
    conn = get_connection()
    cur = conn.cursor()
    try:
        yield cur
        if commit:
            conn.commit()
        else:
            conn.rollback()  # end the read transaction; releases snapshots
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def is_duplicate_key(error: Exception) -> bool:
    return isinstance(error, pymysql.err.IntegrityError) and error.args[0] == ER_DUP_ENTRY


def utc_now() -> datetime:
    """Naive UTC datetime, matching how MySQL DATETIME values come back."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
