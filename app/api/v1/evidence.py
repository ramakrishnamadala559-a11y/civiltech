"""Evidence upload, malware scanning status, secure download, and retention endpoints."""

from __future__ import annotations

import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.core.rbac import Permission
from app.db.models.complaint import Complaint
from app.db.models.evidence import EvidenceAttachment
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.admin import EvidenceOut, EvidenceRetentionUpdateRequest
from app.services import complaint_service, evidence_service
from app.services.complaint_service import assert_complaint_access

router = APIRouter(prefix="/evidence", tags=["Evidence Storage & Scanning"])


@router.post(
    "/complaints/{complaint_id}/upload",
    response_model=EvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence(
    request: Request,
    complaint_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission(Permission.EVIDENCE_UPLOAD)),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    att = await evidence_service.upload_evidence_file(
        db,
        complaint=complaint,
        file=file,
        actor=current_user,
        ip_address=get_client_ip(request),
    )
    return EvidenceOut.model_validate(att)


@router.post(
    "/public-upload",
    response_model=EvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence_with_claim_token(
    request: Request,
    tracking_number: str = Form(...),
    claim_token: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    """Allow an unauthenticated ticket submitter to attach evidence using their claim token."""
    complaint_service.verify_tracking_claim_token(
        db, tracking_number=tracking_number, claim_token=claim_token
    )
    complaint = db.execute(
        select(Complaint).where(Complaint.tracking_number == tracking_number.strip().upper())
    ).scalar_one()
    att = await evidence_service.upload_evidence_file(
        db,
        complaint=complaint,
        file=file,
        actor=None,
        ip_address=get_client_ip(request),
        verify_access=False,
    )
    return EvidenceOut.model_validate(att)


@router.get("/complaints/{complaint_id}", response_model=list[EvidenceOut])
def list_complaint_evidence(
    complaint_id: uuid.UUID,
    current_user: User = Depends(require_permission(Permission.EVIDENCE_READ)),
    db: Session = Depends(get_db),
) -> list[EvidenceOut]:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    assert_complaint_access(db, complaint, current_user)
    rows = (
        db.execute(
            select(EvidenceAttachment)
            .where(EvidenceAttachment.complaint_id == complaint_id)
            .order_by(EvidenceAttachment.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [EvidenceOut.model_validate(r) for r in rows]


@router.get("/{evidence_id}/download")
def download_evidence(
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_permission(Permission.EVIDENCE_READ)),
    db: Session = Depends(get_db),
) -> Response:
    att = db.get(EvidenceAttachment, evidence_id)
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    complaint = db.get(Complaint, att.complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    assert_complaint_access(db, complaint, current_user)
    data = evidence_service.read_evidence_bytes(att)
    return Response(
        content=data,
        media_type=att.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{att.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{evidence_id}/ai-analyze")
def ai_analyze_evidence(
    evidence_id: uuid.UUID,
    current_user: User = Depends(require_permission(Permission.EVIDENCE_READ)),
    db: Session = Depends(get_db),
) -> dict:
    att = db.get(EvidenceAttachment, evidence_id)
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    complaint = db.get(Complaint, att.complaint_id)
    if not complaint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    assert_complaint_access(db, complaint, current_user)
    return evidence_service.analyze_evidence_photo(db, attachment=att, complaint=complaint)


@router.patch("/{evidence_id}/retention", response_model=EvidenceOut)
def update_retention(
    evidence_id: uuid.UUID,
    payload: EvidenceRetentionUpdateRequest,
    current_user: User = Depends(require_permission(Permission.EVIDENCE_MANAGE_RETENTION)),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    att = db.get(EvidenceAttachment, evidence_id)
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    updated = evidence_service.update_evidence_retention(
        db, attachment=att, payload=payload, actor=current_user
    )
    return EvidenceOut.model_validate(updated)


@router.post("/purge-expired")
def run_evidence_retention_purge(
    current_user: User = Depends(require_permission(Permission.EVIDENCE_MANAGE_RETENTION)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    purged = evidence_service.purge_expired_evidence(db, actor=current_user)
    return {"purged_count": purged}
