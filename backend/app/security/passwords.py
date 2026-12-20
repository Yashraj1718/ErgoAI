"""
Password hashing with Argon2id (argon2-cffi).

Argon2id is memory-hard: each guess needs a chunk of RAM as well as CPU
time, which makes GPU/ASIC cracking of a stolen database far slower than
with fast hashes like SHA-256. The library generates a random salt per
password and stores salt + parameters inside the hash string itself:

    $argon2id$v=19$m=65536,t=3,p=4$<salt>$<hash>
"""

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # library defaults follow RFC 9106 recommendations

# Used when the email is unknown, so "no such user" takes as long as
# "wrong password" and response timing doesn't reveal registered emails.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str | None, password: str) -> tuple[bool, str | None]:
    """
    Returns (is_valid, new_hash). new_hash is set when the stored hash used
    older parameters and should be replaced (transparent rehash on login).
    """
    if stored_hash is None:
        try:
            _hasher.verify(_DUMMY_HASH, password)
        except VerificationError:
            pass
        return False, None

    try:
        _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, None

    if _hasher.check_needs_rehash(stored_hash):
        return True, _hasher.hash(password)
    return True, None
