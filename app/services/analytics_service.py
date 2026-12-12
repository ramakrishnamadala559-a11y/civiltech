"""Role-scoped analytics, department performance KPIs, spatial summaries, and safe CSV export."""

from __future__ import annotations

import csv
import html
import io
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.db.models.complaint import Complaint, ComplaintStatus
from app.db.models.jurisdiction import Department, Jurisdiction
from app.db.models.user import User
from app.services.complaint_service import scope_complaints_query
from app.services.gis_service import get_descendant_jurisdiction_ids


def _scoped_analytics_query(
    db: Session,
    base_query: Select,
    *,
    user: User,
    jurisdiction_id: uuid.UUID | None = None,
) -> Select:
    q = scope_complaints_query(db, base_query, user)
    if jurisdiction_id is not None:
        desc_ids = get_descendant_jurisdiction_ids(db, jurisdiction_id)
        if not desc_ids:
            return q.where(Complaint.id.is_(None))
        q = q.where(Complaint.jurisdiction_id.in_(desc_ids))
    return q


def _ensure_aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _csv_safe_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def get_dashboard_analytics(
    db: Session, *, user: User, jurisdiction_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Compute scoped grievance analytics, department performance, and aging buckets."""
    q = _scoped_analytics_query(db, select(Complaint), user=user, jurisdiction_id=jurisdiction_id)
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


def export_complaints_csv(
    db: Session, *, user: User, jurisdiction_id: uuid.UUID | None = None
) -> str:
    """Export scoped grievances to CSV with private citizen PII redacted."""
    q = _scoped_analytics_query(
        db,
        select(Complaint).order_by(Complaint.created_at.desc()),
        user=user,
        jurisdiction_id=jurisdiction_id,
    )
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
    open_count = int(
        db.execute(
            select(func.count(Complaint.id)).where(
                Complaint.status.notin_(
                    [
                        ComplaintStatus.RESOLVED.value,
                        ComplaintStatus.CLOSED.value,
                        ComplaintStatus.REJECTED.value,
                    ]
                )
            )
        ).scalar_one()
    )
    overdue_count = int(
        db.execute(
            select(func.count(Complaint.id)).where(Complaint.is_overdue.is_(True))
        ).scalar_one()
    )
    active_depts = int(
        db.execute(
            select(func.count(Department.id)).where(Department.is_active.is_(True))
        ).scalar_one()
    )
    active_jurs = int(
        db.execute(
            select(func.count(Jurisdiction.id)).where(Jurisdiction.is_active.is_(True))
        ).scalar_one()
    )
    avg_rating_val = db.execute(
        select(func.avg(Complaint.citizen_rating)).where(Complaint.citizen_rating.is_not(None))
    ).scalar_one()
    total_ratings = int(
        db.execute(
            select(func.count(Complaint.id)).where(Complaint.citizen_rating.is_not(None))
        ).scalar_one()
    )
    return {
        "total_grievances": total,
        "open_grievances": open_count,
        "resolved_grievances": resolved,
        "overdue_grievances": overdue_count,
        "resolution_rate_pct": round((resolved / total) * 100.0, 1) if total else 0.0,
        "active_departments": active_depts,
        "active_jurisdictions": active_jurs,
        "avg_citizen_rating": round(float(avg_rating_val), 2)
        if avg_rating_val is not None
        else None,
        "total_ratings": total_ratings,
        "generated_at": utcnow().isoformat(),
    }


def get_advanced_admin_dashboard(
    db: Session, *, user: User, jurisdiction_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Compute executive 14-day trends, officer leaderboard, SLA watchlist, and health score."""
    base = get_dashboard_analytics(db, user=user, jurisdiction_id=jurisdiction_id)
    q = _scoped_analytics_query(db, select(Complaint), user=user, jurisdiction_id=jurisdiction_id)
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
                    "officer_role": c.assigned_officer.role if c.assigned_officer else "",
                    "assigned": 0,
                    "resolved": 0,
                    "overdue": 0,
                    "sla_met": 0,
                    "sla_measured": 0,
                    "_res_hours": [],
                    "_ratings": [],
                },
            )
            o_entry["assigned"] += 1
            if c.status in {ComplaintStatus.RESOLVED.value, ComplaintStatus.CLOSED.value}:
                o_entry["resolved"] += 1
            if c.is_overdue:
                o_entry["overdue"] += 1
            if c.resolved_at is not None:
                created_dt = _ensure_aware(c.created_at)
                resolved_dt = _ensure_aware(c.resolved_at)
                o_entry["_res_hours"].append(
                    max((resolved_dt - created_dt).total_seconds() / 3600.0, 0.0)
                )
                if c.sla_due_at is not None:
                    o_entry["sla_measured"] += 1
                    if resolved_dt <= _ensure_aware(c.sla_due_at):
                        o_entry["sla_met"] += 1
            elif c.sla_due_at is not None and now > _ensure_aware(c.sla_due_at):
                o_entry["sla_measured"] += 1
            if c.citizen_rating is not None:
                o_entry["_ratings"].append(c.citizen_rating)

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
        hrs = o.pop("_res_hours")
        rats = o.pop("_ratings")
        res_pct = round((o["resolved"] / o["assigned"]) * 100.0, 1) if o["assigned"] else 0.0
        sla_pct = (
            round((o["sla_met"] / o["sla_measured"]) * 100.0, 1) if o["sla_measured"] else 100.0
        )
        avg_rating = round(sum(rats) / len(rats), 2) if rats else None
        rating_pct = (avg_rating / 5.0 * 100.0) if avg_rating is not None else 80.0
        overdue_ratio = (o["overdue"] / o["assigned"]) if o["assigned"] else 0.0
        perf_score = round(
            max(
                0.0,
                min(
                    100.0,
                    (res_pct * 0.40)
                    + (sla_pct * 0.30)
                    + (rating_pct * 0.20)
                    + ((1.0 - overdue_ratio) * 10.0),
                ),
            ),
            1,
        )
        grade = (
            "A+"
            if perf_score >= 90
            else "A"
            if perf_score >= 80
            else "B"
            if perf_score >= 65
            else "C"
            if perf_score >= 50
            else "D"
        )
        o["resolution_rate_pct"] = res_pct
        o["sla_compliance_pct"] = sla_pct
        o["avg_resolution_hours"] = round(sum(hrs) / len(hrs), 2) if hrs else None
        o["avg_citizen_rating"] = avg_rating
        o["performance_score"] = perf_score
        o["grade"] = grade
        officer_leaderboard.append(o)
    officer_leaderboard.sort(
        key=lambda x: (x["performance_score"], x["resolved"], -x["overdue"]), reverse=True
    )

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


