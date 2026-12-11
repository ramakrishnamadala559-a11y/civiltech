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
from app.services.gis_service import route_coordinates_to_jurisdiction
from app.services.sla_service import resolve_sla_policy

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


_CATEGORY_CHECKLISTS: dict[str, list[str]] = {
    "DRINKING_WATER": [
        "Mention exact street/ward and hours without supply or contamination signs",
        "Attach a clear photo/video of the leak or discolored water if safe",
    ],
    "POWER_OUTAGE": [
        "Include nearest transformer/pole number and affected household count",
        "Report any sparking or fallen live wires as CRITICAL safety hazard",
    ],
    "STREET_LIGHTS": [
        "Specify pole count, landmark, and how many nights the lights have been off",
    ],
    "SANITATION": [
        "State exact dumping spot / bin location and days since last collection",
    ],
    "DRAINAGE": [
        "Note whether drain is overflowing onto road or near drinking water lines",
    ],
    "ROADS_POTHOLES": [
        "Include road name, approximate crater size, and proximity to schools/hospitals",
    ],
    "RURAL_CIVIC": [
        "Specify village secretariat / Gram Panchayat name and service type",
    ],
    "REVENUE_CERT": [
        "Include application reference number and Mandal/Tahsil office name (no Aadhaar)",
    ],
    "PUBLIC_HEALTH": [
        "Mention stagnation area, mosquito breeding hotspots, or PHC/CHC unit name",
    ],
}


def generate_citizen_assist(
    db: Session,
    *,
    message: str,
    latitude: float | None = None,
    longitude: float | None = None,
    jurisdiction_id: uuid.UUID | None = None,
    language: str = "en",
) -> dict:
    """Interactive AI Citizen Assistant: answers process queries & drafts structured grievances."""
    cleaned = message.strip()
    lower = cleaned.lower()

    # Handle general portal / SLA / tracking process queries cleanly
    if any(k in lower for k in ("track", "otp", "claim token", "status")) and len(cleaned) < 90:
        reply = (
            "మీ ఫిర్యాదు స్థితిని 'Track Grievance' ట్యాబ్‌లో ట్రాకింగ్ నంబర్ + 6-అంకెల OTP "
            "లేదా క్లెయిమ్ టోకెన్ ద్వారా చూడవచ్చు."
            if language == "te"
            else (
                "You can track any grievance in the 'Track Grievance' tab using your "
                "Tracking Number + 6-digit phone OTP or the one-time Claim Token."
            )
        )
        return {
            "reply": reply,
            "spoken_summary": reply,
            "language": language,
            "intent": "TRACKING_HELP",
            "draft_title": None,
            "draft_description": None,
            "suggested_category_id": None,
            "suggested_category_code": None,
            "suggested_category_name": None,
            "suggested_department_name": None,
            "suggested_priority": ComplaintPriority.MEDIUM.value,
            "confidence": 0.9,
            "estimated_ack_hours": None,
            "estimated_resolution_hours": None,
            "matched_jurisdiction_name": None,
            "checklist": [
                "Keep your Tracking Number (e.g., AP-CP-2026-XXXXXX) ready",
                "Use the last 4 digits of your registered mobile number to request OTP",
            ],
            "potential_duplicates": [],
        }

    if any(k in lower for k in ("sla", "escalat", "appeal", "overdue")) and len(cleaned) < 90:
        reply = (
            "నిర్ణీత SLA గడువు దాటితే ఫిర్యాదు ఆటోమేటిక్‌గా L1 శాఖాధిపతి, L2 జిల్లా కలెక్టర్, "
            "L3 రాష్ట్ర నోడల్ అధికారికి ఎస్కలేట్ అవుతుంది."
            if language == "te"
            else (
                "Unresolved grievances automatically escalate across AP government tiers: "
                "L1 Department Head -> L2 District Collector -> L3 State Nodal Officer. "
                "After resolution, citizens can submit feedback or file an appeal."
            )
        )
        return {
            "reply": reply,
            "spoken_summary": reply,
            "language": language,
            "intent": "SLA_APPEAL_HELP",
            "draft_title": None,
            "draft_description": None,
            "suggested_category_id": None,
            "suggested_category_code": None,
            "suggested_category_name": None,
            "suggested_department_name": None,
            "suggested_priority": ComplaintPriority.MEDIUM.value,
            "confidence": 0.9,
            "estimated_ack_hours": None,
            "estimated_resolution_hours": None,
            "matched_jurisdiction_name": None,
            "checklist": [
                "Critical grievances default to 2h acknowledgement / 24h resolution SLA",
                "High priority defaults to 6h acknowledgement / 48h resolution SLA",
            ],
            "potential_duplicates": [],
        }

    # Grievance drafting & SLA + GIS preview
    jur_name: str | None = None
    resolved_jur_id = jurisdiction_id
    if latitude is not None and longitude is not None:
        jur, _ = route_coordinates_to_jurisdiction(db, latitude=latitude, longitude=longitude)
        if jur is not None:
            resolved_jur_id = jur.id
            jur_name = jur.name

    triage = analyze_grievance_triage(
        db,
        title=cleaned[:120],
        description=cleaned,
        latitude=latitude,
        longitude=longitude,
        jurisdiction_id=resolved_jur_id,
    )

    ack_hours: int | None = None
    res_hours: int | None = None
    cat_code = triage["suggested_category_code"]
    if triage["suggested_category_id"]:
        cat_obj = db.get(GrievanceCategory, uuid.UUID(triage["suggested_category_id"]))
        if cat_obj:
            pol = resolve_sla_policy(
                db,
                department_id=cat_obj.department_id,
                category_id=cat_obj.id,
                jurisdiction_id=resolved_jur_id,
                priority=triage["suggested_priority"],
            )
            if pol:
                ack_hours = pol.acknowledgement_hours
                res_hours = pol.resolution_hours

    # Build concise structured draft title & description
    cat_label = triage["suggested_category_name"] or "Civic Issue"
    snippet = cleaned.split(".")[0][:80].strip()
    draft_title = f"{cat_label}: {snippet}"[:180]
    if len(cleaned) < 20:
        draft_description = (
            f"{cleaned}. Requesting urgent field inspection and resolution by "
            f"{triage['suggested_department_name'] or 'the concerned department'}."
        )
    else:
        draft_description = cleaned

    checklist = list(
        _CATEGORY_CHECKLISTS.get(
            cat_code or "",
            [
                "Include specific landmark/ward details and duration of the issue",
                "Attach supporting photo or PDF evidence (max 10 MB)",
            ],
        )
    )
    if not jur_name:
        checklist.append("Pin your location on the GIS Smart Map or enter GPS coordinates")

    if language == "te":
        reply = (
            f"సూచించిన విభాగం: {cat_label} ({triage['suggested_department_name'] or 'సంబంధిత శాఖ'}), "
            f"ప్రాధాన్యత: {triage['suggested_priority']}. "
            f"అంచనా SLA: {res_hours or 48} గంటలు."
        )
    else:
        jur_txt = f" in {jur_name}" if jur_name else ""
        sla_txt = (
            f" Estimated SLA: {ack_hours}h acknowledgement / {res_hours}h resolution."
            if ack_hours and res_hours
            else ""
        )
        dup_txt = (
            f" Found {len(triage['potential_duplicates'])} similar active grievance(s) nearby."
            if triage["potential_duplicates"]
            else ""
        )
        reply = (
            f"Recommended routing{jur_txt}: {cat_label} -> "
            f"{triage['suggested_department_name'] or 'Assigned Dept'} "
            f"({triage['suggested_priority']} priority).{sla_txt}{dup_txt}"
        )

    spoken = reply.replace("->", "to") if language == "en" else reply
    return {
        "reply": reply,
        "spoken_summary": spoken,
        "language": language,
        "intent": "GRIEVANCE_DRAFT",
        "draft_title": draft_title,
        "draft_description": draft_description,
        "suggested_category_id": triage["suggested_category_id"],
        "suggested_category_code": cat_code,
        "suggested_category_name": triage["suggested_category_name"],
        "suggested_department_name": triage["suggested_department_name"],
        "suggested_priority": triage["suggested_priority"],
        "confidence": triage["confidence"],
        "estimated_ack_hours": ack_hours,
        "estimated_resolution_hours": res_hours,
        "matched_jurisdiction_name": jur_name,
        "checklist": checklist,
        "potential_duplicates": triage["potential_duplicates"],
    }


