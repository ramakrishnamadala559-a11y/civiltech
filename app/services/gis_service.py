"""GIS spatial boundary import, PostGIS/Shapely point-in-polygon routing, and hierarchy queries."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from typing import Any

from fastapi import HTTPException, status
from shapely.geometry import Point, shape
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.jurisdiction import GISDatasetImport, Jurisdiction, JurisdictionLevel
from app.db.models.user import User
from app.services.audit_service import record_audit_event

logger = logging.getLogger("civicpulse.gis")

LEVEL_SPECIFICITY_ORDER: dict[str, int] = {
    JurisdictionLevel.WARD_SECRETARIAT.value: 6,
    JurisdictionLevel.GRAM_PANCHAYAT.value: 5,
    JurisdictionLevel.MUNICIPAL_CORPORATION.value: 4,
    JurisdictionLevel.MUNICIPALITY.value: 4,
    JurisdictionLevel.ULB.value: 4,
    JurisdictionLevel.MANDAL.value: 3,
    JurisdictionLevel.DISTRICT.value: 2,
    JurisdictionLevel.STATE.value: 1,
}


def get_jurisdiction_ancestors(db: Session, jurisdiction_id: uuid.UUID) -> list[Jurisdiction]:
    """Return [jurisdiction, parent, ..., state] ordered from most specific to root."""
    chain: list[Jurisdiction] = []
    seen: set[uuid.UUID] = set()
    current = db.get(Jurisdiction, jurisdiction_id)
    while current is not None and current.id not in seen:
        chain.append(current)
        seen.add(current.id)
        if current.parent_id is None:
            break
        current = db.get(Jurisdiction, current.parent_id)
    return chain


def get_descendant_jurisdiction_ids(db: Session, root_id: uuid.UUID) -> set[uuid.UUID]:
    """Return set of jurisdiction IDs including root_id and all active descendants."""
    all_rows = db.execute(select(Jurisdiction.id, Jurisdiction.parent_id)).all()
    children_map: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    for j_id, p_id in all_rows:
        children_map.setdefault(p_id, []).append(j_id)

    result: set[uuid.UUID] = set()
    stack = [root_id]
    while stack:
        node = stack.pop()
        if node in result:
            continue
        result.add(node)
        stack.extend(children_map.get(node, []))
    return result


def _extract_geometry_bounds(
    geojson_obj: dict[str, Any],
) -> tuple[float, float, float, float, float, float]:
    geom = shape(geojson_obj)
    if not geom.is_valid:
        geom = geom.buffer(0)
    minx, miny, maxx, maxy = geom.bounds
    centroid = geom.centroid
    return float(centroid.y), float(centroid.x), float(miny), float(minx), float(maxy), float(maxx)


def route_coordinates_to_jurisdiction(
    db: Session,
    *,
    latitude: float,
    longitude: float,
) -> tuple[Jurisdiction | None, str]:
    """Resolve (latitude, longitude) to the most specific active AP jurisdiction.

    Uses PostGIS ST_Contains + GIST spatial index when connected to PostgreSQL,
    and Shapely polygon containment when running on SQLite.
    """
    dialect = db.bind.dialect.name if db.bind else "sqlite"

    if dialect == "postgresql":
        sql = text(
            """
            SELECT id
            FROM jurisdictions
            WHERE is_active = true
              AND boundary_geom IS NOT NULL
              AND ST_Contains(
                    boundary_geom,
                    ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
                  )
            ORDER BY CASE level
                WHEN 'WARD_SECRETARIAT' THEN 6
                WHEN 'GRAM_PANCHAYAT' THEN 5
                WHEN 'MUNICIPAL_CORPORATION' THEN 4
                WHEN 'MUNICIPALITY' THEN 4
                WHEN 'ULB' THEN 4
                WHEN 'MANDAL' THEN 3
                WHEN 'DISTRICT' THEN 2
                WHEN 'STATE' THEN 1
                ELSE 0
            END DESC
            LIMIT 1
            """
        )
        row = db.execute(sql, {"lat": latitude, "lon": longitude}).first()
        if row:
            jur = db.get(Jurisdiction, row[0])
            if jur:
                return jur, "POSTGIS"

    # Portable Shapely point-in-polygon fallback (pre-filtered by bounding box)
    candidates = (
        db.execute(
            select(Jurisdiction).where(
                Jurisdiction.is_active.is_(True),
                Jurisdiction.boundary_geojson.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    pt = Point(longitude, latitude)
    matches: list[Jurisdiction] = []
    for jur in candidates:
        if (
            jur.bbox_min_lat is not None
            and jur.bbox_max_lat is not None
            and jur.bbox_min_lon is not None
            and jur.bbox_max_lon is not None
        ):
            if not (
                jur.bbox_min_lat <= latitude <= jur.bbox_max_lat
                and jur.bbox_min_lon <= longitude <= jur.bbox_max_lon
            ):
                continue
        if not jur.boundary_geojson:
            continue
        try:
            poly = shape(json.loads(jur.boundary_geojson))
            if poly.covers(pt):
                matches.append(jur)
        except Exception as exc:
            logger.warning("Skipping invalid boundary geometry for %s: %s", jur.code, exc)

    if not matches:
        return None, "UNMATCHED"

    matches.sort(key=lambda j: LEVEL_SPECIFICITY_ORDER.get(j.level, 0), reverse=True)
    return matches[0], "SHAPELY"


def import_geojson_boundaries(
    db: Session,
    *,
    dataset_name: str,
    source_name: str,
    license_name: str,
    is_authoritative: bool,
    feature_collection: dict[str, Any],
    actor: User | None,
    notes: str | None = None,
) -> GISDatasetImport:
    """Validate and upsert GeoJSON boundary polygons with license provenance tracking."""
    if feature_collection.get("type") != "FeatureCollection":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expected a GeoJSON FeatureCollection",
        )
    features = feature_collection.get("features")
    if not isinstance(features, list) or not features:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FeatureCollection contains no features",
        )

    raw_bytes = json.dumps(feature_collection, sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(raw_bytes).hexdigest()

    # Sort features so parent levels (STATE -> DISTRICT -> MANDAL/ULB -> WARD) load first
    def _feat_rank(feat: dict[str, Any]) -> int:
        lvl = str((feat.get("properties") or {}).get("level", "DISTRICT")).upper()
        return LEVEL_SPECIFICITY_ORDER.get(lvl, 2)

    sorted_features = sorted(features, key=_feat_rank)
    processed_count = 0

    for feat in sorted_features:
        props = feat.get("properties") or {}
        geom = feat.get("geometry")
        code = str(props.get("code", "")).strip()
        name = str(props.get("name", "")).strip()
        level = str(props.get("level", "")).strip().upper()

        if not code or not name or level not in LEVEL_SPECIFICITY_ORDER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid feature properties (code/name/level required): {props}",
            )
        if not geom or geom.get("type") not in {"Polygon", "MultiPolygon"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Geometry for {code} must be Polygon or MultiPolygon",
            )

        clat, clon, min_lat, min_lon, max_lat, max_lon = _extract_geometry_bounds(geom)
        parent_id = None
        parent_code = props.get("parent_code")
        if parent_code:
            parent_obj = db.execute(
                select(Jurisdiction).where(Jurisdiction.code == str(parent_code).strip())
            ).scalar_one_or_none()
            if parent_obj is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Parent jurisdiction code '{parent_code}' not found for '{code}'",
                )
            parent_id = parent_obj.id

        jur = db.execute(select(Jurisdiction).where(Jurisdiction.code == code)).scalar_one_or_none()
        geojson_str = json.dumps(geom)
        if jur is None:
            jur = Jurisdiction(
                code=code,
                lgd_code=props.get("lgd_code"),
                name=name,
                name_te=props.get("name_te"),
                level=level,
                parent_id=parent_id,
                boundary_geojson=geojson_str,
                centroid_lat=clat,
                centroid_lon=clon,
                bbox_min_lat=min_lat,
                bbox_min_lon=min_lon,
                bbox_max_lat=max_lat,
                bbox_max_lon=max_lon,
                is_authoritative=is_authoritative,
                dataset_source=source_name,
                dataset_license=license_name,
                is_active=True,
            )
            db.add(jur)
        else:
            jur.name = name
            jur.name_te = props.get("name_te") or jur.name_te
            jur.lgd_code = props.get("lgd_code") or jur.lgd_code
            jur.level = level
            jur.parent_id = parent_id or jur.parent_id
            jur.boundary_geojson = geojson_str
            jur.centroid_lat = clat
            jur.centroid_lon = clon
            jur.bbox_min_lat = min_lat
            jur.bbox_min_lon = min_lon
            jur.bbox_max_lat = max_lat
            jur.bbox_max_lon = max_lon
            jur.is_authoritative = is_authoritative
            jur.dataset_source = source_name
            jur.dataset_license = license_name
        db.flush()
        processed_count += 1

    import_rec = GISDatasetImport(
        dataset_name=dataset_name,
        source_name=source_name,
        license_name=license_name,
        is_authoritative=is_authoritative,
        srid=4326,
        file_sha256=digest,
        feature_count=processed_count,
        imported_by_id=actor.id if actor else None,
        notes=notes,
    )
    db.add(import_rec)
    if actor:
        record_audit_event(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action="GIS_BOUNDARIES_IMPORTED",
            resource_type="gis_dataset",
            resource_id=str(import_rec.id),
            details={
                "dataset_name": dataset_name,
                "is_authoritative": is_authoritative,
                "feature_count": processed_count,
                "sha256": digest,
            },
        )
    db.commit()
    db.refresh(import_rec)
    return import_rec
