"""Complaint workflow, authorization scoping, tracking OTP/claim tokens, and appeals."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import UserRole
from app.core.security import (
    generate_numeric_otp,
    generate_secure_token,
    hash_token_hmac,
    mask_email,
    mask_phone,
    verify_token_hmac,
)
from app.db.base import utcnow
from app.db.models.complaint import (
    AppealStatus,
    CitizenTrackingToken,
    Complaint,
    ComplaintAppeal,
    ComplaintAssignmentHistory,
    ComplaintComment,
    ComplaintEscalationLog,
    ComplaintPriority,
    ComplaintStatus,
    ComplaintStatusHistory,
    TrackingTokenKind,
)
from app.db.models.jurisdiction import Department, GrievanceCategory, Jurisdiction
from app.db.models.notification import NotificationChannel
from app.db.models.user import User
from app.schemas.complaint import (
    ComplaintAppealReviewRequest,
    ComplaintAssignRequest,
    ComplaintCreateRequest,
    ComplaintDetailOut,
    ComplaintEscalateRequest,
    ComplaintFeedbackRequest,
    ComplaintMarkDuplicateRequest,
    ComplaintReopenRequest,
    ComplaintStatusUpdateRequest,
    ComplaintSummaryOut,
    ComplaintTransferDepartmentRequest,
    PublicTrackingOut,
    TrackingOTPResponse,
)
from app.services.audit_service import record_audit_event
from app.services.gis_service import (
    get_descendant_jurisdiction_ids,
    get_jurisdiction_ancestors,
    route_coordinates_to_jurisdiction,
)
from app.services.notification_service import dispatch_notification
from app.services.pdf_service import generate_complaint_acknowledgement_pdf
from app.services.sla_service import calculate_sla_deadlines, resolve_sla_policy
from app.services.triage_service import analyze_grievance_triage

ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    ComplaintStatus.SUBMITTED.value: {
        ComplaintStatus.ACKNOWLEDGED.value,
        ComplaintStatus.ASSIGNED.value,
        ComplaintStatus.IN_PROGRESS.value,
        ComplaintStatus.ESCALATED.value,
        ComplaintStatus.REJECTED.value,
    },
    ComplaintStatus.ACKNOWLEDGED.value: {
        ComplaintStatus.ASSIGNED.value,
        ComplaintStatus.IN_PROGRESS.value,
        ComplaintStatus.ESCALATED.value,
        ComplaintStatus.REJECTED.value,
    },
    ComplaintStatus.ASSIGNED.value: {
        ComplaintStatus.IN_PROGRESS.value,
        ComplaintStatus.PENDING_CITIZEN.value,
        ComplaintStatus.ESCALATED.value,
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.REJECTED.value,
    },
    ComplaintStatus.IN_PROGRESS.value: {
        ComplaintStatus.PENDING_CITIZEN.value,
        ComplaintStatus.ESCALATED.value,
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.REJECTED.value,
    },
    ComplaintStatus.PENDING_CITIZEN.value: {
        ComplaintStatus.IN_PROGRESS.value,
        ComplaintStatus.ESCALATED.value,
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.CLOSED.value,
    },
    ComplaintStatus.ESCALATED.value: {
        ComplaintStatus.ASSIGNED.value,
        ComplaintStatus.IN_PROGRESS.value,
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.REJECTED.value,
    },
    ComplaintStatus.RESOLVED.value: {
        ComplaintStatus.CLOSED.value,
        ComplaintStatus.REOPENED.value,
    },
    ComplaintStatus.REOPENED.value: {
        ComplaintStatus.ASSIGNED.value,
        ComplaintStatus.IN_PROGRESS.value,
        ComplaintStatus.ESCALATED.value,
        ComplaintStatus.RESOLVED.value,
    },
    ComplaintStatus.CLOSED.value: {ComplaintStatus.REOPENED.value},
    ComplaintStatus.REJECTED.value: {ComplaintStatus.REOPENED.value},
}


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _generate_tracking_number(db: Session) -> str:
    year = utcnow().year
    for _ in range(10):
        suffix = secrets.token_hex(3).upper()
        candidate = f"AP-CP-{year}-{suffix}"
        exists = db.execute(
            select(Complaint.id).where(Complaint.tracking_number == candidate)
        ).first()
        if not exists:
            return candidate
    raise RuntimeError("Failed to generate unique tracking number")


def to_summary_out(c: Complaint) -> ComplaintSummaryOut:
    return ComplaintSummaryOut(
        id=c.id,
        tracking_number=c.tracking_number,
        title=c.title,
        status=c.status,
        priority=c.priority,
        department_id=c.department_id,
        department_name=c.department.name if c.department else None,
        category_id=c.category_id,
        category_name=c.category.name if c.category else None,
        jurisdiction_id=c.jurisdiction_id,
        jurisdiction_name=c.jurisdiction.name if c.jurisdiction else None,
        assigned_officer_id=c.assigned_officer_id,
        assigned_officer_name=c.assigned_officer.full_name if c.assigned_officer else None,
        is_overdue=c.is_overdue,
        escalation_level=c.escalation_level,
        sla_due_at=c.sla_due_at,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def to_detail_out(c: Complaint, *, include_private_pii: bool) -> ComplaintDetailOut:
    base = to_summary_out(c).model_dump()
    masked_name = "Anonymous Citizen" if c.is_anonymous else f"{c.citizen_name[0]}***"
    return ComplaintDetailOut(
        **base,
        description=c.description,
        citizen_name_masked=masked_name if not include_private_pii else c.citizen_name,
        citizen_phone_masked=mask_phone(c.citizen_phone) or "****",
        citizen_email_masked=mask_email(c.citizen_email),
        citizen_phone=c.citizen_phone if (include_private_pii and not c.is_anonymous) else None,
        citizen_email=c.citizen_email if (include_private_pii and not c.is_anonymous) else None,
        latitude=c.latitude,
        longitude=c.longitude,
        address_text=c.address_text if include_private_pii else None,
        ward_or_village=c.ward_or_village,
        gis_routing_method=c.gis_routing_method,
        acknowledged_at=c.acknowledged_at,
        sla_ack_due_at=c.sla_ack_due_at,
        resolved_at=c.resolved_at,
        closed_at=c.closed_at,
        resolution_summary=c.resolution_summary,
        citizen_rating=c.citizen_rating,
        citizen_feedback=c.citizen_feedback,
    )


def scope_complaints_query(db: Session, query: Select, user: User) -> Select:
    """Restrict complaint query according to user's RBAC role, department, and jurisdiction."""
    role = user.role
    if role == UserRole.CITIZEN.value:
        return query.where(Complaint.citizen_id == user.id)

    if role in {
        UserRole.STATE_ADMIN.value,
        UserRole.STATE_NODAL_OFFICER.value,
        UserRole.AUDITOR.value,
        UserRole.SUPER_ADMIN.value,
    }:
        return query

    if role == UserRole.GOVERNMENT_OFFICIAL.value:
        return query.where(Complaint.assigned_officer_id == user.id)

    if role == UserRole.DISTRICT_COLLECTOR.value:
        if not user.jurisdiction_id:
            return query.where(Complaint.id.is_(None))
        allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
        return query.where(Complaint.jurisdiction_id.in_(allowed_jurs))

    if role == UserRole.DEPARTMENT_HEAD.value:
        if not user.department_id:
            return query.where(Complaint.id.is_(None))
        q = query.where(Complaint.department_id == user.department_id)
        if user.jurisdiction_id:
            allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
            q = q.where(Complaint.jurisdiction_id.in_(allowed_jurs))
        return q

    if role == UserRole.DEPARTMENT_OFFICER.value:
        if not user.department_id:
            return query.where(Complaint.assigned_officer_id == user.id)
        q = query.where(Complaint.department_id == user.department_id)
        if user.jurisdiction_id:
            allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
            q = q.where(Complaint.jurisdiction_id.in_(allowed_jurs))
        return q

    if role == UserRole.SECRETARIAT_OFFICER.value:
        if not user.jurisdiction_id:
            return query.where(Complaint.assigned_officer_id == user.id)
        allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
        return query.where(Complaint.jurisdiction_id.in_(allowed_jurs))

    return query.where(Complaint.id.is_(None))