def find_complaint_duplicates(db: Session, *, complaint: Complaint) -> list[dict]:
    """Find potential duplicate complaints for an existing grievance across same dept/area."""
    target_tokens = _tokenize(f"{complaint.title} {complaint.description}")
    if not target_tokens:
        return []

    cutoff = utcnow() - timedelta(days=45)
    q = (
        select(Complaint)
        .where(
            Complaint.id != complaint.id,
            Complaint.department_id == complaint.department_id,
            Complaint.created_at >= cutoff,
            Complaint.status != ComplaintStatus.REJECTED.value,
        )
        .order_by(Complaint.created_at.desc())
        .limit(150)
    )
    rows = db.execute(q).scalars().all()
    matches: list[dict] = []
    for row in rows:
        row_tokens = _tokenize(f"{row.title} {row.description}")
        if not row_tokens:
            continue
        union_len = len(target_tokens | row_tokens)
        jaccard = len(target_tokens & row_tokens) / union_len if union_len else 0.0
        dist_km: float | None = None
        if (
            complaint.latitude is not None
            and complaint.longitude is not None
            and row.latitude is not None
            and row.longitude is not None
        ):
            dist_km = round(
                _haversine_km(
                    complaint.latitude, complaint.longitude, row.latitude, row.longitude
                ),
                2,
            )

        if jaccard >= 0.22 or (dist_km is not None and dist_km <= 1.5 and jaccard >= 0.1):
            matches.append(
                {
                    "id": str(row.id),
                    "tracking_number": row.tracking_number,
                    "title": row.title,
                    "status": row.status,
                    "priority": row.priority,
                    "jurisdiction_name": row.jurisdiction.name if row.jurisdiction else None,
                    "similarity_score": round(jaccard, 2),
                    "distance_km": dist_km,
                }
            )
    matches.sort(key=lambda m: (m["similarity_score"], -(m["distance_km"] or 999.0)), reverse=True)
    return matches[:5]
