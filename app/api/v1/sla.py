"""Configurable SLA policy and scheduled escalation trigger endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.rbac import Permission
from app.db.models.jurisdiction import SLAPolicy
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.admin import SLAPolicyCreateRequest, SLAPolicyOut
from app.services.audit_service import record_audit_event
from app.services.sla_service import get_sla_automation_status, process_sla_escalations

router = APIRouter(prefix="/sla", tags=["SLA Policies & Escalation"])


@router.get("/policies", response_model=list[SLAPolicyOut])
def list_sla_policies(
    current_user: User = Depends(require_permission(Permission.SLA_READ)),
    db: Session = Depends(get_db),
) -> list[SLAPolicyOut]:
    rows = db.execute(select(SLAPolicy).order_by(SLAPolicy.name.asc())).scalars().all()
    return [SLAPolicyOut.model_validate(r) for r in rows]


@router.post("/policies", response_model=SLAPolicyOut, status_code=status.HTTP_201_CREATED)
def create_sla_policy(
    payload: SLAPolicyCreateRequest,
    current_user: User = Depends(require_permission(Permission.SLA_MANAGE)),
    db: Session = Depends(get_db),
) -> SLAPolicyOut:
    policy = SLAPolicy(
        name=payload.name,
        department_id=payload.department_id,
        category_id=payload.category_id,
        jurisdiction_id=payload.jurisdiction_id,
        priority=payload.priority.value,
        acknowledgement_hours=payload.acknowledgement_hours,
        resolution_hours=payload.resolution_hours,
        escalation_l1_hours=payload.escalation_l1_hours,
        escalation_l2_hours=payload.escalation_l2_hours,
        escalation_l3_hours=payload.escalation_l3_hours,
        business_hours_only=payload.business_hours_only,
    )
    db.add(policy)
    db.flush()
    record_audit_event(
        db,
        actor_id=current_user.id,
        actor_role=current_user.role,
        action="SLA_POLICY_CREATED",
        resource_type="sla_policy",
        resource_id=str(policy.id),
        details={"name": policy.name, "resolution_hours": policy.resolution_hours},
    )
    db.commit()
    db.refresh(policy)
    return SLAPolicyOut.model_validate(policy)


@router.delete("/policies/{policy_id}")
def deactivate_sla_policy(
    policy_id: uuid.UUID,
    current_user: User = Depends(require_permission(Permission.SLA_MANAGE)),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    policy = db.get(SLAPolicy, policy_id)
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SLA policy not found")
    policy.is_active = False
    db.commit()
    return {"message": "SLA policy deactivated"}


@router.get("/automation-status")
def sla_automation_status(
    current_user: User = Depends(require_permission(Permission.SLA_READ)),
    db: Session = Depends(get_db),
) -> dict:
    return get_sla_automation_status(db)


@router.post("/process-escalations")
def run_sla_escalation_sweep(
    current_user: User = Depends(require_permission(Permission.SLA_RUN_ESCALATION)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return process_sla_escalations(db)