def assert_complaint_access(db: Session, complaint: Complaint, user: User) -> None:
    """Enforce server-side department/jurisdiction/ownership authorization boundary."""
    if complaint.citizen_id == user.id:
        return
    role = user.role
    if role in {
        UserRole.STATE_ADMIN.value,
        UserRole.STATE_NODAL_OFFICER.value,
        UserRole.AUDITOR.value,
        UserRole.SUPER_ADMIN.value,
    }:
        return

    if role == UserRole.GOVERNMENT_OFFICIAL.value:
        if complaint.assigned_officer_id == user.id:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Government Official may only access assigned complaints",
        )

    if role == UserRole.CITIZEN.value:
        if complaint.citizen_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you may only access your own complaints",
            )
        return

    if role == UserRole.DISTRICT_COLLECTOR.value:
        if not user.jurisdiction_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="No jurisdiction assigned"
            )
        allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
        if complaint.jurisdiction_id not in allowed_jurs:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: complaint outside your district jurisdiction",
            )
        return

    if role == UserRole.DEPARTMENT_HEAD.value:
        if complaint.department_id != user.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: complaint belongs to another department",
            )
        if user.jurisdiction_id:
            allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
            if complaint.jurisdiction_id not in allowed_jurs:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: complaint outside your jurisdiction scope",
                )
        return

    if role == UserRole.DEPARTMENT_OFFICER.value:
        if complaint.assigned_officer_id == user.id:
            return
        if complaint.department_id != user.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: complaint belongs to another department",
            )
        if user.jurisdiction_id:
            allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
            if complaint.jurisdiction_id not in allowed_jurs:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: complaint outside your jurisdiction",
                )
        return

    if role == UserRole.SECRETARIAT_OFFICER.value:
        if complaint.assigned_officer_id == user.id:
            return
        if not user.jurisdiction_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="No jurisdiction assigned"
            )
        allowed_jurs = get_descendant_jurisdiction_ids(db, user.jurisdiction_id)
        if complaint.jurisdiction_id not in allowed_jurs:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: complaint outside your secretariat/mandal jurisdiction",
            )
        return

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


def _auto_select_officer(
    db: Session, *, department_id: uuid.UUID, jurisdiction_id: uuid.UUID | None
) -> User | None:
    if jurisdiction_id is None:
        return None
    ancestors = get_jurisdiction_ancestors(db, jurisdiction_id)
    for jur in ancestors:
        dept_officer = db.execute(
            select(User)
            .where(
                User.is_active.is_(True),
                User.role == UserRole.DEPARTMENT_OFFICER.value,
                User.department_id == department_id,
                User.jurisdiction_id == jur.id,
            )
            .limit(1)
        ).scalar_one_or_none()
        if dept_officer:
            return dept_officer

    for jur in ancestors:
        govt_official = db.execute(
            select(User)
            .where(
                User.is_active.is_(True),
                User.role == UserRole.GOVERNMENT_OFFICIAL.value,
                User.department_id == department_id,
                User.jurisdiction_id == jur.id,
            )
            .limit(1)
        ).scalar_one_or_none()
        if govt_official:
            return govt_official

        sec_officer = db.execute(
            select(User)
            .where(
                User.is_active.is_(True),
                User.role == UserRole.SECRETARIAT_OFFICER.value,
                User.jurisdiction_id == jur.id,
            )
            .limit(1)
        ).scalar_one_or_none()
        if sec_officer:
            return sec_officer
    return None


