from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=60)]
    # Not checked against the password rules: only a new password has to meet them.
    password: Annotated[str, Field(min_length=1, max_length=1024)]


class RegisterRequest(BaseModel):
    """Somebody asks for an account. Nothing is created until an administrator approves."""

    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, Field(min_length=1, max_length=60)]
    display_name: Annotated[str, Field(min_length=1, max_length=100)]
    # The password the person wants to use. Checked against the password rules, never echoed.
    password: Annotated[str, Field(min_length=1, max_length=1024)]


class RegistrationReceived(BaseModel):
    status: str
    message: str


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: Annotated[str, Field(min_length=1, max_length=1024)]
    new_password: Annotated[str, Field(min_length=1, max_length=1024)]


class AuthUser(BaseModel):
    """The signed-in person. The password hash is never part of any response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    role: str
    must_change_password: bool
