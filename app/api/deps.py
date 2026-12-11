"""FastAPI dependencies for authentication, token revocation checks, and RBAC enforcement."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import (
    ADMIN_MFA_REQUIRED_ROLES,
    GOVT_LEVEL_RANK,
    GovernmentLevel,
    Permission,
    UserRole,
    get_govt_level,
    has_permission,
)
from app.core.security import decode_jwt_token
from app.db.models.user import RevokedToken, User, UserSession
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    jti: str
    exp: datetime
    session_id: str | None
    mfa_verified: bool


def _resolve_auth_context(
    db: Session,
    credentials: HTTPAuthorizationCredentials | None,
) -> AuthContext | None:
    if credentials is None:
        return None
    token = credentials.credentials
    try:
        payload = decode_jwt_token(token, expected_type="access")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    jti = payload.get("jti", "")
    revoked = db.execute(select(RevokedToken).where(RevokedToken.jti == jti)).scalar_one_or_none()
    if revoked is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    session_id = payload.get("sid")
    if session_id:
        sess = db.get(UserSession, uuid.UUID(session_id))
        if not sess or sess.is_revoked:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

    user = db.get(User, uuid.UUID(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    exp = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
    return AuthContext(
        user=user,
        jti=jti,
        exp=exp,
        session_id=session_id,
        mfa_verified=bool(payload.get("mfa_verified", False)),
    )


def get_optional_auth(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthContext | None:
    return _resolve_auth_context(db, credentials)


def get_current_auth(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthContext:
    ctx = _resolve_auth_context(db, credentials)
    if ctx is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return ctx


def get_current_user(ctx: AuthContext = Depends(get_current_auth)) -> User:
    return ctx.user


def require_permission(permission: Permission):
    """Dependency enforcing server-side RBAC permission and optional admin MFA checks."""

    def _dependency(ctx: AuthContext = Depends(get_current_auth)) -> User:
        if not has_permission(ctx.user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission.value}",
            )
        settings = get_settings()
        try:
            role_enum = UserRole(ctx.user.role)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Invalid role"
            ) from exc

        if (
            settings.require_mfa_for_admin_roles
            and role_enum in ADMIN_MFA_REQUIRED_ROLES
            and ctx.user.mfa_enabled
            and not ctx.mfa_verified
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="MFA verification required for this administrative action",
            )
        return ctx.user

    return _dependency


def require_roles(*roles: UserRole):
    allowed = {r.value for r in roles}

    def _dependency(ctx: AuthContext = Depends(get_current_auth)) -> User:
        if ctx.user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role privileges",
            )
        return ctx.user

    return _dependency


def require_govt_level(min_level: GovernmentLevel):
    """Dependency enforcing a minimum government administrative tier."""
    min_rank = GOVT_LEVEL_RANK[min_level]

    def _dependency(ctx: AuthContext = Depends(get_current_auth)) -> User:
        user_level = get_govt_level(ctx.user.role)
        if GOVT_LEVEL_RANK.get(user_level, 0) < min_rank:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires minimum government tier: {min_level.value}",
            )
        return ctx.user

    return _dependency


def get_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None
