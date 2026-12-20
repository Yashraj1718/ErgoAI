import re
from typing import Annotated

from pydantic import AfterValidator, Field

from app.schemas.common import CleanText, ResponseModel, StrictModel, TimeZoneName, UTCDateTime

# Deliberately simple: one @, something on both sides, a dot in the domain.
# Full RFC 5322 validation is not worth it; ownership would be proven by a
# verification email (out of scope for now).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalise_email(value: str) -> str:
    value = value.strip().lower()
    if not _EMAIL_RE.match(value):
        raise ValueError("Enter an email address like name@example.com.")
    return value


Email = Annotated[str, Field(min_length=3, max_length=254), AfterValidator(_normalise_email)]
# Passwords are never stripped or altered: spaces are legitimate characters.
Password = Annotated[str, Field(min_length=1, max_length=128)]
DisplayName = Annotated[CleanText, Field(min_length=1, max_length=80)]


class RegisterRequest(StrictModel):
    email: Email
    password: Password
    display_name: DisplayName
    timezone: TimeZoneName = "UTC"


class LoginRequest(StrictModel):
    email: Email
    password: Password


class UpdateProfileRequest(StrictModel):
    display_name: DisplayName | None = None
    timezone: TimeZoneName | None = None


class ChangePasswordRequest(StrictModel):
    current_password: Password
    new_password: Password


class DeleteAccountRequest(StrictModel):
    password: Password


class UserOut(ResponseModel):
    id: int
    email: str
    display_name: str
    timezone: str
    created_at: UTCDateTime
