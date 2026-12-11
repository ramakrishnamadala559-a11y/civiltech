"""AI-assisted bilingual grievance triage, urgency scoring, and duplicate detection."""

from __future__ import annotations

import math
import re
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.db.models.complaint import Complaint, ComplaintPriority, ComplaintStatus
from app.db.models.jurisdiction import GrievanceCategory

_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "near",
    "not",
    "of",
    "on",
    "or",
    "our",
    "since",
    "the",
    "this",
    "to",
    "was",
    "with",
}

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "DRINKING_WATER": (
        "water",
        "drinking",
        "pipeline",
        "pipe",
        "tap",
        "borewell",
        "overhead tank",
        "leakage",
        "contamination",
        "muddy",
        "supply",
        "తాగునీరు",
        "నీరు",
        "పైపు",
    ),
    "POWER_OUTAGE": (
        "power",
        "electricity",
        "transformer",
        "outage",
        "blackout",
        "voltage",
        "electric",
        "wire",
        "pole",
        "short circuit",
        "sparking",
        "apspdcl",
        "apepdcl",
        "విద్యుత్",
        "కరెంట్",
        "ట్రాన్స్‌ఫార్మర్",
    ),
    "STREET_LIGHTS": (
        "street light",
        "streetlight",
        "lamp",
        "led",
        "bulb",
        "dark",
        "lighting",
        "వీధి దీపం",
        "లైట్లు",
    ),
    "SANITATION": (
        "garbage",
        "waste",
        "trash",
        "sanitation",
        "sweeping",
        "dump",
        "bin",
        "smell",
        "odor",
        "చెత్త",
        "పారిశుధ్యం",
    ),
    "DRAINAGE": (
        "drain",
        "drainage",
        "sewer",
        "sewage",
        "manhole",
        "stormwater",
        "overflow",
        "clogged",
        "stagnant",
        "డ్రైనేజీ",
        "మురుగు",
    ),
    "ROADS_POTHOLES": (
        "road",
        "pothole",
        "crater",
        "highway",
        "bridge",
        "asphalt",
        "footpath",
        "damaged road",
        "రోడ్డు",
        "గుంత",
    ),
    "RURAL_CIVIC": (
        "panchayat",
        "village",
        "secretariat",
        "sachivalayam",
        "mandal",
        "gram",
        "rural",
        "సచివాలయం",
        "పంచాయతీ",
        "గ్రామ",
    ),
    "REVENUE_CERT": (
        "certificate",
        "revenue",
        "patta",
        "land",
        "mutation",
        "record",
        "encroachment",
        "tahsil",
        "tahsildar",
        "mro",
        "రెవెన్యూ",
        "భూమి",
        "సర్టిఫికెట్",
    ),
    "PUBLIC_HEALTH": (
        "mosquito",
        "dengue",
        "malaria",
        "fogging",
        "hospital",
        "phc",
        "chc",
        "clinic",
        "fever",
        "epidemic",
        "health",
        "ఆరోగ్యం",
        "దోమలు",
        "డెంగ్యూ",
    ),
}

_CRITICAL_KEYWORDS = (
    "live wire",
    "electrocution",
    "sparking",
    "collapse",
    "contaminated",
    "sewage mixing",
    "outbreak",
    "dengue",
    "accident",
    "emergency",
    "hospital",
    "school",
    "flooding",
    "open manhole",
)

