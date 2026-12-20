"""
Password rules, kept separate from hashing so they are easy to test.

Following current NIST guidance (SP 800-63B): require length, block known
common passwords, and do NOT force arbitrary composition rules ("one
symbol, one digit"), which push people toward predictable patterns.
"""

from functools import lru_cache
from pathlib import Path

MIN_LENGTH = 12
MAX_LENGTH = 128  # bounds hashing cost; Argon2 handles long input fine
COMMON_PASSWORDS_FILE = Path(__file__).with_name("common_passwords.txt")


@lru_cache
def _common_passwords() -> frozenset[str]:
    words = COMMON_PASSWORDS_FILE.read_text(encoding="utf-8").splitlines()
    return frozenset(w.strip().lower() for w in words if w.strip() and not w.startswith("#"))


def password_problems(password: str, email: str = "", display_name: str = "") -> list[str]:
    """Returns human-readable problems; an empty list means acceptable."""
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        problems.append(f"Use at most {MAX_LENGTH} characters.")

    lowered = password.lower()
    if lowered in _common_passwords():
        problems.append("This password is too common. Choose something less predictable.")

    local_part = email.split("@", 1)[0].lower()
    if len(local_part) >= 4 and local_part in lowered:
        problems.append("Don't include your email address in your password.")
    name = display_name.lower().replace(" ", "")
    if len(name) >= 4 and name in lowered.replace(" ", ""):
        problems.append("Don't include your name in your password.")

    if len(set(password)) < 4:
        problems.append("Use more than a few different characters.")
    return problems