def create_complaint(
    db: Session,
    payload: ComplaintCreateRequest,
    *,
    actor: User | None = None,
    ip_address: str | None = None,
) -> tuple[Complaint, str]:
    """Register a new citizen grievance with GIS routing, SLA binding, and claim token."""
    settings = get_settings()
    ai_classified = False
    ai_priority: str | None = None
    if payload.category_id is not None:
        category = db.get(GrievanceCategory, payload.category_id)
    else:
        triage = analyze_grievance_triage(
            db,
            title=payload.title,
            description=payload.description,
            latitude=payload.latitude,
            longitude=payload.longitude,
        )
        cat_id_raw = triage.get("suggested_category_id")
        if cat_id_raw:
            category = db.get(GrievanceCategory, uuid.UUID(str(cat_id_raw)))
        else:
            category = db.execute(
                select(GrievanceCategory).where(GrievanceCategory.is_active.is_(True)).limit(1)
            ).scalar_one_or_none()
        ai_classified = True
        ai_priority = triage.get("suggested_priority")

    if not category or not category.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")

    if actor is not None:
        citizen_name = payload.citizen_name or actor.full_name
        citizen_phone = payload.citizen_phone or actor.phone or ""
        citizen_email = payload.citizen_email or actor.email
        citizen_id = actor.id
    else:
        if not payload.citizen_name or not payload.citizen_phone:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="citizen_name and citizen_phone are required for unauthenticated submission",
            )
        citizen_name = payload.citizen_name
        citizen_phone = payload.citizen_phone
        citizen_email = payload.citizen_email
        citizen_id = None

    if not citizen_phone:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A valid citizen phone number is required for tracking notifications",
        )

    # GIS Spatial Routing
    jurisdiction_id = payload.jurisdiction_id
    routing_method = "MANUAL"
    if payload.latitude is not None and payload.longitude is not None:
        matched_jur, method = route_coordinates_to_jurisdiction(
            db, latitude=payload.latitude, longitude=payload.longitude
        )
        if matched_jur is not None:
            jurisdiction_id = matched_jur.id
            routing_method = method
    elif jurisdiction_id is not None:
        jur = db.get(Jurisdiction, jurisdiction_id)
        if not jur or not jur.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Jurisdiction not found"
            )

    priority = (
        payload.priority.value
        if payload.priority
        else (ai_priority or ComplaintPriority(category.default_priority).value)
    )
    policy = resolve_sla_policy(
        db,
        department_id=category.department_id,
        category_id=category.id,
        jurisdiction_id=jurisdiction_id,
        priority=priority,
    )
    now = utcnow()
    ack_due, res_due = calculate_sla_deadlines(policy, base_time=now)

    auto_officer = _auto_select_officer(
        db, department_id=category.department_id, jurisdiction_id=jurisdiction_id
    )
    initial_status = (
        ComplaintStatus.ASSIGNED.value if auto_officer else ComplaintStatus.SUBMITTED.value
    )

    tracking_number = _generate_tracking_number(db)
    complaint = Complaint(
        tracking_number=tracking_number,
        citizen_id=citizen_id,
        citizen_name=citizen_name.strip(),
        citizen_phone=citizen_phone.strip(),
        citizen_email=citizen_email.lower() if citizen_email else None,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category_id=category.id,
        department_id=category.department_id,
        jurisdiction_id=jurisdiction_id,
        assigned_officer_id=auto_officer.id if auto_officer else None,
        status=initial_status,
        priority=priority,
        channel=payload.channel,
        is_anonymous=payload.is_anonymous,
        latitude=payload.latitude,
        longitude=payload.longitude,
        address_text=payload.address_text,
        ward_or_village=payload.ward_or_village,
        gis_routing_method=routing_method,
        sla_policy_id=policy.id if policy else None,
        sla_ack_due_at=ack_due,
        sla_due_at=res_due,
    )
    db.add(complaint)
    db.flush()

    reg_note = f"Grievance registered via {payload.channel} ({routing_method})"
    if ai_classified:
        reg_note += f" • AI auto-classified to {category.name}"

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=None,
            to_status=initial_status,
            changed_by_id=actor.id if actor else None,
            remarks=reg_note,
            is_public=True,
        )
    )

    if auto_officer:
        db.add(
            ComplaintAssignmentHistory(
                complaint_id=complaint.id,
                from_officer_id=None,
                to_officer_id=auto_officer.id,
                from_department_id=None,
                to_department_id=category.department_id,
                assigned_by_id=actor.id if actor else None,
                reason="Automatic GIS jurisdiction & department routing",
            )
        )
        dispatch_notification(
            db,
            user_id=auto_officer.id,
            complaint_id=complaint.id,
            channel=NotificationChannel.IN_APP,
            subject=f"New Grievance Assigned: {tracking_number}",
            body=f"{complaint.title} ({priority})",
        )

    raw_claim_token = generate_secure_token(24)
    db.add(
        CitizenTrackingToken(
            complaint_id=complaint.id,
            token_hash=hash_token_hmac(raw_claim_token, context=f"claim:{tracking_number}"),
            token_kind=TrackingTokenKind.CLAIM_TOKEN.value,
            max_attempts=10,
            expires_at=now + timedelta(hours=settings.claim_token_expire_hours),
        )
    )

    dispatch_notification(
        db,
        user_id=citizen_id,
        complaint_id=complaint.id,
        channel=NotificationChannel.SMS,
        subject=f"Grievance Registered: {tracking_number}",
        body=(
            f"Your grievance {tracking_number} is registered with CivicPulse AP. "
            "Track using your tracking number & OTP."
        ),
        recipient_address=complaint.citizen_phone,
    )
    if complaint.citizen_email:
        dispatch_notification(
            db,
            user_id=citizen_id,
            complaint_id=complaint.id,
            channel=NotificationChannel.EMAIL,
            subject=f"CivicPulse AP Receipt: {tracking_number}",
            body=(
                f"Your grievance '{complaint.title}' has been registered. "
                f"Tracking ID: {tracking_number}"
            ),
            recipient_address=complaint.citizen_email,
        )

    record_audit_event(
        db,
        actor_id=actor.id if actor else None,
        actor_role=actor.role if actor else "PUBLIC_CITIZEN",
        action="COMPLAINT_CREATED",
        resource_type="complaint",
        resource_id=str(complaint.id),
        details={
            "tracking_number": tracking_number,
            "department_id": str(complaint.department_id),
            "jurisdiction_id": str(complaint.jurisdiction_id)
            if complaint.jurisdiction_id
            else None,
            "gis_routing_method": routing_method,
        },
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(complaint)
    return complaint, raw_claim_token


def assign_complaint(
    db: Session,
    *,
    complaint: Complaint,
    payload: ComplaintAssignRequest,
    actor: User,
    ip_address: str | None = None,
) -> Complaint:
    assert_complaint_access(db, complaint, actor)
    target_officer = db.get(User, payload.officer_id)
    if not target_officer or not target_officer.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Target officer not found or inactive"
        )
    if target_officer.role == UserRole.CITIZEN.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot assign complaint to a citizen"
        )
    if payload.target_role is not None and target_officer.role != payload.target_role.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Selected staff '{target_officer.full_name}' holds role {target_officer.role}, "
                f"expected {payload.target_role.value}"
            ),
        )

    target_dept_id = (
        payload.department_id or target_officer.department_id or complaint.department_id
    )
    if actor.role == UserRole.DEPARTMENT_HEAD.value and target_dept_id != actor.department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Department head cannot reassign outside their department",
        )

    prev_officer = complaint.assigned_officer_id
    prev_dept = complaint.department_id
    prev_status = complaint.status

    complaint.assigned_officer_id = target_officer.id
    complaint.department_id = target_dept_id
    if complaint.status in {ComplaintStatus.SUBMITTED.value, ComplaintStatus.ACKNOWLEDGED.value}:
        complaint.status = ComplaintStatus.ASSIGNED.value
        db.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                from_status=prev_status,
                to_status=ComplaintStatus.ASSIGNED.value,
                changed_by_id=actor.id,
                remarks=f"Assigned: {payload.reason}",
                is_public=True,
            )
        )

    db.add(
        ComplaintAssignmentHistory(
            complaint_id=complaint.id,
            from_officer_id=prev_officer,
            to_officer_id=target_officer.id,
            from_department_id=prev_dept,
            to_department_id=target_dept_id,
            assigned_by_id=actor.id,
            reason=payload.reason,
        )
    )
    dispatch_notification(
        db,
        user_id=target_officer.id,
        complaint_id=complaint.id,
        channel=NotificationChannel.IN_APP,
        subject=f"Assigned Grievance {complaint.tracking_number}",
        body=f"Assigned by {actor.full_name}: {payload.reason}",
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_ASSIGNED",
        resource_type="complaint",
        resource_id=str(complaint.id),
        details={
            "from_officer_id": str(prev_officer) if prev_officer else None,
            "to_officer_id": str(target_officer.id),
            "target_role": target_officer.role,
            "reason": payload.reason,
        },
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(complaint)
    return complaint


def transfer_complaint_department(
    db: Session,
    *,
    complaint: Complaint,
    payload: ComplaintTransferDepartmentRequest,
    actor: User,
    ip_address: str | None = None,
) -> Complaint:
    """Transfer a grievance across departments (District Collector / State / Admin tiers)."""
    assert_complaint_access(db, complaint, actor)
    target_dept = db.get(Department, payload.department_id)
    if not target_dept or not target_dept.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    if payload.category_id is not None:
        cat = db.get(GrievanceCategory, payload.category_id)
        if not cat or not cat.is_active or cat.department_id != target_dept.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Category not found or does not belong to target department",
            )
        complaint.category_id = cat.id

    prev_dept = complaint.department_id
    prev_officer = complaint.assigned_officer_id
    prev_status = complaint.status

    new_officer = _auto_select_officer(
        db, department_id=target_dept.id, jurisdiction_id=complaint.jurisdiction_id
    )
    complaint.department_id = target_dept.id
    complaint.assigned_officer_id = new_officer.id if new_officer else None
    if new_officer and complaint.status == ComplaintStatus.SUBMITTED.value:
        complaint.status = ComplaintStatus.ASSIGNED.value

    policy = resolve_sla_policy(
        db,
        department_id=target_dept.id,
        category_id=complaint.category_id,
        jurisdiction_id=complaint.jurisdiction_id,
        priority=complaint.priority,
    )
    if policy:
        complaint.sla_policy_id = policy.id

    db.add(
        ComplaintAssignmentHistory(
            complaint_id=complaint.id,
            from_officer_id=prev_officer,
            to_officer_id=new_officer.id if new_officer else None,
            from_department_id=prev_dept,
            to_department_id=target_dept.id,
            assigned_by_id=actor.id,
            reason=f"Department transfer: {payload.reason}",
        )
    )
    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=complaint.status,
            changed_by_id=actor.id,
            remarks=f"Transferred to {target_dept.name}: {payload.reason}",
            is_public=True,
        )
    )
    if new_officer:
        dispatch_notification(
            db,
            user_id=new_officer.id,
            complaint_id=complaint.id,
            channel=NotificationChannel.IN_APP,
            subject=f"Transferred Grievance: {complaint.tracking_number}",
            body=f"Transferred to {target_dept.name} by {actor.full_name}: {payload.reason}",
        )
    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_DEPARTMENT_TRANSFERRED",
        resource_type="complaint",
        resource_id=str(complaint.id),
        details={
            "from_department_id": str(prev_dept),
            "to_department_id": str(target_dept.id),
            "reason": payload.reason,
        },
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(complaint)
    return complaint


