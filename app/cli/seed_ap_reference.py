"""Seed Andhra Pradesh reference departments, categories, and default SLA policies.

Note: Any boundary polygons seeded with `--include-test-boundaries` are strictly
non-authoritative synthetic bounding boxes for local development/testing only.
Production deployments MUST import licensed authoritative boundaries via
`python -m app.cli.import_gis_boundaries`.
"""

from __future__ import annotations

import argparse
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.jurisdiction import (
    Department,
    GrievanceCategory,
    Jurisdiction,
    JurisdictionLevel,
    SLAPolicy,
)
from app.db.session import get_session_factory
from app.services.gis_service import import_geojson_boundaries

AP_DEPARTMENTS = [
    {
        "code": "MAUD",
        "name": "Municipal Administration & Urban Development",
        "name_te": "పురపాలక పరిపాలన మరియు పట్టణాభివృద్ధి",
        "description": (
            "Urban sanitation, street lights, municipal roads, drainage, civic services."
        ),
    },
    {
        "code": "PRRD",
        "name": "Panchayat Raj & Rural Development",
        "name_te": "పంచాయతీ రాజ్ మరియు గ్రామీణాభివృద్ధి",
        "description": (
            "Village secretariats, rural sanitation, panchayat roads, rural civic works."
        ),
    },
    {
        "code": "ENERGY",
        "name": "Energy & Power Distribution (APSPDCL/APEPDCL)",
        "name_te": "విద్యుత్ మరియు శక్తి పంపిణీ",
        "description": (
            "Transformer faults, power outages, street light lines, billing grievances."
        ),
    },
    {
        "code": "RWS",
        "name": "Rural Water Supply & Sanitation",
        "name_te": "గ్రామీణ నీటి సరఫరా మరియు పారిశుధ్యం",
        "description": "Drinking water pipelines, borewells, overhead tanks, water quality.",
    },
    {
        "code": "RB",
        "name": "Roads & Buildings",
        "name_te": "రోడ్లు మరియు భవనాలు",
        "description": "State highways, district roads, potholes, bridges, public buildings.",
    },
    {
        "code": "REVENUE",
        "name": "Revenue & Land Administration",
        "name_te": "రెవెన్యూ మరియు భూ పరిపాలన",
        "description": "Land records, certificates, disaster relief, encroachments.",
    },
    {
        "code": "HMFW",
        "name": "Health, Medical & Family Welfare",
        "name_te": "ఆరోగ్య, వైద్య మరియు కుటుంబ సంక్షేమం",
        "description": "PHC/CHC services, vector control, public health sanitation.",
    },
]

AP_CATEGORIES = [
    ("SANITATION", "Solid Waste & Sanitation", "పారిశుధ్యం మరియు చెత్త నిర్వహణ", "MAUD", "HIGH"),
    ("DRAINAGE", "Stormwater & Sewerage Drainage", "డ్రైనేజీ మరియు మురుగునీరు", "MAUD", "HIGH"),
    ("STREET_LIGHTS", "Street Lights Maintenance", "వీధి దీపాల మరమ్మతు", "ENERGY", "MEDIUM"),
    ("POWER_OUTAGE", "Power Supply & Transformer Fault", "విద్యుత్ సరఫరా అంతరాయం", "ENERGY", "CRITICAL"),
    ("DRINKING_WATER", "Drinking Water Supply & Leakage", "తాగునీటి సరఫరా", "RWS", "CRITICAL"),
    ("ROADS_POTHOLES", "Road Damage & Potholes", "రోడ్ల మరమ్మతు", "RB", "HIGH"),
    (
        "RURAL_CIVIC",
        "Village Secretariat & Panchayat Civic Issue",
        "గ్రామ సచివాలయ సేవలు",
        "PRRD",
        "MEDIUM",
    ),
    ("REVENUE_CERT", "Revenue Records & Certificates", "రెవెన్యూ రికార్డులు", "REVENUE", "MEDIUM"),
    ("PUBLIC_HEALTH", "Public Health & Mosquito Control", "ప్రజా ఆరోగ్యం", "HMFW", "HIGH"),
]

