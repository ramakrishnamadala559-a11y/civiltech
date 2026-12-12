"""Departments, categories, AP administrative jurisdictions, and GIS spatial routing endpoints."""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_optional_auth, require_permission
from app.core.rbac import OFFICIAL_ROLES, Permission, UserRole
from app.db.base import utcnow
from app.db.models.complaint import Complaint, ComplaintStatus
from app.db.models.jurisdiction import (
    Department,
    GISDatasetImport,
    GrievanceCategory,
    Jurisdiction,
)
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.admin import (
    CategoryCreateRequest,
    CategoryOut,
    DepartmentCreateRequest,
    DepartmentOut,
    GISImportRequest,
    GISLookupResponse,
    JurisdictionCreateRequest,
    JurisdictionOut,
)
from app.services import complaint_service, gis_service
from app.services.audit_service import record_audit_event

router = APIRouter(tags=["Departments, Categories & GIS Routing"])


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(db: Session = Depends(get_db)) -> list[DepartmentOut]:
    rows = (
        db.execute(
            select(Department).where(Department.is_active.is_(True)).order_by(Department.name.asc())
        )
        .scalars()
        .all()
    )
    return [DepartmentOut.model_validate(r) for r in rows]


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreateRequest,
    current_user: User = Depends(require_permission(Permission.DEPARTMENT_MANAGE)),
    db: Session = Depends(get_db),
) -> DepartmentOut:
    existing = db.execute(
        select(Department).where(Department.code == payload.code)
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Department code already exists"
        )
    dept = Department(**payload.model_dump())
    db.add(dept)
    db.flush()
    record_audit_event(
        db,
        actor_id=current_user.id,
        actor_role=current_user.role,
        action="DEPARTMENT_CREATED",
        resource_type="department",
        resource_id=str(dept.id),
        details={"code": dept.code},
    )
    db.commit()
    db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    department_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[CategoryOut]:
    q = select(GrievanceCategory).where(GrievanceCategory.is_active.is_(True))
    if department_id:
        q = q.where(GrievanceCategory.department_id == department_id)
    rows = db.execute(q.order_by(GrievanceCategory.name.asc())).scalars().all()
    return [CategoryOut.model_validate(r) for r in rows]


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreateRequest,
    current_user: User = Depends(require_permission(Permission.DEPARTMENT_MANAGE)),
    db: Session = Depends(get_db),
) -> CategoryOut:
    if not db.get(Department, payload.department_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    existing = db.execute(
        select(GrievanceCategory).where(GrievanceCategory.code == payload.code)
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Category code already exists"
        )
    cat = GrievanceCategory(
        code=payload.code,
        name=payload.name,
        name_te=payload.name_te,
        department_id=payload.department_id,
        default_priority=payload.default_priority.value,
        description=payload.description,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return CategoryOut.model_validate(cat)


@router.get("/jurisdictions", response_model=list[JurisdictionOut])
def list_jurisdictions(
    level: str | None = None,
    parent_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[JurisdictionOut]:
    q = select(Jurisdiction).where(Jurisdiction.is_active.is_(True))
    if level:
        lvl = level.upper()
        if lvl == "ULB":
            q = q.where(Jurisdiction.level.in_(["ULB", "MUNICIPAL_CORPORATION", "MUNICIPALITY"]))
        else:
            q = q.where(Jurisdiction.level == lvl)
    if parent_id:
        q = q.where(Jurisdiction.parent_id == parent_id)
    rows = db.execute(q.order_by(Jurisdiction.name.asc())).scalars().all()
    return [JurisdictionOut.model_validate(r) for r in rows]


@router.post("/jurisdictions", response_model=JurisdictionOut, status_code=status.HTTP_201_CREATED)
def create_jurisdiction(
    payload: JurisdictionCreateRequest,
    current_user: User = Depends(require_permission(Permission.GIS_MANAGE)),
    db: Session = Depends(get_db),
) -> JurisdictionOut:
    existing = db.execute(
        select(Jurisdiction).where(Jurisdiction.code == payload.code)
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Jurisdiction code already exists"
        )
    geojson_str = None
    clat = clon = min_lat = min_lon = max_lat = max_lon = None
    if payload.boundary_geojson:
        clat, clon, min_lat, min_lon, max_lat, max_lon = gis_service._extract_geometry_bounds(
            payload.boundary_geojson
        )
        geojson_str = json.dumps(payload.boundary_geojson)

    jur = Jurisdiction(
        code=payload.code,
        lgd_code=payload.lgd_code,
        name=payload.name,
        name_te=payload.name_te,
        level=payload.level.value,
        parent_id=payload.parent_id,
        boundary_geojson=geojson_str,
        centroid_lat=clat,
        centroid_lon=clon,
        bbox_min_lat=min_lat,
        bbox_min_lon=min_lon,
        bbox_max_lat=max_lat,
        bbox_max_lon=max_lon,
        is_authoritative=payload.is_authoritative,
        dataset_source=payload.dataset_source,
        dataset_license=payload.dataset_license,
    )
    db.add(jur)
    db.commit()
    db.refresh(jur)
    return JurisdictionOut.model_validate(jur)


@router.get("/gis/lookup", response_model=GISLookupResponse)
def gis_point_lookup(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    db: Session = Depends(get_db),
) -> GISLookupResponse:
    matched, method = gis_service.route_coordinates_to_jurisdiction(db, latitude=lat, longitude=lon)
    if not matched:
        return GISLookupResponse(matched=False, method=method)
    chain = gis_service.get_jurisdiction_ancestors(db, matched.id)
    return GISLookupResponse(
        matched=True,
        method=method,
        jurisdiction=JurisdictionOut.model_validate(matched),
        hierarchy=[JurisdictionOut.model_validate(item) for item in chain],
    )


@router.get("/gis/map-data")
def gis_smart_map_data(
    auth: AuthContext | None = Depends(get_optional_auth),
    db: Session = Depends(get_db),
) -> dict:
    """Return GeoJSON boundary polygons and non-PII complaint hotspot coordinates."""
    jurs = (
        db.execute(
            select(Jurisdiction)
            .where(Jurisdiction.is_active.is_(True))
            .order_by(Jurisdiction.level)
        )
        .scalars()
        .all()
    )

    terminal = {
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.CLOSED.value,
        ComplaintStatus.REJECTED.value,
    }

    if auth and UserRole(auth.user.role) in OFFICIAL_ROLES:
        q = complaint_service.scope_complaints_query(db, select(Complaint), auth.user)
        complaints = db.execute(q.order_by(Complaint.created_at.desc()).limit(300)).scalars().all()
    else:
        complaints = (
            db.execute(select(Complaint).order_by(Complaint.created_at.desc()).limit(300))
            .scalars()
            .all()
        )

    jur_counts: dict[str, dict[str, int]] = {}
    hotspots: list[dict] = []
    for c in complaints:
        j_key = str(c.jurisdiction_id) if c.jurisdiction_id else "UNASSIGNED"
        entry = jur_counts.setdefault(j_key, {"total": 0, "open": 0, "overdue": 0})
        entry["total"] += 1
        if c.status not in terminal:
            entry["open"] += 1
        if c.is_overdue:
            entry["overdue"] += 1

        if c.latitude is not None and c.longitude is not None:
            is_official = bool(auth and UserRole(auth.user.role) in OFFICIAL_ROLES)
            hotspots.append(
                {
                    "tracking_number": c.tracking_number if is_official else "PUBLIC-HOTSPOT",
                    "title": (
                        c.title if is_official else (c.category.name if c.category else "Issue")
                    ),
                    "status": c.status,
                    "priority": c.priority,
                    "is_overdue": c.is_overdue,
                    "latitude": round(c.latitude, 4 if is_official else 2),
                    "longitude": round(c.longitude, 4 if is_official else 2),
                    "jurisdiction_name": c.jurisdiction.name if c.jurisdiction else None,
                    "department_name": c.department.name if c.department else None,
                }
            )

    polygons: list[dict] = []
    min_lats, max_lats, min_lons, max_lons = [], [], [], []
    for j in jurs:
        geom = None
        if j.boundary_geojson:
            try:
                geom = json.loads(j.boundary_geojson)
            except ValueError:
                geom = None
        if j.bbox_min_lat is not None and j.bbox_max_lat is not None:
            min_lats.append(j.bbox_min_lat)
            max_lats.append(j.bbox_max_lat)
        if j.bbox_min_lon is not None and j.bbox_max_lon is not None:
            min_lons.append(j.bbox_min_lon)
            max_lons.append(j.bbox_max_lon)

        stats = jur_counts.get(str(j.id), {"total": 0, "open": 0, "overdue": 0})
        polygons.append(
            {
                "id": str(j.id),
                "code": j.code,
                "name": j.name,
                "name_te": j.name_te,
                "level": j.level,
                "is_authoritative": j.is_authoritative,
                "centroid_lat": j.centroid_lat,
                "centroid_lon": j.centroid_lon,
                "total_complaints": stats["total"],
                "open_complaints": stats["open"],
                "overdue_complaints": stats["overdue"],
                "geometry": geom,
            }
        )

    bounds = {
        "min_lat": min(min_lats) if min_lats else 12.6,
        "max_lat": max(max_lats) if max_lats else 19.2,
        "min_lon": min(min_lons) if min_lons else 76.7,
        "max_lon": max(max_lons) if max_lons else 84.8,
    }
    return {
        "bounds": bounds,
        "polygons": polygons,
        "hotspots": hotspots[:150],
        "generated_at": utcnow().isoformat(),
    }


@router.post("/gis/import", status_code=status.HTTP_201_CREATED)
def import_gis_boundaries(
    payload: GISImportRequest,
    current_user: User = Depends(require_permission(Permission.GIS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    imp = gis_service.import_geojson_boundaries(
        db,
        dataset_name=payload.dataset_name,
        source_name=payload.source_name,
        license_name=payload.license_name,
        is_authoritative=payload.is_authoritative,
        feature_collection=payload.feature_collection,
        actor=current_user,
        notes=payload.notes,
    )
    return {
        "import_id": str(imp.id),
        "dataset_name": imp.dataset_name,
        "feature_count": imp.feature_count,
        "is_authoritative": imp.is_authoritative,
        "file_sha256": imp.file_sha256,
    }


@router.get("/gis/imports")
def list_gis_imports(
    current_user: User = Depends(require_permission(Permission.GIS_READ)),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.execute(select(GISDatasetImport).order_by(GISDatasetImport.imported_at.desc()))
        .scalars()
        .all()
    )
    return [
        {
            "id": str(r.id),
            "dataset_name": r.dataset_name,
            "source_name": r.source_name,
            "license_name": r.license_name,
            "is_authoritative": r.is_authoritative,
            "feature_count": r.feature_count,
            "file_sha256": r.file_sha256,
            "imported_at": r.imported_at.isoformat(),
        }
        for r in rows
    ]
