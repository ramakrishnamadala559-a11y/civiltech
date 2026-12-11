"""Health, readiness, and Prometheus metrics endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.complaint import Complaint
from app.db.session import get_db

logger = logging.getLogger("civicpulse.health")
router = APIRouter(tags=["Observability"])

HTTP_REQUESTS_TOTAL = Counter(
    "civicpulse_http_requests_total",
    "Total HTTP requests processed",
    ["method", "path", "status"],
)
OPEN_COMPLAINTS_GAUGE = Gauge(
    "civicpulse_open_complaints",
    "Current count of non-terminal grievances",
)
OVERDUE_COMPLAINTS_GAUGE = Gauge(
    "civicpulse_overdue_complaints",
    "Current count of overdue grievances",
)


@router.get("/health", summary="Liveness probe")
def health() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "state": settings.default_state_code,
    }


@router.get("/ready", summary="Readiness probe verifying database connectivity")
def ready(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    return {"status": "ready", "dialect": db.bind.dialect.name if db.bind else "unknown"}


@router.get("/metrics", summary="Prometheus metrics scrape endpoint")
def metrics(request: Request, db: Session = Depends(get_db)) -> Response:
    settings = get_settings()
    if not settings.enable_metrics:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Metrics disabled")
    if settings.metrics_bearer_token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header != f"Bearer {settings.metrics_bearer_token}":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid metrics bearer token"
            )

    try:
        open_cnt = db.execute(
            select(func.count(Complaint.id)).where(
                Complaint.status.notin_(["RESOLVED", "CLOSED", "REJECTED"])
            )
        ).scalar_one()
        overdue_cnt = db.execute(
            select(func.count(Complaint.id)).where(Complaint.is_overdue.is_(True))
        ).scalar_one()
        OPEN_COMPLAINTS_GAUGE.set(open_cnt)
        OVERDUE_COMPLAINTS_GAUGE.set(overdue_cnt)
    except Exception as exc:
        logger.debug("Unable to refresh complaint gauges for metrics: %s", exc)

    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