def mark_complaint_as_duplicate(
    db: Session,
    *,
    complaint: Complaint,
    payload: ComplaintMarkDuplicateRequest,
    actor: User,
    ip_address: str | None = None,
) -> Complaint:
    """Link a complaint as a duplicate of a primary grievance and optionally close it."""
    assert_complaint_access(db, complaint, actor)
    if payload.master_complaint_id == complaint.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A complaint cannot be marked as duplicate of itself",
        )
    master = db.get(Complaint, payload.master_complaint_id)
    if not master:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Primary complaint not found"
        )
    assert_complaint_access(db, master, actor)

    prev_status = complaint.status
    note = (
        f"Linked as duplicate of {master.tracking_number}"
        + (f": {payload.remarks}" if payload.remarks else "")
    )
    if payload.close_duplicate and complaint.status not in {
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.CLOSED.value,
        ComplaintStatus.REJECTED.value,
    }:
        complaint.status = ComplaintStatus.RESOLVED.value
        complaint.resolved_at = utcnow()
        complaint.resolution_summary = note

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=complaint.status,
            changed_by_id=actor.id,
            remarks=note,
            is_public=True,
        )
    )
    db.add(
        ComplaintComment(
            complaint_id=complaint.id,
            author_id=actor.id,
            author_role=actor.role,
            body=note,
            is_internal=False,
        )
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_MARKED_DUPLICATE",
        resource_type="complaint",
        resource_id=str(complaint.id),
        details={
            "master_complaint_id": str(master.id),
            "master_tracking_number": master.tracking_number,
        },
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(complaint)
    return complaint


def update_complaint_status(
    db: Session,
    *,
    complaint: Complaint,
    payload: ComplaintStatusUpdateRequest,
    actor: User,
    ip_address: str | None = None,
) -> Complaint:
    assert_complaint_access(db, complaint, actor)
    current = complaint.status
    target = payload.status.value
    if target not in ALLOWED_STATUS_TRANSITIONS.get(current, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid status transition from {current} to {target}",
        )

    now = utcnow()
    if target == ComplaintStatus.RESOLVED.value and not (
        payload.resolution_summary or payload.remarks
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="resolution_summary or remarks is required when resolving a complaint",
        )

    complaint.status = target
    if target == ComplaintStatus.ACKNOWLEDGED.value and not complaint.acknowledged_at:
        complaint.acknowledged_at = now
    if target == ComplaintStatus.RESOLVED.value:
        complaint.resolved_at = now
        complaint.resolution_summary = payload.resolution_summary or payload.remarks
        complaint.is_overdue = bool(
            complaint.sla_due_at and now > _ensure_aware(complaint.sla_due_at)
        )
    if target == ComplaintStatus.CLOSED.value:
        complaint.closed_at = now

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=current,
            to_status=target,
            changed_by_id=actor.id,
            remarks=payload.remarks or payload.resolution_summary,
            is_public=payload.is_public,
        )
    )
    if complaint.citizen_id:
        dispatch_notification(
            db,
            user_id=complaint.citizen_id,
            complaint_id=complaint.id,
            channel=NotificationChannel.IN_APP,
            subject=f"Grievance {complaint.tracking_number} -> {target}",
            body=payload.remarks or payload.resolution_summary or f"Status updated to {target}",
        )
    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_STATUS_CHANGED",
        resource_type="complaint",
        resource_id=str(complaint.id),
        details={"from_status": current, "to_status": target},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(complaint)
    return complaint


