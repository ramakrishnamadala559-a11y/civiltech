"""Andhra Pradesh administrative jurisdictions, departments, categories, and SLA policies."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class JurisdictionLevel(StrEnum):
    STATE = "STATE"
    DISTRICT = "DISTRICT"
    MANDAL = "MANDAL"
    GRAM_PANCHAYAT = "GRAM_PANCHAYAT"
    MUNICIPAL_CORPORATION = "MUNICIPAL_CORPORATION"
    MUNICIPALITY = "MUNICIPALITY"
    ULB = "ULB"
    WARD_SECRETARIAT = "WARD_SECRETARIAT"


class Jurisdiction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "jurisdictions"
    __table_args__ = (Index("ix_jurisdictions_level_parent", "level", "parent_id"),)

    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    lgd_code: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(150), nullable=True)
    level: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jurisdictions.id", ondelete="RESTRICT"), nullable=True
    )

    # GeoJSON stored portably; PostGIS boundary_geom column synced in PostgreSQL
    boundary_geojson: Mapped[str | None] = mapped_column(Text, nullable=True)
    centroid_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    centroid_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lon: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Provenance & Licensing
    is_authoritative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dataset_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dataset_license: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    parent = relationship("Jurisdiction", remote_side="Jurisdiction.id", lazy="select")


class GISDatasetImport(Base, UUIDPrimaryKeyMixin):
    """Audit record of GIS boundary dataset imports and provenance."""

    __tablename__ = "gis_dataset_imports"

    dataset_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    license_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_authoritative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    srid: Mapped[int] = mapped_column(Integer, default=4326, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Department(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "departments"

    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(150), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    nodal_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    helpline_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class GrievanceCategory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "grievance_categories"

    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(150), nullable=True)
    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    default_priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    department = relationship("Department", lazy="joined")


class SLAPolicy(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Configurable SLA policy matching category/department/priority/jurisdiction."""

    __tablename__ = "sla_policies"
    __table_args__ = (
        UniqueConstraint(
            "department_id",
            "category_id",
            "jurisdiction_id",
            "priority",
            name="uq_sla_policy_scope",
        ),
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=True
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("grievance_categories.id", ondelete="CASCADE"),
        nullable=True,
    )
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jurisdictions.id", ondelete="CASCADE"), nullable=True
    )
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", nullable=False)

    acknowledgement_hours: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    resolution_hours: Mapped[int] = mapped_column(Integer, default=72, nullable=False)
    escalation_l1_hours: Mapped[int] = mapped_column(Integer, default=48, nullable=False)
    escalation_l2_hours: Mapped[int] = mapped_column(Integer, default=72, nullable=False)
    escalation_l3_hours: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    business_hours_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
