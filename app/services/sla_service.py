"""Configurable SLA policy matching, deadline calculation, and automated escalation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import UserRole
from app.db.base import utcnow
from app.db.models.complaint import (
    Complaint,
    ComplaintEscalationLog,
    ComplaintStatus,
    ComplaintStatusHistory,
)
from app.db.models.jurisdiction import SLAPolicy
from app.db.models.notification import NotificationChannel
from app.db.models.user import User
from app.services.audit_service import record_audit_event
from app.services.gis_service import get_jurisdiction_ancestors
from app.services.notification_service import dispatch_notification

TERMINAL_STATUSES = {
    ComplaintStatus.RESOLVED.value,
    ComplaintStatus.CLOSED.value,
    ComplaintStatus.REJECTED.value,
}


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def resolve_sla_policy(
    db: Session,
    *,
    department_id: uuid.UUID,
    category_id: uuid.UUID,
    jurisdiction_id: uuid.UUID | None,
    priority: str,
) -> SLAPolicy | None:
    """Select the most specific active SLA policy using deterministic precedence."""
    policies = (
        db.execute(
            select(SLAPolicy).where(
                SLAPolicy.is_active.is_(True),
                SLAPolicy.priority == priority,
            )
        )
        .scalars()
        .all()
    )

    if not policies:
        # Fallback to MEDIUM policy if priority-specific policy does not exist
        policies = (
            db.execute(select(SLAPolicy).where(SLAPolicy.is_active.is_(True))).scalars().all()
        )
    if not policies:
        return None

    def _score(p: SLAPolicy) -> int:
        score = 0
        if p.category_id == category_id:
            score += 8
        elif p.category_id is not None:
            return -1
        if jurisdiction_id and p.jurisdiction_id == jurisdiction_id:
            score += 4
        elif p.jurisdiction_id is not None:
            return -1
        if p.department_id == department_id:
            score += 2
        elif p.department_id is not None:
            return -1
        if p.priority == priority:
            score += 1
        return score

    scored = [(p, _score(p)) for p in policies]
    valid = [item for item in scored if item[1] >= 0]
    if not valid:
        return None
    valid.sort(key=lambda item: item[1], reverse=True)
    return valid[0][0]


def calculate_sla_deadlines(
    policy: SLAPolicy | None, *, base_time: datetime | None = None
) -> tuple[datetime, datetime]:
    """Return (ack_due_at, resolution_due_at)."""
    start = base_time or utcnow()
    ack_hours = policy.acknowledgement_hours if policy else 12
    res_hours = policy.resolution_hours if policy else 72
    return start + timedelta(hours=ack_hours), start + timedelta(hours=res_hours)


def _find_escalation_target_officer(
    db: Session,
    *,
    complaint: Complaint,
    target_level: int,
) -> User | None:
    """Locate an active officer at the escalated administrative tier."""
    tier_roles = {
        1: [UserRole.DEPARTMENT_HEAD.value],
        2: [UserRole.DISTRICT_COLLECTOR.value],
        3: [UserRole.STATE_ADMIN.value, UserRole.STATE_NODAL_OFFICER.value],
    }
    roles = tier_roles.get(
        target_level, [UserRole.STATE_ADMIN.value, UserRole.STATE_NODAL_OFFICER.value]
    )

    ancestor_ids: list[uuid.UUID] = []
    if complaint.jurisdiction_id:
        ancestor_ids = [j.id for j in get_jurisdiction_ancestors(db, complaint.jurisdiction_id)]

    for role in roles:
        q = select(User).where(User.role == role, User.is_active.is_(True))
        if role == UserRole.DEPARTMENT_HEAD.value:
            q = q.where(User.department_id == complaint.department_id)
        candidates = db.execute(q).scalars().all()
        if not candidates:
            continue
        # Prefer officer matching closest jurisdiction ancestor
        for j_id in ancestor_ids:
            for c in candidates:
                if c.jurisdiction_id == j_id:
                    return c
        return candidates[0]
    return None


def process_sla_escalations(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Process approaching SLA warnings, overdue markings, and multi-level escalations."""
    settings = get_settings()
    current_time = now or utcnow()
    stats = {"checked": 0, "warnings_sent": 0, "marked_overdue": 0, "escalated": 0}

    open_complaints = (
        db.execute(select(Complaint).where(Complaint.status.notin_(TERMINAL_STATUSES)))
        .scalars()
        .all()
    )

    for complaint in open_complaints:
        stats["checked"] += 1
        if not complaint.sla_due_at:
            continue

        created_at = _ensure_aware(complaint.created_at)
        sla_due_at = _ensure_aware(complaint.sla_due_at)
        total_seconds = max((sla_due_at - created_at).total_seconds(), 1.0)
        elapsed_seconds = (current_time - created_at).total_seconds()
        elapsed_hours = elapsed_seconds / 3600.0

        # 1. SLA Warning at threshold ratio (e.g. 75%)
        if (
            not complaint.sla_warning_sent
            and elapsed_seconds / total_seconds >= settings.sla_warning_threshold_ratio
            and current_time < sla_due_at
        ):
            complaint.sla_warning_sent = True
            stats["warnings_sent"] += 1
            if complaint.assigned_officer_id:
                dispatch_notification(
                    db,
                    user_id=complaint.assigned_officer_id,
                    complaint_id=complaint.id,
                    channel=NotificationChannel.IN_APP,
                    subject=f"SLA Warning: {complaint.tracking_number}",
                    body=(
                        f"Complaint {complaint.tracking_number} has reached "
                        f"{int(settings.sla_warning_threshold_ratio * 100)}% of SLA window."
                    ),
                )

        # 2. Mark overdue
        if current_time > sla_due_at and not complaint.is_overdue:
            complaint.is_overdue = True
            stats["marked_overdue"] += 1

        # 3. Escalate based on SLA policy thresholds
        if not settings.auto_escalate_overdue:
            continue

        policy = db.get(SLAPolicy, complaint.sla_policy_id) if complaint.sla_policy_id else None
        l1_h = policy.escalation_l1_hours if policy else 48
        l2_h = policy.escalation_l2_hours if policy else 72
        l3_h = policy.escalation_l3_hours if policy else 120

        target_level = complaint.escalation_level
        if elapsed_hours >= l3_h and complaint.escalation_level < 3:
            target_level = 3
        elif elapsed_hours >= l2_h and complaint.escalation_level < 2:
            target_level = 2
        elif elapsed_hours >= l1_h and complaint.escalation_level < 1:
            target_level = 1

        if target_level > complaint.escalation_level:
            prev_level = complaint.escalation_level
            prev_status = complaint.status
            target_officer = _find_escalation_target_officer(
                db, complaint=complaint, target_level=target_level
            )
            complaint.escalation_level = target_level
            complaint.last_escalated_at = current_time
            complaint.status = ComplaintStatus.ESCALATED.value
            if target_officer:
                complaint.assigned_officer_id = target_officer.id

            reason = (
                f"Automated SLA breach escalation L{prev_level} -> L{target_level} "
                f"after {elapsed_hours:.1f}h"
            )
            db.add(
                ComplaintEscalationLog(
                    complaint_id=complaint.id,
                    from_level=prev_level,
                    to_level=target_level,
                    trigger_type="SLA_AUTO",
                    escalated_to_officer_id=target_officer.id if target_officer else None,
                    reason=reason,
                )
            )
            db.add(
                ComplaintStatusHistory(
                    complaint_id=complaint.id,
                    from_status=prev_status,
                    to_status=ComplaintStatus.ESCALATED.value,
                    remarks=reason,
                    is_public=True,
                )
            )
            record_audit_event(
                db,
                actor_id=None,
                actor_role="SYSTEM_SLA_WORKER",
                action="COMPLAINT_AUTO_ESCALATED",
                resource_type="complaint",
                resource_id=str(complaint.id),
                details={
                    "tracking_number": complaint.tracking_number,
                    "from_level": prev_level,
                    "to_level": target_level,
                },
            )
            if target_officer:
                dispatch_notification(
                    db,
                    user_id=target_officer.id,
                    complaint_id=complaint.id,
                    channel=NotificationChannel.IN_APP,
                    subject=f"Escalated Grievance L{target_level}: {complaint.tracking_number}",
                    body=reason,
                )
            stats["escalated"] += 1

    db.commit()
    return stats


