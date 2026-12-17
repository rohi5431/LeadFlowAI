"""Centralized API v1 router aggregating domain route modules."""

from fastapi import APIRouter

from app.api.routes import (
    actions,
    dashboard,
    health,
    leads,
    qualifications,
    review,
    scoring,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(webhooks.router)
api_router.include_router(leads.router)
api_router.include_router(qualifications.router)
api_router.include_router(scoring.router)
api_router.include_router(actions.router)
api_router.include_router(review.router)
api_router.include_router(dashboard.router)
