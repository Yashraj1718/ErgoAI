"""
Tests that need neither MySQL nor the web framework: they read source files,
constants and fixtures.
"""

import ast
import json
import re
from pathlib import Path

import pytest

from app.migrations import migration_files, split_statements
from app.posture import THRESHOLDS
from app.security.password_policy import password_problems

BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent

OWNED_TABLES = ("user_sessions", "workstation_setups", "calibration_profiles", "monitoring_sessions",
                "posture_events", "recommendations", "assistant_conversations", "assistant_messages")
SQL_START = re.compile(r"^\s*(SELECT|UPDATE|DELETE|INSERT)\b", re.IGNORECASE)

# Files whose SQL must be scoped to a user. users.py is excluded: it runs
# before sign-in (lookup by email) and only touches the users table.
SCANNED = sorted((BACKEND / "app" / "repositories").glob("*.py")) + [BACKEND / "app" / "security" / "sessions.py"]
SCANNED = [p for p in SCANNED if p.name not in ("users.py", "__init__.py")]


def _sql_strings(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    # Literal pieces inside an f-string are checked as part of the whole f-string.
    inside_fstrings = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
    for node in ast.walk(tree):
        if id(node) in inside_fstrings:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value
        elif isinstance(node, ast.JoinedStr):  # f-string: join its literal parts
            text = "".join(v.value for v in node.values if isinstance(v, ast.Constant))
            yield node.lineno, text


@pytest.mark.parametrize("path", SCANNED, ids=lambda p: p.name)
def test_every_query_on_owned_tables_mentions_user_id(path):
    offenders = []
    for lineno, text in _sql_strings(path):
        if SQL_START.match(text) and any(t in text for t in OWNED_TABLES) and "user_id" not in text:
            offenders.append(f"{path.name}:{lineno}: {text.strip()[:70]}")
    assert not offenders, "Queries without user_id:\n" + "\n".join(offenders)


def test_backend_thresholds_match_the_shared_fixtures():
    fixtures = json.loads((ROOT / "shared" / "fixtures" / "posture.json").read_text(encoding="utf-8"))
    assert THRESHOLDS == fixtures["thresholds"]


def test_migration_files_split_into_statements():
    files = migration_files()
    assert files and files[0][0] == "001"
    statements = split_statements(files[0][1].read_text(encoding="utf-8"))
    assert len(statements) == 9
    assert all(s.upper().startswith("CREATE TABLE") for s in statements)


def test_every_child_table_references_its_parent_with_user_id():
    sql = (BACKEND / "migrations" / "001_initial.sql").read_text(encoding="utf-8")
    for table in OWNED_TABLES:
        body = sql.split(f"CREATE TABLE {table} (", 1)[1].split(") ENGINE", 1)[0]
        assert "user_id" in body and "FOREIGN KEY" in body, table


@pytest.mark.parametrize("password,ok", [
    ("short", False),
    ("password1234", False),                 # in the common list
    ("aaaaaaaaaaaaaaaa", False),             # too few distinct characters
    ("correct horse battery staple", True),  # long passphrases are good
    ("Tr0ub4dor&3xyz", True),
])
def test_password_policy(password, ok):
    assert (password_problems(password) == []) is ok


def test_password_may_not_contain_email_or_name():
    assert password_problems("priya.sharma-2026-xyz", email="priya.sharma@example.com")
    assert password_problems("my name is Priya Sharma!", display_name="Priya Sharma")
