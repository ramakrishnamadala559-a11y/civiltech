"""Schemas for jurisdictions, GIS import, departments, SLA, evidence, notifications, audit."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.db.models.complaint import ComplaintPriority
from app.db.models.jurisdiction import JurisdictionLevel


class DepartmentCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=50, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(..., min_length=2, max_length=150)
    name_te: str | None = Field(default=None, max_length=150)
    description: str | None = None
    nodal_email: EmailStr | None = None
    helpline_phone: str | None = Field(default=None, max_length=30)


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    name_te: str | None
    description: str | None
    nodal_email: str | None
    helpline_phone: str | None
    is_active: bool


class CategoryCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(..., min_length=2, max_length=150)
    name_te: str | None = Field(default=None, max_length=150)
    department_id: uuid.UUID
    default_priority: ComplaintPriority = ComplaintPriority.MEDIUM
    description: str | None = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    name_te: str | None
    department_id: uuid.UUID
    default_priority: str
    description: str | None
    is_active: bool


class JurisdictionCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64, pattern=r"^[A-Z0-9_-]+$")
    lgd_code: str | None = Field(default=None, max_length=32)
    name: str = Field(..., min_length=2, max_length=150)
    name_te: str | None = Field(default=None, max_length=150)
    level: JurisdictionLevel
    parent_id: uuid.UUID | None = None
    boundary_geojson: dict[str, Any] | None = None
    is_authoritative: bool = False
    dataset_source: str | None = None
    dataset_license: str | None = None


class JurisdictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    lgd_code: str | None
    name: str
    name_te: str | None
    level: str
    parent_id: uuid.UUID | None
    centroid_lat: float | None
    centroid_lon: float | None
    is_authoritative: bool
    dataset_source: str | None
    dataset_license: str | None
    is_active: bool


class GISImportRequest(BaseModel):
    dataset_name: str = Field(..., min_length=3, max_length=150)
    source_name: str = Field(..., min_length=3, max_length=255)
    license_name: str = Field(..., min_length=3, max_length=255)
    is_authoritative: bool = False
    feature_collection: dict[str, Any]
    notes: str | None = None


class GISLookupResponse(BaseModel):
    matched: bool
    method: str
    jurisdiction: JurisdictionOut | None = None
    hierarchy: list[JurisdictionOut] = []


class SLAPolicyCreateRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=150)
    department_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    jurisdiction_id: uuid.UUID | None = None
    priority: ComplaintPriority = ComplaintPriority.MEDIUM
    acknowledgement_hours: int = Field(default=12, ge=1, le=720)
    resolution_hours: int = Field(default=72, ge=1, le=8760)
    escalation_l1_hours: int = Field(default=48, ge=1, le=8760)
    escalation_l2_hours: int = Field(default=72, ge=1, le=8760)
    escalation_l3_hours: int = Field(default=120, ge=1, le=8760)
    business_hours_only: bool = False


class SLAPolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    department_id: uuid.UUID | None
    category_id: uuid.UUID | None
    jurisdiction_id: uuid.UUID | None
    priority: str
    acknowledgement_hours: int
    resolution_hours: int
    escalation_l1_hours: int
    escalation_l2_hours: int
    escalation_l3_hours: int
    business_hours_only: bool
    is_active: bool


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    original_filename: str
    content_type: str
    size_bytes: int
    sha256_checksum: str
    scan_status: str
    scanner_engine: str
    is_quarantined: bool
    is_redacted: bool
    legal_hold: bool
    retain_until: datetime
    created_at: datetime


class EvidenceRetentionUpdateRequest(BaseModel):
    legal_hold: bool | None = None
    is_redacted: bool | None = None
    retain_until: datetime | None = None


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID | None
    channel: str
    subject: str
    body: str
    status: str
    provider_name: str
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sequence_number: int
    actor_id: uuid.UUID | None
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    ip_address: str | None
    details_json: str
    prev_hash: str
    entry_hash: str
    created_at: datetime


class AuditChainVerifyResponse(BaseModel):
    valid: bool
    total_entries: int
    first_broken_sequence: int | None = None
    message: str
