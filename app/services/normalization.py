"""Canonical lead normalization and deterministic payload hashing."""

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.schemas.ingestion import InstagramWebhookRequest, WebsiteWebhookRequest
from app.schemas.lead import NormalizedLead


def normalize_blank_string(value: str | None) -> str | None:
    """Trim whitespace and return None for blank strings."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def normalize_source(source: str) -> str:
    """Convert a channel/source name into its lowercase canonical identifier."""
    return source.strip().lower()


def normalize_email(email: str | None) -> str | None:
    """Trim and lowercase an email address, converting blanks to None."""
    cleaned = normalize_blank_string(email)
    return cleaned.lower() if cleaned is not None else None


def normalize_phone(phone: str | None) -> str | None:
    """Remove formatting characters while preserving any explicit country prefix."""
    cleaned = normalize_blank_string(phone)
    if cleaned is None:
        return None

    has_plus = cleaned.startswith("+")
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if not digits:
        return None
    return f"+{digits}" if has_plus else digits


def normalize_timestamp(timestamp: datetime | None) -> datetime:
    """Normalize an optional timestamp to timezone-aware UTC with server fallback."""
    if timestamp is None:
        return datetime.now(UTC)
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _serialize_budget(budget: Decimal | None) -> int | float | None:
    """Convert Decimal budget into a deterministic JSON-serializable numeric value."""
    if budget is None:
        return None
    if budget == budget.to_integral_value():
        return int(budget)
    return float(budget)


def compute_payload_hash(
    normalized: NormalizedLead,
    *,
    explicit_timestamp: datetime | None = None,
) -> str:
    """Compute a deterministic SHA-256 hash over canonical normalized payload fields."""
    canonical_payload: dict[str, Any] = {
        "source": normalized.source,
        "external_event_id": normalized.external_event_id,
        "external_contact_id": normalized.external_contact_id,
        "name": normalized.name,
        "normalized_email": normalized.normalized_email,
        "normalized_phone": normalized.normalized_phone,
        "company": normalized.company,
        "message": normalized.message,
        "source_metadata": normalized.source_metadata,
        "timestamp": (
            normalize_timestamp(explicit_timestamp).isoformat()
            if explicit_timestamp is not None
            else None
        ),
    }
    encoded = json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def normalize_instagram_payload(payload: InstagramWebhookRequest) -> NormalizedLead:
    """Convert an Instagram webhook payload into the canonical NormalizedLead schema."""
    raw_email = normalize_blank_string(str(payload.email) if payload.email else None)
    raw_phone = normalize_blank_string(payload.phone)
    username = normalize_blank_string(payload.username)

    source_metadata: dict[str, Any] = {}
    if username is not None:
        source_metadata["username"] = username

    return NormalizedLead(
        source=normalize_source("instagram"),
        external_event_id=payload.event_id.strip(),
        external_contact_id=payload.sender_id.strip(),
        name=normalize_blank_string(payload.name),
        email=raw_email,
        normalized_email=normalize_email(raw_email),
        phone=raw_phone,
        normalized_phone=normalize_phone(raw_phone),
        company=normalize_blank_string(payload.company),
        message=payload.message.strip(),
        received_at=normalize_timestamp(payload.timestamp),
        source_metadata=source_metadata,
    )


def normalize_website_payload(payload: WebsiteWebhookRequest) -> NormalizedLead:
    """Convert a website contact form payload into the canonical NormalizedLead schema."""
    raw_email = normalize_blank_string(str(payload.email) if payload.email else None)
    raw_phone = normalize_blank_string(payload.phone)
    timeline = normalize_blank_string(payload.timeline)
    budget = _serialize_budget(payload.budget)

    source_metadata: dict[str, Any] = {}
    if budget is not None:
        source_metadata["budget"] = budget
    if timeline is not None:
        source_metadata["timeline"] = timeline

    return NormalizedLead(
        source=normalize_source("website"),
        external_event_id=payload.event_id.strip(),
        external_contact_id=None,
        name=normalize_blank_string(payload.name),
        email=raw_email,
        normalized_email=normalize_email(raw_email),
        phone=raw_phone,
        normalized_phone=normalize_phone(raw_phone),
        company=normalize_blank_string(payload.company),
        message=payload.message.strip(),
        received_at=normalize_timestamp(payload.timestamp),
        source_metadata=source_metadata,
    )
