"""API v1 router aggregator."""

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    audit,
    auth,
    complaints,
    evidence,
    health,
    jurisdictions,
    notifications,
    sla,
    tracking,
    users,
    whatsapp,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(complaints.router)
api_v1_router.include_router(tracking.router)
api_v1_router.include_router(evidence.router)
api_v1_router.include_router(jurisdictions.router)
api_v1_router.include_router(sla.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(audit.router)
api_v1_router.include_router(whatsapp.router)