def get_feedback_summary(
    db: Session, *, user: User, jurisdiction_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Compute scoped citizen satisfaction rating distribution and non-PII feedback list."""
    q = _scoped_analytics_query(
        db,
        select(Complaint)
        .where(Complaint.citizen_rating.is_not(None))
        .order_by(Complaint.updated_at.desc()),
        user=user,
        jurisdiction_id=jurisdiction_id,
    )
    rows = db.execute(q).scalars().all()
    dist = {str(star): 0 for star in range(1, 6)}
    total_ratings = len(rows)
    rating_sum = 0
    recent: list[dict[str, Any]] = []
    for c in rows:
        if c.citizen_rating is None:
            continue
        dist[str(c.citizen_rating)] = dist.get(str(c.citizen_rating), 0) + 1
        rating_sum += c.citizen_rating
        if len(recent) < 15:
            recent.append(
                {
                    "tracking_number": c.tracking_number,
                    "title": c.title,
                    "department_name": c.department.name if c.department else "",
                    "category_name": c.category.name if c.category else "",
                    "rating": c.citizen_rating,
                    "feedback": c.citizen_feedback,
                    "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
                }
            )
    return {
        "total_ratings": total_ratings,
        "avg_rating": round(rating_sum / total_ratings, 2) if total_ratings else None,
        "rating_distribution": dist,
        "recent_feedback": recent,
    }


def generate_live_govt_report(
    db: Session, *, user: User, jurisdiction_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Generate a live structured AP Government Grievance Redressal Executive Report."""
    adv = get_advanced_admin_dashboard(db, user=user, jurisdiction_id=jurisdiction_id)
    fb = get_feedback_summary(db, user=user, jurisdiction_id=jurisdiction_id)
    filtered_jur = db.get(Jurisdiction, jurisdiction_id) if jurisdiction_id else None
    scope_name = (
        filtered_jur.name
        if filtered_jur
        else (user.jurisdiction.name if user.jurisdiction else "Statewide / Scoped")
    )
    return {
        "report_title": "CivicPulse AI — Andhra Pradesh Grievance Redressal Live Report",
        "generated_at": utcnow().isoformat(),
        "generated_by": user.full_name,
        "generated_by_role": user.role,
        "jurisdiction_scope": scope_name,
        "department_scope": user.department.name if user.department else "All Departments",
        "summary": {
            "governance_health_score": adv["governance_health_score"],
            "total_complaints": adv["total_complaints"],
            "open_complaints": adv["open_complaints"],
            "resolved_complaints": adv["resolved_complaints"],
            "overdue_complaints": adv["overdue_complaints"],
            "escalated_complaints": adv["escalated_complaints"],
            "sla_compliance_pct": adv["sla_compliance_pct"],
            "avg_resolution_hours": adv["avg_resolution_hours"],
            "avg_citizen_rating": fb["avg_rating"],
            "total_ratings": fb["total_ratings"],
        },
        "department_performance": adv["department_performance"],
        "jurisdiction_breakdown": adv["jurisdiction_breakdown"],
        "officer_performance": adv["officer_leaderboard"],
        "at_risk_watchlist": adv["at_risk_watchlist"],
    }


def render_live_govt_report_html(report: dict[str, Any]) -> str:
    """Render a print-ready, XSS-escaped official HTML executive report."""
    s = report["summary"]
    dept_rows = "".join(
        f"<tr><td>{html.escape(str(d['department_name']))}</td>"
        f"<td>{d['total']}</td><td>{d['resolved']}</td>"
        f"<td>{d['overdue']}</td><td>{d['resolution_rate_pct']}%</td></tr>"
        for d in report["department_performance"]
    )
    off_rows = "".join(
        f"<tr><td>{html.escape(str(o['officer_name']))}</td>"
        f"<td>{o['assigned']}</td><td>{o['resolved']}</td>"
        f"<td>{o['overdue']}</td><td>{o['performance_score']} ({html.escape(o['grade'])})</td></tr>"
        for o in report["officer_performance"]
    )
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'/>"
        f"<title>{html.escape(report['report_title'])}</title>"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#0f172a}"
        "h1,h2{color:#0b2545}table{width:100%;border-collapse:collapse;margin:1rem 0}"
        "th,td{border:1px solid #cbd5e1;padding:0.45rem;text-align:left}"
        "th{background:#f1f5f9}.meta{color:#475569;font-size:0.9rem}</style></head><body>"
        f"<h1>{html.escape(report['report_title'])}</h1>"
        f"<p class='meta'>Generated: {html.escape(report['generated_at'])} | "
        f"Officer: {html.escape(report['generated_by'])} "
        f"({html.escape(report['generated_by_role'])}) | "
        f"Scope: {html.escape(report['jurisdiction_scope'])}</p>"
        "<h2>Executive Summary</h2>"
        f"<p>Health Score: <strong>{s['governance_health_score']}/100</strong> | "
        f"Total: {s['total_complaints']} | Open: {s['open_complaints']} | "
        f"Resolved: {s['resolved_complaints']} | Overdue: {s['overdue_complaints']} | "
        f"SLA Compliance: {s['sla_compliance_pct']}% | "
        f"Avg Citizen Rating: {s['avg_citizen_rating'] or 'N/A'}</p>"
        "<h2>Department Performance</h2>"
        "<table><thead><tr><th>Department</th><th>Total</th><th>Resolved</th>"
        f"<th>Overdue</th><th>Rate</th></tr></thead><tbody>{dept_rows}</tbody></table>"
        "<h2>Officer Performance Scores</h2>"
        "<table><thead><tr><th>Officer</th><th>Assigned</th><th>Resolved</th>"
        f"<th>Overdue</th><th>Score (Grade)</th></tr></thead><tbody>{off_rows}</tbody></table>"
        "</body></html>"
    )