def escalate_complaint_manually(
    db: Session,
    *,
    complaint: Complaint,
    payload: ComplaintEscalateRequest,
    actor: User,
    ip_address: str | None = None,
) -> Complaint:
    assert_complaint_access(db, complaint, actor)
    prev_level = complaint.escalation_level
    prev_status = complaint.status
    new_level = min(prev_level + 1, 3)

    if payload.target_officer_id:
        target_officer = db.get(User, payload.target_officer_id)
        if not target_officer or not target_officer.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Target officer not found"
            )
        complaint.assigned_officer_id = target_officer.id

    complaint.escalation_level = new_level
    complaint.last_escalated_at = utcnow()
    complaint.status = ComplaintStatus.ESCALATED.value

    db.add(
        ComplaintEscalationLog(
            complaint_id=complaint.id,
            from_level=prev_level,
            to_level=new_level,
            trigger_type="MANUAL",
            escalated_by_id=actor.id,
            escalated_to_officer_id=payload.target_officer_id,
            reason=payload.reason,
        )
    )
    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev_status,
            to_status=ComplaintStatus.ESCALATED.value,
            changed_by_id=actor.id,
            remarks=f"Manual escalation L{prev_level}->L{new_level}: {payload.reason}",
            is_public=True,
        )
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_ESCALATED",
        resource_type="complaint",
        resource_id=str(complaint.id),
        details={"from_level": prev_level, "to_level": new_level, "reason": payload.reason},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(complaint)
    return complaint


def add_comment(
    db: Session,
    *,
    complaint: Complaint,
    body: str,
    is_internal: bool,
    actor: User,
) -> ComplaintComment:
    assert_complaint_access(db, complaint, actor)
    if is_internal and actor.role == UserRole.CITIZEN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Citizens cannot post internal officer notes",
        )
    comment = ComplaintComment(
        complaint_id=complaint.id,
        author_id=actor.id,
        author_role=actor.role,
        body=body.strip(),
        is_internal=is_internal,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment


def submit_appeal(
    db: Session,
    *,
    complaint: Complaint,
    reason: str,
    actor: User,
) -> ComplaintAppeal:
    assert_complaint_access(db, complaint, actor)
    if complaint.status not in {
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.CLOSED.value,
        ComplaintStatus.REJECTED.value,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Appeals can only be submitted on resolved, closed, or rejected complaints",
        )
    appeal = ComplaintAppeal(
        complaint_id=complaint.id,
        submitted_by_id=actor.id,
        reason=reason.strip(),
        status=AppealStatus.SUBMITTED.value,
    )
    db.add(appeal)
    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_APPEAL_SUBMITTED",
        resource_type="complaint",
        resource_id=str(complaint.id),
    )
    db.commit()
    db.refresh(appeal)
    return appeal


def review_appeal(
    db: Session,
    *,
    appeal: ComplaintAppeal,
    payload: ComplaintAppealReviewRequest,
    actor: User,
) -> ComplaintAppeal:
    complaint = db.get(Complaint, appeal.complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    assert_complaint_access(db, complaint, actor)

    appeal.status = payload.status.value
    appeal.decision_notes = payload.decision_notes
    appeal.reviewed_by_id = actor.id
    appeal.reviewed_at = utcnow()

    if payload.reopen_complaint or payload.status == AppealStatus.UPHELD:
        prev = complaint.status
        complaint.status = ComplaintStatus.REOPENED.value
        complaint.escalation_level = min(complaint.escalation_level + 1, 3)
        db.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                from_status=prev,
                to_status=ComplaintStatus.REOPENED.value,
                changed_by_id=actor.id,
                remarks=f"Reopened on appeal: {payload.decision_notes}",
                is_public=True,
            )
        )

    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_APPEAL_REVIEWED",
        resource_type="appeal",
        resource_id=str(appeal.id),
        details={"status": appeal.status, "reopened": payload.reopen_complaint},
    )
    db.commit()
    db.refresh(appeal)
    return appeal


def list_scoped_appeals(
    db: Session, *, user: User, status_filter: str | None = None
) -> list[ComplaintAppeal]:
    """List appeals for complaints within the reviewer's RBAC/department/jurisdiction scope."""
    scoped_complaints = scope_complaints_query(db, select(Complaint.id), user).subquery()
    q = (
        select(ComplaintAppeal)
        .where(ComplaintAppeal.complaint_id.in_(select(scoped_complaints.c.id)))
        .order_by(ComplaintAppeal.created_at.desc())
    )
    if status_filter:
        q = q.where(ComplaintAppeal.status == status_filter)
    return list(db.execute(q.limit(100)).scalars().all())


def submit_citizen_feedback(
    db: Session, *, complaint: Complaint, payload: ComplaintFeedbackRequest, actor: User
) -> Complaint:
    assert_complaint_access(db, complaint, actor)
    if complaint.citizen_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the grievance submitter can submit resolution feedback",
        )
    if complaint.status not in {ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Feedback can only be submitted after resolution",
        )
    complaint.citizen_rating = payload.rating
    complaint.citizen_feedback = payload.feedback
    db.commit()
    db.refresh(complaint)
    return complaint


def reopen_complaint(
    db: Session,
    *,
    complaint: Complaint,
    payload: ComplaintReopenRequest,
    actor: User,
    ip_address: str | None = None,
) -> Complaint:
    """Allow owning citizen or authorized official to reopen a resolved or closed grievance."""
    assert_complaint_access(db, complaint, actor)
    if complaint.status not in {
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.CLOSED.value,
        ComplaintStatus.REJECTED.value,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only resolved, closed, or rejected complaints can be reopened",
        )

    prev = complaint.status
    now = utcnow()
    policy = resolve_sla_policy(
        db,
        department_id=complaint.department_id,
        category_id=complaint.category_id,
        jurisdiction_id=complaint.jurisdiction_id,
        priority=complaint.priority,
    )
    _, res_due = calculate_sla_deadlines(policy, base_time=now)
    complaint.status = ComplaintStatus.REOPENED.value
    complaint.closed_at = None
    complaint.is_overdue = False
    complaint.sla_due_at = res_due

    prefix = (
        "Reopened by citizen" if actor.role == UserRole.CITIZEN.value else "Reopened by official"
    )
    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            from_status=prev,
            to_status=ComplaintStatus.REOPENED.value,
            changed_by_id=actor.id,
            remarks=f"{prefix}: {payload.reason.strip()}",
            is_public=True,
        )
    )
    if complaint.assigned_officer_id and complaint.assigned_officer_id != actor.id:
        dispatch_notification(
            db,
            user_id=complaint.assigned_officer_id,
            complaint_id=complaint.id,
            channel=NotificationChannel.IN_APP,
            subject=f"Grievance Reopened: {complaint.tracking_number}",
            body=payload.reason.strip()[:400],
        )

    record_audit_event(
        db,
        actor_id=actor.id,
        actor_role=actor.role,
        action="COMPLAINT_REOPENED",
        resource_type="complaint",
        resource_id=str(complaint.id),
        details={"from_status": prev, "reason": payload.reason.strip()},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(complaint)
    return complaint


def _issue_receipt_token(complaint: Complaint) -> str:
    return hash_token_hmac(
        f"{complaint.id}:{complaint.tracking_number}", context="pdf_receipt"
    )


def build_complaint_acknowledgement_pdf(db: Session, *, complaint: Complaint) -> bytes:
    """Render PDF acknowledgement receipt for a grievance."""
    return generate_complaint_acknowledgement_pdf(
        tracking_number=complaint.tracking_number,
        title=complaint.title,
        status=complaint.status,
        priority=complaint.priority,
        category_name=complaint.category.name if complaint.category else None,
        department_name=complaint.department.name if complaint.department else None,
        jurisdiction_name=complaint.jurisdiction.name if complaint.jurisdiction else None,
        officer_name=complaint.assigned_officer.full_name if complaint.assigned_officer else None,
        created_at=complaint.created_at,
        sla_ack_due_at=complaint.sla_ack_due_at,
        sla_due_at=complaint.sla_due_at,
        resolution_summary=complaint.resolution_summary,
    )


def request_tracking_otp_with_metadata(
    db: Session,
    *,
    tracking_number: str,
    phone_last4: str | None = None,
    enforce_cooldown: bool = False,
) -> TrackingOTPResponse:
    """Issue a tracking OTP and return structured expiry, resend, and masked-phone metadata."""
    settings = get_settings()
    tn = tracking_number.strip().upper()
    complaint = db.execute(
        select(Complaint).where(Complaint.tracking_number == tn)
    ).scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    if phone_last4 and not complaint.citizen_phone.endswith(phone_last4):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Phone verification mismatch"
        )

    cooldown_sec = 30
    if enforce_cooldown:
        latest = db.execute(
            select(CitizenTrackingToken)
            .where(
                CitizenTrackingToken.complaint_id == complaint.id,
                CitizenTrackingToken.token_kind == TrackingTokenKind.TRACKING_OTP.value,
                CitizenTrackingToken.is_revoked.is_(False),
            )
            .order_by(CitizenTrackingToken.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest:
            elapsed = (utcnow() - _ensure_aware(latest.created_at)).total_seconds()
            if elapsed < cooldown_sec:
                wait = max(1, int(cooldown_sec - elapsed))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Please wait {wait}s before resending OTP.",
                )

    otp = request_tracking_otp(db, tracking_number=tn, phone_last4=phone_last4)
    expires_in = settings.otp_expire_minutes * 60
    sandbox_otp = (
        otp if (settings.app_env != "production" and settings.sms_provider == "sandbox") else None
    )
    return TrackingOTPResponse(
        message="A 6-digit tracking OTP has been sent to the citizen phone number on record.",
        tracking_number=tn,
        masked_phone=mask_phone(complaint.citizen_phone) or "******",
        expires_in_seconds=expires_in,
        expires_at=utcnow() + timedelta(seconds=expires_in),
        max_attempts=settings.otp_max_attempts,
        resend_cooldown_seconds=cooldown_sec,
        sandbox_otp=sandbox_otp,
    )


def request_tracking_otp(
    db: Session, *, tracking_number: str, phone_last4: str | None = None
) -> str:
    """Issue a short-lived tracking OTP for a complaint without leaking citizen PII."""
    settings = get_settings()
    complaint = db.execute(
        select(Complaint).where(Complaint.tracking_number == tracking_number.strip().upper())
    ).scalar_one_or_none()

    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")

    if phone_last4 and not complaint.citizen_phone.endswith(phone_last4):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Phone verification mismatch"
        )

    # Revoke prior unrevoked tracking OTPs
    prior = (
        db.execute(
            select(CitizenTrackingToken).where(
                CitizenTrackingToken.complaint_id == complaint.id,
                CitizenTrackingToken.token_kind == TrackingTokenKind.TRACKING_OTP.value,
                CitizenTrackingToken.is_revoked.is_(False),
            )
        )
        .scalars()
        .all()
    )
    for p in prior:
        p.is_revoked = True

    otp = generate_numeric_otp(6)
    db.add(
        CitizenTrackingToken(
            complaint_id=complaint.id,
            token_hash=hash_token_hmac(otp, context=f"track_otp:{complaint.tracking_number}"),
            token_kind=TrackingTokenKind.TRACKING_OTP.value,
            max_attempts=settings.otp_max_attempts,
            expires_at=utcnow() + timedelta(minutes=settings.otp_expire_minutes),
        )
    )
    dispatch_notification(
        db,
        user_id=complaint.citizen_id,
        complaint_id=complaint.id,
        channel=NotificationChannel.SMS,
        subject=f"Tracking OTP for {complaint.tracking_number}",
        body=f"Your CivicPulse tracking OTP for {complaint.tracking_number} is {otp}.",
        recipient_address=complaint.citizen_phone,
    )
    db.commit()
    return otp


