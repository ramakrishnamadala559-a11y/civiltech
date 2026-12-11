"""Seed Andhra Pradesh reference departments, categories, and default SLA policies.

Note: Any boundary polygons seeded with `--include-test-boundaries` are strictly
non-authoritative synthetic bounding boxes for local development/testing only.
Production deployments MUST import licensed authoritative boundaries via
`python -m app.cli.import_gis_boundaries`.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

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

AP_DISTRICTS: list[dict[str, Any]] = [
    {
        "code": "AP-ASR",
        "lgd_code": "745",
        "name": "Alluri Sitharama Raju District",
        "name_te": "అల్లూరి సీతారామరాజు జిల్లా",
        "bbox": [82.10, 17.75, 82.95, 18.55],
    },
    {
        "code": "AP-ANP",
        "lgd_code": "744",
        "name": "Anakapalli District",
        "name_te": "అనకాపల్లి జిల్లా",
        "bbox": [82.55, 17.35, 83.15, 17.95],
    },
    {
        "code": "AP-ATP",
        "lgd_code": "502",
        "name": "Ananthapuramu District",
        "name_te": "అనంతపురం జిల్లా",
        "bbox": [76.85, 14.30, 77.95, 15.15],
    },
    {
        "code": "AP-ANM",
        "lgd_code": "753",
        "name": "Annamayya District",
        "name_te": "అన్నమయ్య జిల్లా",
        "bbox": [78.40, 13.45, 79.25, 14.30],
    },
    {
        "code": "AP-BPT",
        "lgd_code": "750",
        "name": "Bapatla District",
        "name_te": "బాపట్ల జిల్లా",
        "bbox": [80.05, 15.55, 80.85, 15.98],
    },
    {
        "code": "AP-CTR",
        "lgd_code": "503",
        "name": "Chittoor District",
        "name_te": "చిత్తూరు జిల్లా",
        "bbox": [78.30, 12.65, 79.25, 13.45],
    },
    {
        "code": "AP-KNS",
        "lgd_code": "747",
        "name": "Dr. B.R. Ambedkar Konaseema District",
        "name_te": "డాక్టర్ బి.ఆర్. అంబేడ్కర్ కోనసీమ జిల్లా",
        "bbox": [81.75, 16.40, 82.40, 16.85],
    },
    {
        "code": "AP-EGD",
        "lgd_code": "505",
        "name": "East Godavari District",
        "name_te": "తూర్పు గోదావరి జిల్లా",
        "bbox": [81.55, 16.80, 82.05, 17.35],
    },
    {
        "code": "AP-ELR",
        "lgd_code": "748",
        "name": "Eluru District",
        "name_te": "ఏలూరు జిల్లా",
        "bbox": [80.92, 16.55, 81.55, 17.30],
    },
    {
        "code": "AP-GNT",
        "lgd_code": "506",
        "name": "Guntur District",
        "name_te": "గుంటూరు జిల్లా",
        "bbox": [80.1, 16.0, 80.7, 16.6],
    },
    {
        "code": "AP-KKD",
        "lgd_code": "746",
        "name": "Kakinada District",
        "name_te": "కాకినాడ జిల్లా",
        "bbox": [81.95, 16.85, 82.55, 17.40],
    },
    {
        "code": "AP-KRS",
        "lgd_code": "510",
        "name": "Krishna District",
        "name_te": "కృష్ణా జిల్లా",
        "bbox": [80.85, 15.85, 81.40, 16.42],
    },
    {
        "code": "AP-KNL",
        "lgd_code": "511",
        "name": "Kurnool District",
        "name_te": "కర్నూలు జిల్లా",
        "bbox": [77.00, 15.15, 78.00, 16.00],
    },
    {
        "code": "AP-MKP",
        "lgd_code": None,
        "name": "Markapuram District",
        "name_te": "మార్కాపురం జిల్లా",
        "bbox": [78.90, 15.25, 79.65, 16.05],
    },
    {
        "code": "AP-NDL",
        "lgd_code": "755",
        "name": "Nandyal District",
        "name_te": "నంద్యాల జిల్లా",
        "bbox": [78.00, 15.05, 78.90, 16.05],
    },
    {
        "code": "AP-NTR",
        "lgd_code": "749",
        "name": "NTR District (Vijayawada)",
        "name_te": "ఎన్టీఆర్ జిల్లా",
        "bbox": [80.3, 16.4, 80.9, 17.0],
    },
    {
        "code": "AP-PLN",
        "lgd_code": "751",
        "name": "Palnadu District",
        "name_te": "పల్నాడు జిల్లా",
        "bbox": [79.40, 16.05, 80.08, 16.70],
    },
    {
        "code": "AP-PVM",
        "lgd_code": "743",
        "name": "Parvathipuram Manyam District",
        "name_te": "పార్వతీపురం మన్యం జిల్లా",
        "bbox": [83.10, 18.55, 83.85, 19.15],
    },
    {
        "code": "AP-PLV",
        "lgd_code": None,
        "name": "Polavaram District",
        "name_te": "పోలవరం జిల్లా",
        "bbox": [81.15, 17.35, 82.15, 17.95],
    },
    {
        "code": "AP-PKM",
        "lgd_code": "517",
        "name": "Prakasam District",
        "name_te": "ప్రకాశం జిల్లా",
        "bbox": [79.65, 15.10, 80.25, 15.85],
    },
    {
        "code": "AP-NLR",
        "lgd_code": "515",
        "name": "Sri Potti Sriramulu Nellore District",
        "name_te": "శ్రీ పొట్టి శ్రీరాములు నెల్లూరు జిల్లా",
        "bbox": [79.45, 14.15, 80.20, 15.10],
    },
    {
        "code": "AP-SSS",
        "lgd_code": "754",
        "name": "Sri Sathya Sai District",
        "name_te": "శ్రీ సత్యసాయి జిల్లా",
        "bbox": [77.25, 13.65, 78.30, 14.35],
    },
    {
        "code": "AP-SKL",
        "lgd_code": "519",
        "name": "Srikakulam District",
        "name_te": "శ్రీకాకుళం జిల్లా",
        "bbox": [83.65, 18.15, 84.75, 19.10],
    },
    {
        "code": "AP-TPT",
        "lgd_code": "752",
        "name": "Tirupati District",
        "name_te": "తిరుపతి జిల్లా",
        "bbox": [79.25, 13.35, 80.15, 14.15],
    },
    {
        "code": "AP-VSP",
        "lgd_code": "520",
        "name": "Visakhapatnam District",
        "name_te": "విశాఖపట్నం జిల్లా",
        "bbox": [83.0, 17.5, 83.5, 18.0],
    },
    {
        "code": "AP-VZM",
        "lgd_code": "521",
        "name": "Vizianagaram District",
        "name_te": "విజయనగరం జిల్లా",
        "bbox": [83.15, 17.95, 83.70, 18.55],
    },
    {
        "code": "AP-WGD",
        "lgd_code": "523",
        "name": "West Godavari District",
        "name_te": "పశ్చిమ గోదావరి జిల్లా",
        "bbox": [81.35, 16.35, 81.80, 16.85],
    },
    {
        "code": "AP-YSR",
        "lgd_code": "504",
        "name": "YSR Kadapa District",
        "name_te": "వైఎస్‌ఆర్ కడప జిల్లా",
        "bbox": [78.25, 14.30, 79.35, 15.10],
    },
]


def _bbox_polygon(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> dict[str, Any]:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [min_lon, min_lat],
                [max_lon, min_lat],
                [max_lon, max_lat],
                [min_lon, max_lat],
                [min_lon, min_lat],
            ]
        ],
    }


# Synthetic polygons strictly for local dev/testing (NOT authoritative government GIS)
SYNTHETIC_DEV_BOUNDARIES: dict[str, Any] = {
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
            "geometry": _bbox_polygon(76.7, 12.6, 84.8, 19.2),
        },
        *[
            {
                "type": "Feature",
                "properties": {
                    "code": d["code"],
                    "lgd_code": d["lgd_code"],
                    "name": d["name"],
                    "name_te": d["name_te"],
                    "level": "DISTRICT",
                    "parent_code": "AP",
                },
                "geometry": _bbox_polygon(*d["bbox"]),
            }
            for d in AP_DISTRICTS
        ],
        {
            "type": "Feature",
            "properties": {
                "code": "AP-NTR-VMC",
                "name": "Vijayawada Municipal Corporation",
                "name_te": "విజయవాడ నగరపాలక సంస్థ",
                "level": "ULB",
                "parent_code": "AP-NTR",
            },
            "geometry": _bbox_polygon(80.55, 16.48, 80.72, 16.58),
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

    # Always ensure AP state root and all AP districts exist even without boundary polygons
    ap_state = db.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP")
    ).scalar_one_or_none()
    if not ap_state:
        ap_state = Jurisdiction(
            code="AP",
            lgd_code="28",
            name="Andhra Pradesh",
            name_te="ఆంధ్రప్రదేశ్",
            level=JurisdictionLevel.STATE.value,
            is_authoritative=False,
        )
        db.add(ap_state)
        db.flush()

    created_districts = 0
    for d in AP_DISTRICTS:
        existing_dist = db.execute(
            select(Jurisdiction).where(Jurisdiction.code == d["code"])
        ).scalar_one_or_none()
        if not existing_dist:
            db.add(
                Jurisdiction(
                    code=d["code"],
                    lgd_code=d["lgd_code"],
                    name=d["name"],
                    name_te=d["name_te"],
                    level=JurisdictionLevel.DISTRICT.value,
                    parent_id=ap_state.id,
                    is_authoritative=False,
                )
            )
            created_districts += 1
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
        "districts_created": created_districts,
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
