"""Complaint, tracking, assignment, escalation, appeal, and feedback schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.rbac import UserRole
from app.db.models.complaint import AppealStatus, ComplaintPriority, ComplaintStatus


class ComplaintCreateRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=15, max_length=5000)
    category_id: uuid.UUID | None = None
    priority: ComplaintPriority | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    jurisdiction_id: uuid.UUID | None = None
    address_text: str | None = Field(default=None, max_length=500)
    ward_or_village: str | None = Field(default=None, max_length=150)
    channel: str = Field(
        default="WEB", pattern=r"^(WEB|MOBILE|CALL_CENTER|SECRETARIAT|WHATSAPP)$"
    )
    is_anonymous: bool = False

    # Required if submitted without authenticated citizen session
    citizen_name: str | None = Field(default=None, min_length=2, max_length=150)
    citizen_phone: str | None = Field(default=None, pattern=r"^\+?[0-9]{10,15}$")
    citizen_email: EmailStr | None = None


class ComplaintAssignRequest(BaseModel):
    officer_id: uuid.UUID
    department_id: uuid.UUID | None = None
    target_role: UserRole | None = None
    reason: str = Field(..., min_length=3, max_length=255)


class ComplaintTransferDepartmentRequest(BaseModel):
    department_id: uuid.UUID
    category_id: uuid.UUID | None = None
    reason: str = Field(..., min_length=5, max_length=255)


class ComplaintStatusUpdateRequest(BaseModel):
    status: ComplaintStatus
    remarks: str | None = Field(default=None, max_length=2000)
    resolution_summary: str | None = Field(default=None, max_length=3000)
    is_public: bool = True


class ComplaintEscalateRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=255)
    target_officer_id: uuid.UUID | None = None


class ComplaintCommentCreateRequest(BaseModel):
    body: str = Field(..., min_length=2, max_length=2000)
    is_internal: bool = False


class ComplaintFeedbackRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    feedback: str | None = Field(default=None, max_length=1500)


class ComplaintAppealCreateRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=3000)


class ComplaintAppealReviewRequest(BaseModel):
    status: AppealStatus
    decision_notes: str = Field(..., min_length=5, max_length=3000)
    reopen_complaint: bool = False


class ComplaintReopenRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=2000)


class TrackingOTPRequest(BaseModel):
    tracking_number: str = Field(..., min_length=6, max_length=32)
    phone_last4: str | None = Field(default=None, min_length=4, max_length=4, pattern=r"^[0-9]{4}$")


class TrackingOTPResponse(BaseModel):
    message: str
    tracking_number: str
    masked_phone: str
    expires_in_seconds: int
    expires_at: datetime
    max_attempts: int
    resend_cooldown_seconds: int = 30
    sandbox_otp: str | None = None


class TrackingVerifyOTPRequest(BaseModel):
    tracking_number: str = Field(..., min_length=6, max_length=32)
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class TrackingClaimRequest(BaseModel):
    tracking_number: str = Field(..., min_length=6, max_length=32)
    claim_token: str = Field(..., min_length=16, max_length=256)


class TrackingReceiptDownloadRequest(BaseModel):
    tracking_number: str = Field(..., min_length=6, max_length=32)
    claim_token: str | None = Field(default=None, min_length=16, max_length=256)
    receipt_token: str | None = Field(default=None, min_length=16, max_length=256)


class ComplaintSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tracking_number: str
    title: str
    status: str
    priority: str
    department_id: uuid.UUID
    department_name: str | None = None
    category_id: uuid.UUID
    category_name: str | None = None
    jurisdiction_id: uuid.UUID | None = None
    jurisdiction_name: str | None = None
    assigned_officer_id: uuid.UUID | None = None
    assigned_officer_name: str | None = None
    is_overdue: bool
    escalation_level: int
    sla_due_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ComplaintDetailOut(ComplaintSummaryOut):
    description: str
    citizen_name_masked: str
    citizen_phone_masked: str
    citizen_email_masked: str | None = None
    # Unmasked contact fields only populated for authorized officers or owning citizen
    citizen_phone: str | None = None
    citizen_email: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    address_text: str | None = None
    ward_or_village: str | None = None
    gis_routing_method: str
    acknowledged_at: datetime | None = None
    sla_ack_due_at: datetime | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    resolution_summary: str | None = None
    citizen_rating: int | None = None
    citizen_feedback: str | None = None


class ComplaintCreateResponse(BaseModel):
    complaint: ComplaintDetailOut
    claim_token: str
    claim_token_note: str = (
        "Store this claim token securely; it is shown once."  # noqa: S105
    )
    uploaded_evidence_count: int = 0
    evidence_ids: list[uuid.UUID] = []


class PublicTrackingOut(BaseModel):
    tracking_number: str
    title: str
    status: str
    priority: str
    department_name: str | None
    department_helpline: str | None = None
    category_name: str | None
    jurisdiction_name: str | None
    assigned_officer_name: str | None = None
    assigned_officer_designation: str | None = None
    is_overdue: bool
    escalation_level: int
    acknowledged_at: datetime | None = None
    sla_ack_due_at: datetime | None = None
    sla_due_at: datetime | None
    expected_resolution_date: datetime | None = None
    resolved_at: datetime | None
    resolution_summary: str | None
    created_at: datetime
    updated_at: datetime
    progress_pct: int = 0
    current_stage: str = "Submitted"
    stages: list[dict] = []
    sla_remaining_hours: float | None = None
    sla_health: str = "ON_TRACK"
    escalation_tier_label: str = "Field Officer"
    next_expected_action: str = ""
    receipt_token: str | None = None
    timeline: list[dict]


class AssignmentHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    from_officer_id: uuid.UUID | None
    to_officer_id: uuid.UUID | None
    from_department_id: uuid.UUID | None
    to_department_id: uuid.UUID | None
    assigned_by_id: uuid.UUID | None
    reason: str
    created_at: datetime


class StatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    from_status: str | None
    to_status: str
    changed_by_id: uuid.UUID | None
    remarks: str | None
    is_public: bool
    created_at: datetime


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    author_id: uuid.UUID | None
    author_role: str
    body: str
    is_internal: bool
    created_at: datetime


class AppealOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    submitted_by_id: uuid.UUID | None
    reason: str
    status: str
    reviewed_by_id: uuid.UUID | None
    decision_notes: str | None
    reviewed_at: datetime | None
    created_at: datetime


class TriagePreviewRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=5000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    jurisdiction_id: uuid.UUID | None = None


class DuplicateCandidateOut(BaseModel):
    tracking_number: str
    title: str
    status: str
    jurisdiction_name: str | None = None
    similarity_score: float
    distance_km: float | None = None


class TriagePreviewResponse(BaseModel):
    suggested_category_id: uuid.UUID | None = None
    suggested_category_code: str | None = None
    suggested_category_name: str | None = None
    suggested_department_name: str | None = None
    suggested_priority: str
    confidence: float
    matched_keywords: list[str]
    urgency_reason: str
    potential_duplicates: list[DuplicateCandidateOut]


class CitizenAssistRequest(BaseModel):
    message: str = Field(..., min_length=3, max_length=2000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    jurisdiction_id: uuid.UUID | None = None
    language: str = Field(default="en", pattern=r"^(en|te)$")


class CitizenAssistResponse(BaseModel):
    reply: str
    spoken_summary: str
    language: str
    intent: str
    draft_title: str | None = None
    draft_description: str | None = None
    suggested_category_id: uuid.UUID | None = None
    suggested_category_code: str | None = None
    suggested_category_name: str | None = None
    suggested_department_name: str | None = None
    suggested_priority: str
    confidence: float
    estimated_ack_hours: int | None = None
    estimated_resolution_hours: int | None = None
    matched_jurisdiction_name: str | None = None
    checklist: list[str]
    potential_duplicates: list[DuplicateCandidateOut]


class ComplaintMarkDuplicateRequest(BaseModel):
    master_complaint_id: uuid.UUID
    remarks: str | None = Field(default=None, max_length=500)
    close_duplicate: bool = True