def _build_public_tracking_response(db: Session, complaint: Complaint) -> PublicTrackingOut:
    history = (
        db.execute(
            select(ComplaintStatusHistory)
            .where(
                ComplaintStatusHistory.complaint_id == complaint.id,
                ComplaintStatusHistory.is_public.is_(True),
            )
            .order_by(ComplaintStatusHistory.created_at.asc())
        )
        .scalars()
        .all()
    )
    timeline = [
        {
            "from_status": h.from_status,
            "to_status": h.to_status,
            "remarks": h.remarks,
            "timestamp": h.created_at.isoformat(),
        }
        for h in history
    ]

    progress_map = {
        ComplaintStatus.SUBMITTED.value: (15, 0, "Submitted"),
        ComplaintStatus.ACKNOWLEDGED.value: (30, 1, "Acknowledged"),
        ComplaintStatus.ASSIGNED.value: (45, 1, "Assigned"),
        ComplaintStatus.IN_PROGRESS.value: (68, 2, "In Progress"),
        ComplaintStatus.PENDING_CITIZEN.value: (78, 2, "Pending Citizen"),
        ComplaintStatus.ESCALATED.value: (72, 2, "Escalated"),
        ComplaintStatus.REOPENED.value: (55, 2, "Reopened"),
        ComplaintStatus.RESOLVED.value: (95, 3, "Resolved"),
        ComplaintStatus.CLOSED.value: (100, 4, "Closed"),
        ComplaintStatus.REJECTED.value: (100, 4, "Rejected"),
    }
    progress_pct, stage_idx, current_stage = progress_map.get(
        complaint.status, (20, 0, complaint.status)
    )
    stage_names = ["Submitted", "Assigned", "In Progress", "Resolved", "Closed"]
    stages = [
        {
            "name": name,
            "completed": idx < stage_idx or (idx == stage_idx and progress_pct == 100),
            "current": idx == stage_idx and progress_pct < 100,
        }
        for idx, name in enumerate(stage_names)
    ]

    now = utcnow()
    sla_remaining_hours: float | None = None
    sla_health = "ON_TRACK"
    if complaint.status in {
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.CLOSED.value,
        ComplaintStatus.REJECTED.value,
    }:
        sla_health = "COMPLETED"
    elif complaint.sla_due_at is not None:
        due = _ensure_aware(complaint.sla_due_at)
        assert due is not None
        sla_remaining_hours = round((due - now).total_seconds() / 3600.0, 1)
        if complaint.is_overdue or sla_remaining_hours < 0:
            sla_health = "OVERDUE"
        elif complaint.sla_warning_sent or sla_remaining_hours <= 6.0:
            sla_health = "WARNING"

    tier_labels = {
        0: "Field / Secretariat Officer",
        1: "L1: Department Head",
        2: "L2: District Collector",
        3: "L3: State Nodal Officer",
    }
    escalation_tier_label = tier_labels.get(complaint.escalation_level, "Field Officer")

    if complaint.status == ComplaintStatus.RESOLVED.value:
        next_action = "Please review resolution, submit 1-5 star feedback, or file an appeal."
    elif complaint.status == ComplaintStatus.CLOSED.value:
        next_action = "Grievance closed. You may still file a formal appeal if needed."
    elif complaint.status == ComplaintStatus.PENDING_CITIZEN.value:
        next_action = "Awaiting citizen clarification or supporting comment."
    elif sla_health == "OVERDUE":
        next_action = (
            f"SLA overdue; active under {escalation_tier_label} for priority redressal."
        )
    else:
        dept_label = complaint.department.name if complaint.department else "Department"
        next_action = f"Under review by {dept_label} ({escalation_tier_label})."

    officer_designation: str | None = None
    if complaint.assigned_officer:
        officer_designation = complaint.assigned_officer.role.replace("_", " ").title()

    return PublicTrackingOut(
        tracking_number=complaint.tracking_number,
        title=complaint.title,
        status=complaint.status,
        priority=complaint.priority,
        department_name=complaint.department.name if complaint.department else None,
        department_helpline=complaint.department.helpline_phone if complaint.department else None,
        category_name=complaint.category.name if complaint.category else None,
        jurisdiction_name=complaint.jurisdiction.name if complaint.jurisdiction else None,
        assigned_officer_name=(
            complaint.assigned_officer.full_name if complaint.assigned_officer else None
        ),
        assigned_officer_designation=officer_designation,
        is_overdue=complaint.is_overdue,
        escalation_level=complaint.escalation_level,
        acknowledged_at=complaint.acknowledged_at,
        sla_ack_due_at=complaint.sla_ack_due_at,
        sla_due_at=complaint.sla_due_at,
        expected_resolution_date=complaint.sla_due_at,
        resolved_at=complaint.resolved_at,
        resolution_summary=complaint.resolution_summary,
        created_at=complaint.created_at,
        updated_at=complaint.updated_at,
        progress_pct=progress_pct,
        current_stage=current_stage,
        stages=stages,
        sla_remaining_hours=sla_remaining_hours,
        sla_health=sla_health,
        escalation_tier_label=escalation_tier_label,
        next_expected_action=next_action,
        receipt_token=_issue_receipt_token(complaint),
        timeline=timeline,
    )


