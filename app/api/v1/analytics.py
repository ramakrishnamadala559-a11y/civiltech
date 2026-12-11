"""Analytics, department performance monitoring, and PII-redacted report export endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.rbac import Permission
from app.db.models.user import User
from app.db.session import get_db
from app.services.analytics_service import (
    export_complaints_csv,
    generate_live_govt_report,
    get_advanced_admin_dashboard,
    get_dashboard_analytics,
    get_feedback_summary,
    get_public_transparency_summary,
    render_live_govt_report_html,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Reporting"])


@router.get("/public-summary")
def public_summary(db: Session = Depends(get_db)) -> dict:
    return get_public_transparency_summary(db)


@router.get("/dashboard")
def get_dashboard(
    jurisdiction_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
) -> dict:
    return get_dashboard_analytics(db, user=current_user, jurisdiction_id=jurisdiction_id)


@router.get("/advanced")
def get_advanced_dashboard(
    jurisdiction_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
) -> dict:
    return get_advanced_admin_dashboard(db, user=current_user, jurisdiction_id=jurisdiction_id)


@router.get("/officer-performance")
def get_officer_performance(
    jurisdiction_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
) -> list[dict]:
    return get_advanced_admin_dashboard(db, user=current_user, jurisdiction_id=jurisdiction_id)[
        "officer_leaderboard"
    ]


@router.get("/feedback-summary")
def feedback_summary(
    jurisdiction_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
) -> dict:
    return get_feedback_summary(db, user=current_user, jurisdiction_id=jurisdiction_id)


@router.get("/live-report")
def live_govt_report(
    report_format: str = Query(default="json", alias="format", pattern=r"^(json|html|csv)$"),
    jurisdiction_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
):
    if report_format == "csv":
        csv_body = export_complaints_csv(db, user=current_user, jurisdiction_id=jurisdiction_id)
        return Response(
            content=csv_body,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="civicpulse_live_govt_report.csv"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    report = generate_live_govt_report(db, user=current_user, jurisdiction_id=jurisdiction_id)
    if report_format == "html":
        return Response(
            content=render_live_govt_report_html(report),
            media_type="text/html; charset=utf-8",
            headers={"X-Content-Type-Options": "nosniff"},
        )
    return report


@router.get("/export.csv")
def export_csv(
    jurisdiction_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.ANALYTICS_EXPORT)),
    db: Session = Depends(get_db),
) -> Response:
    csv_body = export_complaints_csv(db, user=current_user, jurisdiction_id=jurisdiction_id)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="civicpulse_ap_grievances.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )
