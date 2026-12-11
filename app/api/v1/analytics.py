"""Analytics, department performance monitoring, and PII-redacted report export endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.rbac import Permission
from app.db.models.user import User
from app.db.session import get_db
from app.services.analytics_service import (
    export_complaints_csv,
    get_advanced_admin_dashboard,
    get_dashboard_analytics,
    get_public_transparency_summary,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Reporting"])


@router.get("/public-summary")
def public_summary(db: Session = Depends(get_db)) -> dict:
    return get_public_transparency_summary(db)


@router.get("/dashboard")
def get_dashboard(
    current_user: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
) -> dict:
    return get_dashboard_analytics(db, user=current_user)


@router.get("/advanced")
def get_advanced_dashboard(
    current_user: User = Depends(require_permission(Permission.ANALYTICS_READ)),
    db: Session = Depends(get_db),
) -> dict:
    return get_advanced_admin_dashboard(db, user=current_user)


@router.get("/export.csv")
def export_csv(
    current_user: User = Depends(require_permission(Permission.ANALYTICS_EXPORT)),
    db: Session = Depends(get_db),
) -> Response:
    csv_body = export_complaints_csv(db, user=current_user)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="civicpulse_ap_grievances.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )
