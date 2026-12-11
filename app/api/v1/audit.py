"""Immutable audit log viewing and hash-chain verification endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.rbac import Permission
from app.db.models.audit import AuditLog
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.admin import AuditChainVerifyResponse, AuditLogOut
from app.services.audit_service import verify_audit_chain

router = APIRouter(prefix="/audit", tags=["Immutable Audit Logs"])


@router.get("/logs", response_model=list[AuditLogOut])
def list_audit_logs(
    action: str | None = None,
    resource_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    q = select(AuditLog).order_by(AuditLog.sequence_number.desc())
    if action:
        q = q.where(AuditLog.action == action)
    if resource_type:
        q = q.where(AuditLog.resource_type == resource_type)
    rows = db.execute(q.offset(offset).limit(limit)).scalars().all()
    return [AuditLogOut.model_validate(r) for r in rows]


@router.get("/verify", response_model=AuditChainVerifyResponse)
def verify_chain(
    current_user: User = Depends(require_permission(Permission.AUDIT_VERIFY)),
    db: Session = Depends(get_db),
) -> AuditChainVerifyResponse:
    valid, total, first_broken, msg = verify_audit_chain(db)
    return AuditChainVerifyResponse(
        valid=valid,
        total_entries=total,
        first_broken_sequence=first_broken,
        message=msg,
    )
