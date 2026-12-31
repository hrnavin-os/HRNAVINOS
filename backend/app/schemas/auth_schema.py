"""Request/response DTOs for the Authentication module."""
import uuid
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)
    # "student" from the Student login page (/studentlogin), which signs in
    # students only. Left out by the staff page, which takes any login.
    portal: Literal["student"] | None = None
    # The authenticator app's code, or a recovery code, for an account with
    # two-step sign-in. Sent on the second try, after CODE_REQUIRED.
    code: str | None = Field(default=None, max_length=40)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one uppercase letter and one digit.")
        return v


class ChangePasswordResponse(TokenResponse):
    """A fresh pair of tokens: the change ended every session, this one too."""

    message: str


class TwoFactorSetupResponse(BaseModel):
    # The key to type in, and the same as the link behind the QR code.
    secret: str
    uri: str


class TwoFactorCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=40)


class TwoFactorDisableRequest(BaseModel):
    password: str = Field(min_length=1)
    code: str = Field(min_length=6, max_length=40)


class TwoFactorEnabledResponse(BaseModel):
    # Shown once: only their hashes are kept.
    recovery_codes: list[str]


class TemporaryPasswordResponse(BaseModel):
    """A random password for one sign-in. Shown once: only its hash is kept."""

    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class CurrentUserResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    first_name: str
    last_name: str
    role: str | None = None
    permissions: list[str] = Field(default_factory=list)
    # Which Form Collection section (if any) this user's role restricts them
    # to - lets the frontend branch generically on "is this a Section Admin"
    # without hardcoding role names, since sections/roles are open-ended.
    scoped_section: str | None = None
    # Whether Settings shows the Danger zone. Decided here from the same list
    # the reset endpoint checks (LEAD_RESET_ROLES), so the page can't show the
    # buttons to someone the endpoint refuses, or hide them from someone it
    # would let through.
    can_reset_leads: bool = False
    # Whether the lead popup's payment cards offer Delete - from
    # PAYMENT_DELETE_ROLES, the list the delete endpoint checks.
    can_delete_payments: bool = False
    is_active: bool
    is_verified: bool
    # The app shows nothing but the Choose a new password page while this is on.
    must_change_password: bool = False
    two_factor_enabled: bool = False

    model_config = {"from_attributes": True}
