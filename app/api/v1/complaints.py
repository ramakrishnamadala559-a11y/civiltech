"""Complaint registration, scoped retrieval, assignment, escalation, appeals, and feedback."""

from __future__ import annotations

import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    get_client_ip,
    get_current_user,
    get_optional_auth,
    require_permission,
)
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.rbac import OFFICIAL_ROLES, Permission, UserRole
from app.db.models.complaint import (
    Complaint,
    ComplaintAppeal,
    ComplaintAssignmentHistory,
    ComplaintComment,
    ComplaintStatusHistory,
)
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.complaint import (
    AppealOut,
    AssignmentHistoryOut,
    CitizenAssistRequest,
    CitizenAssistResponse,
    CommentOut,
    ComplaintAppealCreateRequest,
    ComplaintAppealReviewRequest,
    ComplaintAssignRequest,
    ComplaintCommentCreateRequest,
    ComplaintCreateRequest,
    ComplaintCreateResponse,
    ComplaintDetailOut,
    ComplaintEscalateRequest,
    ComplaintFeedbackRequest,
    ComplaintMarkDuplicateRequest,
    ComplaintReopenRequest,
    ComplaintStatusUpdateRequest,
    ComplaintSummaryOut,
    ComplaintTransferDepartmentRequest,
    StatusHistoryOut,
    TriagePreviewRequest,
    TriagePreviewResponse,
)
from app.services import complaint_service, evidence_service
from app.services.triage_service import (
    analyze_grievance_triage,
    find_complaint_duplicates,
    generate_citizen_assist,
)

router = APIRouter(prefix="/complaints", tags=["Complaints & Workflows"])
settings = get_settings()


@router.post("", response_model=ComplaintCreateResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.rate_limit_auth)
def register_complaint(
    request: Request,
    payload: ComplaintCreateRequest,
    auth: AuthContext | None = Depends(get_optional_auth),
    db: Session = Depends(get_db),
) -> ComplaintCreateResponse:
    actor = auth.user if auth else None
    complaint, claim_token = complaint_service.create_complaint(
        db, payload, actor=actor, ip_address=get_client_ip(request)
    )
    return ComplaintCreateResponse(
        complaint=complaint_service.to_detail_out(complaint, include_private_pii=True),
        claim_token=claim_token,
    )


@router.post(
    "/with-images", response_model=ComplaintCreateResponse, status_code=status.HTTP_201_CREATED
)
@limiter.limit(settings.rate_limit_auth)
async def register_complaint_with_images(
    request: Request,
    payload_json: str = Form(...),
    files: list[UploadFile] = File(default=[]),
    auth: AuthContext | None = Depends(get_optional_auth),
    db: Session = Depends(get_db),
) -> ComplaintCreateResponse:
    """Register a grievance and attach up to max_evidence_per_complaint images/files atomically."""
    try:
        payload = ComplaintCreateRequest.model_validate_json(payload_json)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors()
        ) from exc

    non_empty_files = [f for f in files if f and f.filename]
    if len(non_empty_files) > settings.max_evidence_per_complaint:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Maximum {settings.max_evidence_per_complaint} files allowed when raising a ticket"
            ),
        )

    actor = auth.user if auth else None
    complaint, claim_token = complaint_service.create_complaint(
        db, payload, actor=actor, ip_address=get_client_ip(request)
    )
    uploaded_ids: list[uuid.UUID] = []
    for f in non_empty_files:
        att = await evidence_service.upload_evidence_file(
            db,
            complaint=complaint,
            file=f,
            actor=actor,
            ip_address=get_client_ip(request),
            verify_access=False,
        )
        uploaded_ids.append(att.id)

    db.refresh(complaint)
    return ComplaintCreateResponse(
        complaint=complaint_service.to_detail_out(complaint, include_private_pii=True),
        claim_token=claim_token,
        uploaded_evidence_count=len(uploaded_ids),
        evidence_ids=uploaded_ids,
    )


@router.post("/triage-preview", response_model=TriagePreviewResponse)
@limiter.limit(settings.rate_limit_default)
def preview_grievance_triage(
    request: Request,
    payload: TriagePreviewRequest,
    db: Session = Depends(get_db),
) -> TriagePreviewResponse:
    result = analyze_grievance_triage(
        db,
        title=payload.title,
        description=payload.description,
        latitude=payload.latitude,
        longitude=payload.longitude,
        jurisdiction_id=payload.jurisdiction_id,
    )
    return TriagePreviewResponse.model_validate(result)


@router.post("/ai-assist", response_model=CitizenAssistResponse)
@limiter.limit(settings.rate_limit_default)
def ai_citizen_assist(
    request: Request,
    payload: CitizenAssistRequest,
    db: Session = Depends(get_db),
) -> CitizenAssistResponse:
    result = generate_citizen_assist(
        db,
        message=payload.message,
        latitude=payload.latitude,
        longitude=payload.longitude,
        jurisdiction_id=payload.jurisdiction_id,
        language=payload.language,
    )
    return CitizenAssistResponse.model_validate(result)