_HIGH_KEYWORDS = (
    "no water",
    "blackout",
    "overflow",
    "blocked",
    "broken",
    "burst",
    "dangerous",
    "urgent",
    "days",
    "week",
    "severe",
)


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9\u0c00-\u0c7f]{2,}", text.lower())
    return {t for t in tokens if t not in _STOPWORDS}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def analyze_grievance_triage(
    db: Session,
    *,
    title: str,
    description: str,
    latitude: float | None = None,
    longitude: float | None = None,
    jurisdiction_id: uuid.UUID | None = None,
) -> dict:
    """Predict best-fit category, urgency priority, and detect similar nearby grievances."""
    combined = f"{title} {description}".lower()
    input_tokens = _tokenize(combined)

    categories = (
        db.execute(select(GrievanceCategory).where(GrievanceCategory.is_active.is_(True)))
        .scalars()
        .all()
    )

    best_cat: GrievanceCategory | None = None
    best_score = 0.0
    matched_terms: list[str] = []

    for cat in categories:
        score = 0.0
        cat_hits: list[str] = []
        for kw in _CATEGORY_KEYWORDS.get(cat.code, ()):
            if kw in combined:
                weight = 2.5 if " " in kw else 1.5
                score += weight
                cat_hits.append(kw)
        # Also match tokens from the category's own name/description
        cat_tokens = _tokenize(f"{cat.name} {cat.description or ''}")
        overlap = input_tokens & cat_tokens
        if overlap:
            score += 0.6 * len(overlap)
            cat_hits.extend(sorted(overlap))

        if score > best_score:
            best_score = score
            best_cat = cat
            matched_terms = sorted(set(cat_hits))[:6]

    confidence = min(round(best_score / 4.5, 2), 0.98) if best_cat and best_score > 0 else 0.0

    # Urgency inference
    crit_hits = [kw for kw in _CRITICAL_KEYWORDS if kw in combined]
    high_hits = [kw for kw in _HIGH_KEYWORDS if kw in combined]
    if crit_hits:
        suggested_priority = ComplaintPriority.CRITICAL.value
        urgency_reason = f"Safety/emergency indicators detected: {', '.join(crit_hits[:3])}"
    elif high_hits:
        suggested_priority = ComplaintPriority.HIGH.value
        urgency_reason = f"High-impact service disruption indicators: {', '.join(high_hits[:3])}"
    elif best_cat:
        suggested_priority = best_cat.default_priority
        urgency_reason = f"Default priority for {best_cat.name}"
    else:
        suggested_priority = ComplaintPriority.MEDIUM.value
        urgency_reason = "Standard grievance priority"

    # Potential duplicate / similar grievance detection (last 30 days, non-rejected, no PII)
    cutoff = utcnow() - timedelta(days=30)
    q = select(Complaint).where(
        Complaint.created_at >= cutoff,
        Complaint.status != ComplaintStatus.REJECTED.value,
    )
    if best_cat:
        q = q.where(Complaint.category_id == best_cat.id)
    if jurisdiction_id:
        q = q.where(Complaint.jurisdiction_id == jurisdiction_id)

    recent_rows = db.execute(q.order_by(Complaint.created_at.desc()).limit(100)).scalars().all()

    duplicates: list[dict] = []
    for row in recent_rows:
        row_tokens = _tokenize(f"{row.title} {row.description}")
        if not input_tokens or not row_tokens:
            continue
        union_len = len(input_tokens | row_tokens)
        jaccard = len(input_tokens & row_tokens) / union_len if union_len else 0.0

        dist_km: float | None = None
        if (
            latitude is not None
            and longitude is not None
            and row.latitude is not None
            and row.longitude is not None
        ):
            dist_km = round(_haversine_km(latitude, longitude, row.latitude, row.longitude), 2)

        is_similar = jaccard >= 0.25 or (dist_km is not None and dist_km <= 1.0 and jaccard >= 0.12)
        if is_similar:
            duplicates.append(
                {
                    "tracking_number": row.tracking_number,
                    "title": row.title,
                    "status": row.status,
                    "jurisdiction_name": row.jurisdiction.name if row.jurisdiction else None,
                    "similarity_score": round(jaccard, 2),
                    "distance_km": dist_km,
                }
            )

    duplicates.sort(key=lambda d: d["similarity_score"], reverse=True)

    return {
        "suggested_category_id": str(best_cat.id) if best_cat else None,
        "suggested_category_code": best_cat.code if best_cat else None,
        "suggested_category_name": best_cat.name if best_cat else None,
        "suggested_department_name": (
            best_cat.department.name if best_cat and best_cat.department else None
        ),
        "suggested_priority": suggested_priority,
        "confidence": confidence,
        "matched_keywords": matched_terms,
        "urgency_reason": urgency_reason,
        "potential_duplicates": duplicates[:3],
    }
