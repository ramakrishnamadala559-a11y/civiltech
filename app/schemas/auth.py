"""Authentication, MFA, token rotation, verification, and user schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.rbac import UserRole
from app.core.security import validate_password_strength


class CitizenRegisterRequest(BaseModel):
    email: EmailStr
    phone: str = Field(..., min_length=10, max_length=20, pattern=r"^\+?[0-9]{10,15}$")
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=12, max_length=128)
    preferred_language: str = Field(default="en", pattern=r"^(en|te)$")

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        errs = validate_password_strength(v)
        if errs:
            raise ValueError("; ".join(errs))
        return v


class OfficerCreateRequest(BaseModel):
    email: EmailStr
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9]{10,15}$")
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=12, max_length=128)
    role: UserRole
    department_id: uuid.UUID | None = None
    jurisdiction_id: uuid.UUID | None = None
    employee_code: str | None = Field(default=None, max_length=64)
    designation: str | None = Field(default=None, max_length=120)
    preferred_language: str = Field(default="en", pattern=r"^(en|te)$")

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        errs = validate_password_strength(v)
        if errs:
            raise ValueError("; ".join(errs))
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    expected_role: UserRole | None = None
    totp_code: str | None = Field(default=None, min_length=6, max_length=12)


class MFAChallengeVerifyRequest(BaseModel):
    challenge_token: str
    code: str = Field(..., min_length=6, max_length=16)


class MFAEnrollConfirmRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class MFADisableRequest(BaseModel):
    password: str
    code: str = Field(..., min_length=6, max_length=16)


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None
    revoke_all_sessions: bool = False


class RequestVerificationRequest(BaseModel):
    target: str = Field(..., min_length=5, max_length=255)
    purpose: str = Field(..., pattern=r"^(email_verify|phone_otp)$")


class ConfirmVerificationRequest(BaseModel):
    target: str = Field(..., min_length=5, max_length=255)
    purpose: str = Field(..., pattern=r"^(email_verify|phone_otp)$")
    token: str = Field(..., min_length=4, max_length=128)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    email: EmailStr
    token: str = Field(..., min_length=6, max_length=128)
    new_password: str = Field(..., min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        errs = validate_password_strength(v)
        if errs:
            raise ValueError("; ".join(errs))
        return v


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        errs = validate_password_strength(v)
        if errs:
            raise ValueError("; ".join(errs))
        return v


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    phone: str | None
    full_name: str
    role: str
    department_id: uuid.UUID | None
    jurisdiction_id: uuid.UUID | None
    employee_code: str | None
    designation: str | None
    is_active: bool
    is_email_verified: bool
    is_phone_verified: bool
    mfa_enabled: bool
    preferred_language: str
    last_login_at: datetime | None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"  # noqa: S105
    expires_in: int | None = None
    mfa_required: bool = False
    mfa_challenge_token: str | None = None
    user: UserOut | None = None


class MFAEnrollResponse(BaseModel):
    secret: str
    provisioning_uri: str
    backup_codes: list[str]


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ip_address: str | None
    user_agent: str | None
    mfa_verified: bool
    is_revoked: bool
    last_seen_at: datetime
    expires_at: datetime
    created_at: datetime


class UserUpdateAdminRequest(BaseModel):
    is_active: bool | None = None
    role: UserRole | None = None
    department_id: uuid.UUID | None = None
    jurisdiction_id: uuid.UUID | None = None
    designation: str | None = Field(default=None, max_length=120)


class AccessProfileOut(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    government_level: str
    government_tier_rank: int
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    jurisdiction_id: uuid.UUID | None = None
    jurisdiction_name: str | None = None
    jurisdiction_level: str | None = None
    jurisdiction_chain: list[dict[str, str]]
    permissions: list[str]
    manageable_roles: list[str]
    scoped_jurisdiction_count: int
    mfa_enabled: bool
    mfa_verified_in_session: bool


class OTPSendRequest(BaseModel):
    target: str = Field(..., min_length=5, max_length=255)
    purpose: Literal["login", "phone_verify", "email_verify", "ticket_verify"] = "login"
    channel: Literal["sms", "email"] | None = None
    resend: bool = False


class OTPSendResponse(BaseModel):
    sent: bool = True
    purpose: str
    channel: str
    target_masked: str
    expires_in_seconds: int
    expires_at: datetime
    resend_cooldown_seconds: int = 30
    max_attempts: int
    message: str
    sandbox_otp: str | None = None


class OTPVerifyRequest(BaseModel):
    target: str = Field(..., min_length=5, max_length=255)
    otp: str = Field(..., min_length=4, max_length=12)
    purpose: Literal["login", "phone_verify", "email_verify", "ticket_verify"] = "login"
    expected_role: UserRole | None = None
    totp_code: str | None = Field(default=None, min_length=6, max_length=12)


class OTPVerifyResponse(BaseModel):
    verified: bool = True
    purpose: str
    channel: str
    target_masked: str
    message: str
    user: UserOut | None = None
    token_response: TokenResponse | None = None