def get_sla_automation_status(db: Session, *, now: datetime | None = None) -> dict:
    """Return automation configuration, pending warning/escalation counts, and recent logs."""
    settings = get_settings()
    current_time = now or utcnow()
    open_complaints = (
        db.execute(select(Complaint).where(Complaint.status.notin_(TERMINAL_STATUSES)))
        .scalars()
        .all()
    )

    due_warning = 0
    due_overdue = 0
    pending_l1 = 0
    pending_l2 = 0
    pending_l3 = 0

    for c in open_complaints:
        if not c.sla_due_at:
            continue
        created = _ensure_aware(c.created_at)
        due = _ensure_aware(c.sla_due_at)
        total_sec = max((due - created).total_seconds(), 1.0)
        elapsed_sec = (current_time - created).total_seconds()
        elapsed_h = elapsed_sec / 3600.0
        if (
            not c.sla_warning_sent
            and elapsed_sec / total_sec >= settings.sla_warning_threshold_ratio
            and current_time < due
        ):
            due_warning += 1
        if current_time > due and not c.is_overdue:
            due_overdue += 1

        policy = db.get(SLAPolicy, c.sla_policy_id) if c.sla_policy_id else None
        l1_h = policy.escalation_l1_hours if policy else 48
        l2_h = policy.escalation_l2_hours if policy else 72
        l3_h = policy.escalation_l3_hours if policy else 120
        if elapsed_h >= l3_h and c.escalation_level < 3:
            pending_l3 += 1
        elif elapsed_h >= l2_h and c.escalation_level < 2:
            pending_l2 += 1
        elif elapsed_h >= l1_h and c.escalation_level < 1:
            pending_l1 += 1

    recent_logs = (
        db.execute(
            select(ComplaintEscalationLog)
            .order_by(ComplaintEscalationLog.created_at.desc())
            .limit(15)
        )
        .scalars()
        .all()
    )

    return {
        "auto_escalate_overdue": settings.auto_escalate_overdue,
        "sla_worker_interval_seconds": settings.sla_worker_interval_seconds,
        "sla_warning_threshold_ratio": settings.sla_warning_threshold_ratio,
        "open_complaints_monitored": len(open_complaints),
        "pending_warnings": due_warning,
        "pending_overdue_marks": due_overdue,
        "pending_l1_escalations": pending_l1,
        "pending_l2_escalations": pending_l2,
        "pending_l3_escalations": pending_l3,
        "recent_escalations": [
            {
                "id": str(log.id),
                "complaint_id": str(log.complaint_id),
                "from_level": log.from_level,
                "to_level": log.to_level,
                "trigger_type": log.trigger_type,
                "reason": log.reason,
                "created_at": log.created_at.isoformat(),
            }
            for log in recent_logs
        ],
    }
