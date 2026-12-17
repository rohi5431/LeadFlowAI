"""Shared FastAPI dependency annotations and re-exports."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.providers.base import QualificationProvider
from app.services.qualification_service import build_qualification_provider

AppSettings = Annotated[Settings, Depends(get_settings)]
DBSession = Annotated[Session, Depends(get_db)]


def get_qualification_provider(settings: AppSettings) -> QualificationProvider:
    """Resolve the active QualificationProvider from centralized settings."""
    return build_qualification_provider(settings)


QualificationProviderDep = Annotated[
    QualificationProvider, Depends(get_qualification_provider)
]

__all__ = [
    "AppSettings",
    "DBSession",
    "QualificationProviderDep",
    "get_db",
    "get_qualification_provider",
    "get_settings",
]