def verify_tracking_otp(db: Session, *, tracking_number: str, otp: str) -> PublicTrackingOut:
    tn = tracking_number.strip().upper()
    cleaned_otp = otp.strip()
    if len(cleaned_otp) != 6 or not cleaned_otp.isdigit():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="OTP must be a valid 6-digit numeric code.",
        )

    complaint = db.execute(
        select(Complaint).where(Complaint.tracking_number == tn)
    ).scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")

    token_row = db.execute(
        select(CitizenTrackingToken)
        .where(
            CitizenTrackingToken.complaint_id == complaint.id,
            CitizenTrackingToken.token_kind == TrackingTokenKind.TRACKING_OTP.value,
            CitizenTrackingToken.is_revoked.is_(False),
        )
        .order_by(CitizenTrackingToken.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if not token_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No active tracking OTP found. Request or resend a new OTP.",
        )
    if _ensure_aware(token_row.expires_at) < utcnow():
        token_row.is_revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tracking OTP has expired. Please request a new OTP.",
        )
    if token_row.attempts >= token_row.max_attempts:
        token_row.is_revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP attempts exceeded. Please request a new OTP.",
        )
    if not verify_token_hmac(cleaned_otp, token_row.token_hash, context=f"track_otp:{tn}"):
        token_row.attempts += 1
        if token_row.attempts >= token_row.max_attempts:
            token_row.is_revoked = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP attempts exceeded. Please request a new OTP.",
            )
        remaining = token_row.max_attempts - token_row.attempts
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid tracking OTP. {remaining} attempt(s) remaining.",
        )

    return _build_public_tracking_response(db, complaint)


def verify_tracking_receipt_download(
    db: Session,
    *,
    tracking_number: str,
    claim_token: str | None = None,
    receipt_token: str | None = None,
) -> tuple[Complaint, bytes]:
    tn = tracking_number.strip().upper()
    complaint = db.execute(
        select(Complaint).where(Complaint.tracking_number == tn)
    ).scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")

    if claim_token:
        verify_tracking_claim_token(db, tracking_number=tn, claim_token=claim_token)
        return complaint, build_complaint_acknowledgement_pdf(db, complaint=complaint)

    if receipt_token and secrets.compare_digest(
        receipt_token.strip(), _issue_receipt_token(complaint)
    ):
        return complaint, build_complaint_acknowledgement_pdf(db, complaint=complaint)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Valid claim token or verified tracking receipt token is required.",
    )


def verify_tracking_claim_token(
    db: Session, *, tracking_number: str, claim_token: str
) -> PublicTrackingOut:
    tn = tracking_number.strip().upper()
    complaint = db.execute(
        select(Complaint).where(Complaint.tracking_number == tn)
    ).scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")

    token_rows = (
        db.execute(
            select(CitizenTrackingToken).where(
                CitizenTrackingToken.complaint_id == complaint.id,
                CitizenTrackingToken.token_kind == TrackingTokenKind.CLAIM_TOKEN.value,
                CitizenTrackingToken.is_revoked.is_(False),
            )
        )
        .scalars()
        .all()
    )

    now = utcnow()
    for row in token_rows:
        if _ensure_aware(row.expires_at) < now:
            continue
        if verify_token_hmac(claim_token.strip(), row.token_hash, context=f"claim:{tn}"):
            return _build_public_tracking_response(db, complaint)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired claim token"
    )
