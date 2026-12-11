"""Cryptographic primitives, password hashing, JWT, TOTP MFA, OTP, and PII redaction."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> list[str]:
    """Return list of password policy violations (empty list if valid)."""
    errors: list[str] = []
    if len(password) < 12:
        errors.append("Password must be at least 12 characters long")
    if not any(c.isupper() for c in password):
        errors.append("Password must contain at least one uppercase letter")
    if not any(c.islower() for c in password):
        errors.append("Password must contain at least one lowercase letter")
    if not any(c.isdigit() for c in password):
        errors.append("Password must contain at least one digit")
    if not any(c in "!@#$%^&*()-_=+[]{}|;:,.<>?/~`" for c in password):
        errors.append("Password must contain at least one special character")
    return errors


def _get_fernet() -> Fernet:
    settings = get_settings()
    if settings.field_encryption_key:
        return Fernet(settings.field_encryption_key.encode("utf-8"))
    # Non-production fallback derived from HMAC key; production validator requires explicit key
    digest = hashlib.sha256(settings.hmac_secret_key.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_field(value: str) -> str:
    """Encrypt sensitive field (e.g. TOTP secret) at rest using Fernet."""
    return _get_fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_field(token: str) -> str:
    """Decrypt a Fernet-encrypted field."""
    try:
        return _get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt protected field") from exc


def hash_token_hmac(raw_value: str, context: str = "token") -> str:
    """Compute keyed HMAC-SHA256 hex digest for OTPs, claim tokens, and verification tokens."""
    settings = get_settings()
    msg = f"{context}:{raw_value}".encode()
    return hmac.new(settings.hmac_secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_token_hmac(raw_value: str, expected_digest: str, context: str = "token") -> bool:
    """Constant-time verification of a keyed HMAC-SHA256 digest."""
    computed = hash_token_hmac(raw_value, context=context)
    return hmac.compare_digest(computed, expected_digest)


def generate_numeric_otp(length: int = 6) -> str:
    """Generate a CSPRNG numeric OTP."""
    if length < 4 or length > 10:
        raise ValueError("OTP length must be between 4 and 10")
    low = 10 ** (length - 1)
    high = (10**length) - 1
    return str(secrets.randbelow(high - low + 1) + low)


def generate_secure_token(num_bytes: int = 32) -> str:
    """Generate a high-entropy URL-safe secret token."""
    return secrets.token_urlsafe(num_bytes)


def generate_totp_secret() -> str:
    """Generate a base32 TOTP secret."""
    return pyotp.random_base32()


def get_totp_provisioning_uri(secret: str, account_name: str) -> str:
    """Return otpauth:// URI for authenticator enrollment."""
    settings = get_settings()
    return pyotp.TOTP(secret).provisioning_uri(
        name=account_name, issuer_name=settings.mfa_issuer_name
    )


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code with +/- 1 step clock skew tolerance."""
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        return False
    return bool(pyotp.TOTP(secret).verify(cleaned, valid_window=1))


def generate_backup_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Generate plaintext backup codes and their HMAC digests."""
    plain_codes: list[str] = []
    hashed_codes: list[str] = []
    for _ in range(count):
        raw = f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
        plain_codes.append(raw)
        hashed_codes.append(hash_token_hmac(raw, context="mfa_backup"))
    return plain_codes, hashed_codes


def create_access_token(
    *,
    subject: str,
    role: str,
    department_id: str | None = None,
    jurisdiction_id: str | None = None,
    mfa_verified: bool = False,
    session_id: str | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT access token and return (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "department_id": department_id,
        "jurisdiction_id": jurisdiction_id,
        "mfa_verified": mfa_verified,
        "sid": session_id,
        "jti": jti,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "iss": "civicpulse-ai-ap",
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, expire


def create_refresh_token(
    *,
    subject: str,
    family_id: str,
    session_id: str,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT refresh token and return (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(days=settings.refresh_token_expire_days))
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "family_id": family_id,
        "sid": session_id,
        "jti": jti,
        "type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "iss": "civicpulse-ai-ap",
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, expire


def create_mfa_challenge_token(subject: str, session_id: str) -> str:
    """Create a short-lived MFA challenge token (5 min) after primary password verification."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=5)
    payload = {
        "sub": subject,
        "sid": session_id,
        "jti": str(uuid.uuid4()),
        "type": "mfa_challenge",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "iss": "civicpulse-ai-ap",
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_jwt_token(token: str, expected_type: str | None = None) -> dict[str, Any]:
    """Decode and validate a JWT token."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        issuer="civicpulse-ai-ap",
    )
    if expected_type and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"Unexpected token type; expected {expected_type}")
    return payload


def mask_phone(phone: str | None) -> str | None:
    """Mask phone number preserving only last 4 digits."""
    if not phone:
        return None
    cleaned = phone.strip()
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * (len(cleaned) - 4)}{cleaned[-4:]}"


def mask_email(email: str | None) -> str | None:
    """Mask email local-part while keeping domain readable."""
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    if len(local) <= 1:
        masked_local = "*"
    else:
        masked_local = f"{local[0]}***"
    return f"{masked_local}@{domain}"