@router.get("/appeals", response_model=list[AppealOut])
def list_appeals(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_permission(Permission.COMPLAINT_REVIEW_APPEAL)),
    db: Session = Depends(get_db),
) -> list[AppealOut]:
    rows = complaint_service.list_scoped_appeals(db, user=current_user, status_filter=status_filter)
    return [AppealOut.model_validate(r) for r in rows]


@router.get("", response_model=list[ComplaintSummaryOut])
def list_complaints(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = None,
    department_id: uuid.UUID | None = None,
    jurisdiction_id: uuid.UUID | None = None,
    assigned_to_me: bool = False,
    my_submissions: bool = False,
    overdue_only: bool = False,
    search: str | None = Query(default=None, alias="q", max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ComplaintSummaryOut]:
    if my_submissions:
        q = (
            select(Complaint)
            .where(Complaint.citizen_id == current_user.id)
            .order_by(Complaint.created_at.desc())
        )
    else:
        q = complaint_service.scope_complaints_query(
            db, select(Complaint).order_by(Complaint.created_at.desc()), current_user
        )
    if status_filter:
        q = q.where(Complaint.status == status_filter)
    if priority:
        q = q.where(Complaint.priority == priority)
    if department_id:
        q = q.where(Complaint.department_id == department_id)
    if jurisdiction_id:
        desc_ids = complaint_service.get_descendant_jurisdiction_ids(db, jurisdiction_id)
        if desc_ids:
            q = q.where(Complaint.jurisdiction_id.in_(desc_ids))
        else:
            q = q.where(Complaint.id.is_(None))
    if assigned_to_me:
        q = q.where(Complaint.assigned_officer_id == current_user.id)
    if overdue_only:
        q = q.where(Complaint.is_overdue.is_(True))
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.where(
            or_(
                Complaint.tracking_number.ilike(term),
                Complaint.title.ilike(term),
                Complaint.description.ilike(term),
            )
        )

    rows = db.execute(q.offset(offset).limit(limit)).scalars().all()
    return [complaint_service.to_summary_out(c) for c in rows]


@router.get("/{complaint_id}", response_model=ComplaintDetailOut)
def get_complaint(
    complaint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    complaint_service.assert_complaint_access(db, complaint, current_user)
    include_pii = (
        complaint.citizen_id == current_user.id or current_user.role != UserRole.AUDITOR.value
    )
    return complaint_service.to_detail_out(complaint, include_private_pii=include_pii)


@router.post("/{complaint_id}/assign", response_model=ComplaintDetailOut)
def assign_complaint(
    request: Request,
    complaint_id: uuid.UUID,
    payload: ComplaintAssignRequest,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_ASSIGN)),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    updated = complaint_service.assign_complaint(
        db,
        complaint=complaint,
        payload=payload,
        actor=current_user,
        ip_address=get_client_ip(request),
    )
    return complaint_service.to_detail_out(updated, include_private_pii=True)


@router.post("/{complaint_id}/transfer-department", response_model=ComplaintDetailOut)
def transfer_department(
    request: Request,
    complaint_id: uuid.UUID,
    payload: ComplaintTransferDepartmentRequest,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_TRANSFER_DEPARTMENT)),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    updated = complaint_service.transfer_complaint_department(
        db,
        complaint=complaint,
        payload=payload,
        actor=current_user,
        ip_address=get_client_ip(request),
    )
    return complaint_service.to_detail_out(updated, include_private_pii=True)


@router.patch("/{complaint_id}/status", response_model=ComplaintDetailOut)
def update_status(
    request: Request,
    complaint_id: uuid.UUID,
    payload: ComplaintStatusUpdateRequest,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_UPDATE_STATUS)),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    updated = complaint_service.update_complaint_status(
        db,
        complaint=complaint,
        payload=payload,
        actor=current_user,
        ip_address=get_client_ip(request),
    )
    return complaint_service.to_detail_out(updated, include_private_pii=True)


@router.get("/{complaint_id}/duplicates")
def list_complaint_duplicates(
    complaint_id: uuid.UUID,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_READ_SCOPED)),
    db: Session = Depends(get_db),
) -> list[dict]:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    complaint_service.assert_complaint_access(db, complaint, current_user)
    return find_complaint_duplicates(db, complaint=complaint)


@router.post("/{complaint_id}/mark-duplicate", response_model=ComplaintDetailOut)
def mark_duplicate_complaint(
    request: Request,
    complaint_id: uuid.UUID,
    payload: ComplaintMarkDuplicateRequest,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_UPDATE_STATUS)),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    updated = complaint_service.mark_complaint_as_duplicate(
        db,
        complaint=complaint,
        payload=payload,
        actor=current_user,
        ip_address=get_client_ip(request),
    )
    return complaint_service.to_detail_out(updated, include_private_pii=True)


