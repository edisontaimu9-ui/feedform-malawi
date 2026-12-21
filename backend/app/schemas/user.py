"""Request and response shapes for user administration and the audit trail (Phase 10B2d)."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

# Least to most powerful; the same names as ROLES in the database model.
Role = Literal["viewer", "nutritionist", "admin"]

UserStatus = Literal["active", "inactive", "all"]


class UserCreate(BaseModel):
    """A new account. The person must choose their own password at the first sign-in."""

    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=60)]
    display_name: Annotated[str, Field(min_length=1, max_length=100)]
    # The temporary password. It is checked against the password rules, never echoed back.
    password: Annotated[str, Field(min_length=1, max_length=1024)]
    role: Role


class UserUpdate(BaseModel):
    """Any of the three fields. The username never changes."""

    model_config = ConfigDict(extra="forbid")

    display_name: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    role: Role | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> "UserUpdate":
        given = {name: getattr(self, name) for name in self.model_fields_set}
        if not given:
            raise ValueError("Give at least one of display_name, role or is_active")
        nulls = sorted(name for name, value in given.items() if value is None)
        if nulls:
            raise ValueError(f"{', '.join(nulls)} cannot be null")
        return self


RequestStatus = Literal["pending", "approved", "rejected", "all"]


class AccountRequestOut(BaseModel):
    """One request for an account. The password the person chose is never part of it."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    status: str
    requested_at: datetime
    decided_at: datetime | None
    decided_by_id: int | None
    decided_role: str | None


class ApproveRequest(BaseModel):
    """The role the new account starts with, chosen by the administrator."""

    model_config = ConfigDict(extra="forbid")

    role: Role


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The new temporary password; the person must change it at the next sign-in.
    password: Annotated[str, Field(min_length=1, max_length=1024)]


class UserOut(BaseModel):
    """One account as an administrator sees it. The password hash is never part of it."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    role: str
    is_active: bool
    must_change_password: bool
    locked_until: datetime | None
    last_login_at: datetime | None
    password_changed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_locked(self) -> bool:
        """True while too many wrong passwords keep the person out (until `locked_until`)."""
        return self.locked_until is not None and self.locked_until > datetime.now(UTC)


class SessionOut(BaseModel):
    """One sign-in of a person. The token (and its hash) is never part of it."""

    id: int
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    user_agent: str | None
    ip_address: str | None
    # Not revoked, not past its seven days and used within the last eight hours.
    is_active: bool


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    user_id: int | None
    username: str | None
    event: str
    method: str | None
    path: str | None
    status_code: int | None
    request_id: str | None
    ip_address: str | None
    detail: dict[str, Any] | None
