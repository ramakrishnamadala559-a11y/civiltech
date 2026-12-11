"""Role-scoped analytics, department performance KPIs, spatial summaries, and safe CSV export."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.db.models.complaint import Complaint, ComplaintStatus
from app.db.models.jurisdiction import Department, Jurisdiction
from app.db.models.user import User
from app.services.complaint_service import scope_complaints_query


def _ensure_aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _csv_safe_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def get_dashboard_analytics(db: Session, *, user: User) -> dict[str, Any]:
    """Compute scoped grievance analytics, department performance, and aging buckets."""
    q = scope_complaints_query(db, select(Complaint), user)
    complaints = db.execute(q).scalars().all()
    now = utcnow()

    by_status: dict[str, int] = defaultdict(int)
    by_priority: dict[str, int] = defaultdict(int)
    aging_buckets = {"under_24h": 0, "1_to_3_days": 0, "3_to_7_days": 0, "over_7_days": 0}
    dept_stats: dict[str, dict[str, Any]] = {}
    jur_stats: dict[str, dict[str, Any]] = {}

    resolved_hours: list[float] = []
    ratings: list[int] = []
    overdue_count = 0
    escalated_count = 0
    sla_met_count = 0
    sla_measured_count = 0

    for c in complaints:
        by_status[c.status] += 1
        by_priority[c.priority] += 1
        if c.is_overdue:
            overdue_count += 1
        if c.escalation_level > 0:
            escalated_count += 1
        if c.citizen_rating is not None:
            ratings.append(c.citizen_rating)

        created = _ensure_aware(c.created_at)
        is_closed_or_resolved = c.status in {
            ComplaintStatus.RESOLVED.value,
            ComplaintStatus.CLOSED.value,
        }

        if not is_closed_or_resolved:
            age_hours = (now - created).total_seconds() / 3600.0
            if age_hours < 24:
                aging_buckets["under_24h"] += 1
            elif age_hours < 72:
                aging_buckets["1_to_3_days"] += 1
            elif age_hours < 168:
                aging_buckets["3_to_7_days"] += 1
            else:
                aging_buckets["over_7_days"] += 1

        if c.resolved_at is not None:
            resolved = _ensure_aware(c.resolved_at)
            resolved_hours.append(max((resolved - created).total_seconds() / 3600.0, 0.0))
            if c.sla_due_at is not None:
                sla_measured_count += 1
                if resolved <= _ensure_aware(c.sla_due_at):
                    sla_met_count += 1
        elif c.sla_due_at is not None and now > _ensure_aware(c.sla_due_at):
            sla_measured_count += 1

        # Department stats
        d_key = str(c.department_id)
        d_entry = dept_stats.setdefault(
            d_key,
            {
                "department_id": d_key,
                "department_name": c.department.name if c.department else "Unknown",
                "total": 0,
                "resolved": 0,
                "overdue": 0,
                "escalated": 0,
                "_res_hours": [],
                "_ratings": [],
            },
        )
        d_entry["total"] += 1
        if is_closed_or_resolved:
            d_entry["resolved"] += 1
        if c.is_overdue:
            d_entry["overdue"] += 1
        if c.escalation_level > 0:
            d_entry["escalated"] += 1
        if c.resolved_at is not None:
            d_entry["_res_hours"].append(
                max((_ensure_aware(c.resolved_at) - created).total_seconds() / 3600.0, 0.0)
            )
        if c.citizen_rating is not None:
            d_entry["_ratings"].append(c.citizen_rating)

        # Jurisdiction stats
        j_key = str(c.jurisdiction_id) if c.jurisdiction_id else "UNASSIGNED"
        j_entry = jur_stats.setdefault(
            j_key,
            {
                "jurisdiction_id": None if j_key == "UNASSIGNED" else j_key,
                "jurisdiction_name": c.jurisdiction.name if c.jurisdiction else "Unassigned",
                "level": c.jurisdiction.level if c.jurisdiction else None,
                "lat": c.jurisdiction.centroid_lat if c.jurisdiction else None,
                "lon": c.jurisdiction.centroid_lon if c.jurisdiction else None,
                "total": 0,
                "overdue": 0,
                "resolved": 0,
            },
        )
        j_entry["total"] += 1
        if c.is_overdue:
            j_entry["overdue"] += 1
        if is_closed_or_resolved:
            j_entry["resolved"] += 1

    dept_performance = []
    for d in dept_stats.values():
        hrs = d.pop("_res_hours")
        rats = d.pop("_ratings")
        d["resolution_rate_pct"] = (
            round((d["resolved"] / d["total"]) * 100.0, 2) if d["total"] else 0.0
        )
        d["avg_resolution_hours"] = round(sum(hrs) / len(hrs), 2) if hrs else None
        d["avg_rating"] = round(sum(rats) / len(rats), 2) if rats else None
        dept_performance.append(d)
    dept_performance.sort(key=lambda item: item["total"], reverse=True)

    sla_compliance_pct = (
        round((sla_met_count / sla_measured_count) * 100.0, 2) if sla_measured_count else 100.0
    )

    return {
        "total_complaints": len(complaints),
        "open_complaints": sum(
            count
            for st, count in by_status.items()
            if st
            not in {
                ComplaintStatus.RESOLVED.value,
                ComplaintStatus.CLOSED.value,
                ComplaintStatus.REJECTED.value,
            }
        ),
        "resolved_complaints": by_status.get(ComplaintStatus.RESOLVED.value, 0)
        + by_status.get(ComplaintStatus.CLOSED.value, 0),
        "overdue_complaints": overdue_count,
        "escalated_complaints": escalated_count,
        "sla_compliance_pct": sla_compliance_pct,
        "avg_resolution_hours": round(sum(resolved_hours) / len(resolved_hours), 2)
        if resolved_hours
        else None,
        "avg_citizen_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "by_status": dict(by_status),
        "by_priority": dict(by_priority),
        "aging_buckets": aging_buckets,
        "department_performance": dept_performance,
        "jurisdiction_breakdown": sorted(
            jur_stats.values(), key=lambda item: item["total"], reverse=True
        ),
    }


def export_complaints_csv(db: Session, *, user: User) -> str:
    """Export scoped grievances to CSV with private citizen PII redacted."""
    q = scope_complaints_query(db, select(Complaint).order_by(Complaint.created_at.desc()), user)
    rows = db.execute(q).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "tracking_number",
            "title",
            "status",
            "priority",
            "department",
            "category",
            "jurisdiction",
            "escalation_level",
            "is_overdue",
            "sla_due_at",
            "created_at",
            "resolved_at",
            "citizen_rating",
        ]
    )
    for c in rows:
        writer.writerow(
            [
                _csv_safe_cell(c.tracking_number),
                _csv_safe_cell(c.title),
                _csv_safe_cell(c.status),
                _csv_safe_cell(c.priority),
                _csv_safe_cell(c.department.name if c.department else ""),
                _csv_safe_cell(c.category.name if c.category else ""),
                _csv_safe_cell(c.jurisdiction.name if c.jurisdiction else ""),
                c.escalation_level,
                c.is_overdue,
                c.sla_due_at.isoformat() if c.sla_due_at else "",
                c.created_at.isoformat(),
                c.resolved_at.isoformat() if c.resolved_at else "",
                c.citizen_rating or "",
            ]
        )
    return buf.getvalue()


def get_public_transparency_summary(db: Session) -> dict[str, Any]:
    """Return non-PII statewide grievance transparency counters for the public portal."""
    total = int(db.execute(select(func.count(Complaint.id))).scalar_one())
    resolved = int(
        db.execute(
            select(func.count(Complaint.id)).where(
                Complaint.status.in_([ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value])
            )
        ).scalar_one()
    )
    active_depts = int(
        db.execute(select(func.count(Department.id)).where(Department.is_active.is_(True))).scalar_one()
    )
    active_jurs = int(
        db.execute(
            select(func.count(Jurisdiction.id)).where(Jurisdiction.is_active.is_(True))
        ).scalar_one()
    )
    return {
        "total_grievances": total,
        "resolved_grievances": resolved,
        "resolution_rate_pct": round((resolved / total) * 100.0, 1) if total else 0.0,
        "active_departments": active_depts,
        "active_jurisdictions": active_jurs,
    }


def get_advanced_admin_dashboard(db: Session, *, user: User) -> dict[str, Any]:
    """Compute executive 14-day trends, officer leaderboard, SLA watchlist, and health score."""
    base = get_dashboard_analytics(db, user=user)
    q = scope_complaints_query(db, select(Complaint), user)
    complaints = db.execute(q).scalars().all()
    now = utcnow()

    # 14-day intake vs resolution trend
    today = now.date()
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(13, -1, -1)]
    trend_map: dict[str, dict[str, Any]] = {
        d: {"date": d, "submitted": 0, "resolved": 0} for d in days
    }
    by_channel: dict[str, int] = defaultdict(int)
    officer_stats: dict[str, dict[str, Any]] = {}
    watchlist: list[dict[str, Any]] = []

    terminal = {
        ComplaintStatus.RESOLVED.value,
        ComplaintStatus.CLOSED.value,
        ComplaintStatus.REJECTED.value,
    }

    for c in complaints:
        by_channel[c.channel] += 1
        c_day = _ensure_aware(c.created_at).date().isoformat()
        if c_day in trend_map:
            trend_map[c_day]["submitted"] += 1
        if c.resolved_at is not None:
            r_day = _ensure_aware(c.resolved_at).date().isoformat()
            if r_day in trend_map:
                trend_map[r_day]["resolved"] += 1

        if c.assigned_officer_id:
            o_key = str(c.assigned_officer_id)
            o_entry = officer_stats.setdefault(
                o_key,
                {
                    "officer_id": o_key,
                    "officer_name": c.assigned_officer.full_name
                    if c.assigned_officer
                    else "Officer",
                    "assigned": 0,
                    "resolved": 0,
                    "overdue": 0,
                },
            )
            o_entry["assigned"] += 1
            if c.status in {ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value}:
                o_entry["resolved"] += 1
            if c.is_overdue:
                o_entry["overdue"] += 1

        if c.status not in terminal:
            rem_h = None
            if c.sla_due_at is not None:
                rem_h = round((_ensure_aware(c.sla_due_at) - now).total_seconds() / 3600.0, 1)
            if c.is_overdue or c.escalation_level > 0 or (rem_h is not None and rem_h <= 12.0):
                watchlist.append(
                    {
                        "id": str(c.id),
                        "tracking_number": c.tracking_number,
                        "title": c.title,
                        "priority": c.priority,
                        "status": c.status,
                        "department_name": c.department.name if c.department else "",
                        "escalation_level": c.escalation_level,
                        "is_overdue": c.is_overdue,
                        "sla_remaining_hours": rem_h,
                    }
                )

    officer_leaderboard = []
    for o in officer_stats.values():
        o["resolution_rate_pct"] = (
            round((o["resolved"] / o["assigned"]) * 100.0, 1) if o["assigned"] else 0.0
        )
        officer_leaderboard.append(o)
    officer_leaderboard.sort(key=lambda x: (x["resolved"], -x["overdue"]), reverse=True)

    watchlist.sort(
        key=lambda x: (
            not x["is_overdue"],
            -x["escalation_level"],
            x["sla_remaining_hours"] if x["sla_remaining_hours"] is not None else 9999.0,
        )
    )

    # Composite Governance Health Score (0-100)
    total = base["total_complaints"]
    res_rate = (base["resolved_complaints"] / total * 100.0) if total else 100.0
    overdue_penalty = (base["overdue_complaints"] / total * 40.0) if total else 0.0
    health_score = round(
        max(
            0.0,
            min(
                100.0,
                (base["sla_compliance_pct"] * 0.6) + (res_rate * 0.4) - overdue_penalty,
            ),
        ),
        1,
    )

    return {
        **base,
        "governance_health_score": health_score,
        "by_channel": dict(by_channel),
        "daily_trend": list(trend_map.values()),
        "officer_leaderboard": officer_leaderboard[:10],
        "at_risk_watchlist": watchlist[:12],
    }