# Synthetic polygons strictly for local dev/testing (NOT authoritative government GIS)
SYNTHETIC_DEV_BOUNDARIES = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {
                "code": "AP",
                "lgd_code": "28",
                "name": "Andhra Pradesh",
                "name_te": "ఆంధ్రప్రదేశ్",
                "level": "STATE",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[76.7, 12.6], [84.8, 12.6], [84.8, 19.2], [76.7, 19.2], [76.7, 12.6]]
                ],
            },
        },
        {
            "type": "Feature",
            "properties": {
                "code": "AP-GNT",
                "lgd_code": "506",
                "name": "Guntur District",
                "name_te": "గుంటూరు జిల్లా",
                "level": "DISTRICT",
                "parent_code": "AP",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[80.1, 16.0], [80.7, 16.0], [80.7, 16.6], [80.1, 16.6], [80.1, 16.0]]
                ],
            },
        },
        {
            "type": "Feature",
            "properties": {
                "code": "AP-NTR",
                "lgd_code": "749",
                "name": "NTR District (Vijayawada)",
                "name_te": "ఎన్టీఆర్ జిల్లా",
                "level": "DISTRICT",
                "parent_code": "AP",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[80.3, 16.4], [80.9, 16.4], [80.9, 17.0], [80.3, 17.0], [80.3, 16.4]]
                ],
            },
        },
        {
            "type": "Feature",
            "properties": {
                "code": "AP-VSP",
                "lgd_code": "520",
                "name": "Visakhapatnam District",
                "name_te": "విశాఖపట్నం జిల్లా",
                "level": "DISTRICT",
                "parent_code": "AP",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[83.0, 17.5], [83.5, 17.5], [83.5, 18.0], [83.0, 18.0], [83.0, 17.5]]
                ],
            },
        },
        {
            "type": "Feature",
            "properties": {
                "code": "AP-NTR-VMC",
                "name": "Vijayawada Municipal Corporation",
                "name_te": "విజయవాడ నగరపాలక సంస్థ",
                "level": "ULB",
                "parent_code": "AP-NTR",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[80.55, 16.48], [80.72, 16.48], [80.72, 16.58], [80.55, 16.58], [80.55, 16.48]]
                ],
            },
        },
    ],
}


def seed_reference_data(
    db: Session, *, include_synthetic_boundaries: bool = False
) -> dict[str, int]:
    dept_map: dict[str, Department] = {}
    created_depts = 0
    for d in AP_DEPARTMENTS:
        existing = db.execute(
            select(Department).where(Department.code == d["code"])
        ).scalar_one_or_none()
        if not existing:
            existing = Department(**d)
            db.add(existing)
            db.flush()
            created_depts += 1
        dept_map[d["code"]] = existing

    created_cats = 0
    for code, name, name_te, dept_code, priority in AP_CATEGORIES:
        existing_cat = db.execute(
            select(GrievanceCategory).where(GrievanceCategory.code == code)
        ).scalar_one_or_none()
        if not existing_cat:
            db.add(
                GrievanceCategory(
                    code=code,
                    name=name,
                    name_te=name_te,
                    department_id=dept_map[dept_code].id,
                    default_priority=priority,
                )
            )
            created_cats += 1

    # Default priority-based SLA policies
    sla_defaults = [
        ("AP Default Critical SLA", "CRITICAL", 2, 24, 12, 24, 48),
        ("AP Default High SLA", "HIGH", 6, 48, 24, 48, 72),
        ("AP Default Medium SLA", "MEDIUM", 12, 72, 48, 72, 120),
        ("AP Default Low SLA", "LOW", 24, 120, 72, 120, 168),
    ]
    created_slas = 0
    for name, prio, ack_h, res_h, l1_h, l2_h, l3_h in sla_defaults:
        exists_sla = db.execute(
            select(SLAPolicy).where(
                SLAPolicy.name == name,
                SLAPolicy.department_id.is_(None),
                SLAPolicy.category_id.is_(None),
                SLAPolicy.jurisdiction_id.is_(None),
            )
        ).scalar_one_or_none()
        if not exists_sla:
            db.add(
                SLAPolicy(
                    name=name,
                    priority=prio,
                    acknowledgement_hours=ack_h,
                    resolution_hours=res_h,
                    escalation_l1_hours=l1_h,
                    escalation_l2_hours=l2_h,
                    escalation_l3_hours=l3_h,
                )
            )
            created_slas += 1

    # Always ensure AP state root jurisdiction exists even without boundary polygons
    ap_state = db.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP")
    ).scalar_one_or_none()
    if not ap_state:
        db.add(
            Jurisdiction(
                code="AP",
                lgd_code="28",
                name="Andhra Pradesh",
                name_te="ఆంధ్రప్రదేశ్",
                level=JurisdictionLevel.STATE.value,
                is_authoritative=False,
            )
        )
    db.commit()

    imported_boundaries = 0
    if include_synthetic_boundaries:
        imp = import_geojson_boundaries(
            db,
            dataset_name="AP Synthetic Dev Bounding Boxes",
            source_name="LOCAL_DEV_SYNTHETIC_FIXTURE",
            license_name="NON_AUTHORITATIVE_DEV_ONLY",
            is_authoritative=False,
            feature_collection=SYNTHETIC_DEV_BOUNDARIES,
            actor=None,
            notes="Non-authoritative bounding boxes for local dev/tests only.",
        )
        imported_boundaries = imp.feature_count

    return {
        "departments_created": created_depts,
        "categories_created": created_cats,
        "sla_policies_created": created_slas,
        "synthetic_boundaries_loaded": imported_boundaries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Andhra Pradesh reference data")
    parser.add_argument(
        "--include-synthetic-boundaries",
        action="store_true",
        help="Also load non-authoritative synthetic test polygons for local dev",
    )
    args = parser.parse_args()
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        result = seed_reference_data(
            db, include_synthetic_boundaries=args.include_synthetic_boundaries
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