@router.post("/{complaint_id}/escalate", response_model=ComplaintDetailOut)
def escalate_complaint(
    request: Request,
    complaint_id: uuid.UUID,
    payload: ComplaintEscalateRequest,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_ESCALATE)),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    updated = complaint_service.escalate_complaint_manually(
        db,
        complaint=complaint,
        payload=payload,
        actor=current_user,
        ip_address=get_client_ip(request),
    )
    return complaint_service.to_detail_out(updated, include_private_pii=True)


@router.get("/{complaint_id}/history/assignments", response_model=list[AssignmentHistoryOut])
def get_assignment_history(
    complaint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AssignmentHistoryOut]:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    complaint_service.assert_complaint_access(db, complaint, current_user)
    rows = (
        db.execute(
            select(ComplaintAssignmentHistory)
            .where(ComplaintAssignmentHistory.complaint_id == complaint_id)
            .order_by(ComplaintAssignmentHistory.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [AssignmentHistoryOut.model_validate(r) for r in rows]


@router.get("/{complaint_id}/history/status", response_model=list[StatusHistoryOut])
def get_status_history(
    complaint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[StatusHistoryOut]:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    complaint_service.assert_complaint_access(db, complaint, current_user)
    q = select(ComplaintStatusHistory).where(ComplaintStatusHistory.complaint_id == complaint_id)
    if current_user.role == UserRole.CITIZEN.value:
        q = q.where(ComplaintStatusHistory.is_public.is_(True))
    rows = db.execute(q.order_by(ComplaintStatusHistory.created_at.asc())).scalars().all()
    return [StatusHistoryOut.model_validate(r) for r in rows]


@router.post(
    "/{complaint_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED
)
def post_comment(
    complaint_id: uuid.UUID,
    payload: ComplaintCommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    comment = complaint_service.add_comment(
        db,
        complaint=complaint,
        body=payload.body,
        is_internal=payload.is_internal,
        actor=current_user,
    )
    return CommentOut.model_validate(comment)


@router.get("/{complaint_id}/comments", response_model=list[CommentOut])
def list_comments(
    complaint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CommentOut]:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    complaint_service.assert_complaint_access(db, complaint, current_user)
    q = select(ComplaintComment).where(ComplaintComment.complaint_id == complaint_id)
    if UserRole(current_user.role) not in OFFICIAL_ROLES:
        q = q.where(ComplaintComment.is_internal.is_(False))
    rows = db.execute(q.order_by(ComplaintComment.created_at.asc())).scalars().all()
    return [CommentOut.model_validate(r) for r in rows]


@router.post(
    "/{complaint_id}/appeals", response_model=AppealOut, status_code=status.HTTP_201_CREATED
)
def create_appeal(
    complaint_id: uuid.UUID,
    payload: ComplaintAppealCreateRequest,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_APPEAL)),
    db: Session = Depends(get_db),
) -> AppealOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    appeal = complaint_service.submit_appeal(
        db, complaint=complaint, reason=payload.reason, actor=current_user
    )
    return AppealOut.model_validate(appeal)


@router.post("/appeals/{appeal_id}/review", response_model=AppealOut)
def review_appeal(
    appeal_id: uuid.UUID,
    payload: ComplaintAppealReviewRequest,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_REVIEW_APPEAL)),
    db: Session = Depends(get_db),
) -> AppealOut:
    appeal = db.get(ComplaintAppeal, appeal_id)
    if not appeal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appeal not found")
    updated = complaint_service.review_appeal(
        db, appeal=appeal, payload=payload, actor=current_user
    )
    return AppealOut.model_validate(updated)


@router.post("/{complaint_id}/feedback", response_model=ComplaintDetailOut)
def submit_feedback(
    complaint_id: uuid.UUID,
    payload: ComplaintFeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    updated = complaint_service.submit_citizen_feedback(
        db, complaint=complaint, payload=payload, actor=current_user
    )
    return complaint_service.to_detail_out(updated, include_private_pii=True)


@router.post("/{complaint_id}/reopen", response_model=ComplaintDetailOut)
def reopen_complaint(
    request: Request,
    complaint_id: uuid.UUID,
    payload: ComplaintReopenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplaintDetailOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    updated = complaint_service.reopen_complaint(
        db,
        complaint=complaint,
        payload=payload,
        actor=current_user,
        ip_address=get_client_ip(request),
    )
    return complaint_service.to_detail_out(updated, include_private_pii=True)


@router.get("/{complaint_id}/acknowledgement.pdf")
def download_acknowledgement_pdf(
    complaint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    complaint_service.assert_complaint_access(db, complaint, current_user)
    pdf_bytes = complaint_service.build_complaint_acknowledgement_pdf(db, complaint=complaint)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="CivicPulse-Ack-{complaint.tracking_number}.pdf"'
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )
