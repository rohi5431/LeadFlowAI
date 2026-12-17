"""Unit tests for canonical normalization rules and deterministic payload hashing."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from app.schemas.ingestion import InstagramWebhookRequest, WebsiteWebhookRequest
from app.services.normalization import (
    compute_payload_hash,
    normalize_blank_string,
    normalize_email,
    normalize_instagram_payload,
    normalize_phone,
    normalize_source,
    normalize_timestamp,
    normalize_website_payload,
)


def test_email_and_string_normalization() -> None:
    """Whitespace is trimmed, emails are lowercased, and blanks become None."""
    assert normalize_email("  RAHUL.Sharma@Example.COM ") == "rahul.sharma@example.com"
    assert normalize_email("   ") is None
    assert normalize_email(None) is None
    assert normalize_blank_string("  Acme Corp  ") == "Acme Corp"
    assert normalize_blank_string("   ") is None
    assert normalize_source("  Instagram  ") == "instagram"


def test_phone_normalization_preserves_country_prefix_without_assumptions() -> None:
    """Formatting characters are stripped while preserving explicit country prefixes."""
    assert normalize_phone("+91 98765-43210") == "+919876543210"
    assert normalize_phone(" (415) 555-0199 ") == "4155550199"
    assert normalize_phone("   ") is None
    assert normalize_phone(None) is None


def test_timestamp_normalization_and_fallback() -> None:
    """Missing timestamps fall back to UTC; offset timestamps convert to UTC."""
    before = datetime.now(UTC)
    fallback = normalize_timestamp(None)
    after = datetime.now(UTC)
    assert fallback.tzinfo == UTC
    assert before <= fallback <= after

    ist = timezone(timedelta(hours=5, minutes=30))
    aware_ts = datetime(2026, 12, 17, 15, 30, 0, tzinfo=ist)
    assert normalize_timestamp(aware_ts) == datetime(2026, 12, 17, 10, 0, 0, tzinfo=UTC)

    naive_ts = datetime(2026, 12, 17, 10, 0, 0)
    assert normalize_timestamp(naive_ts) == datetime(2026, 12, 17, 10, 0, 0, tzinfo=UTC)


def test_instagram_and_website_normalization_produce_canonical_schema() -> None:
    """Both channel payloads normalize into NormalizedLead with deterministic hashes."""
    ig_req = InstagramWebhookRequest(
        event_id="  ig_evt_100 ",
        sender_id=" ig_user_55 ",
        username=" rahul_biz ",
        name="  Rahul Sharma ",
        email="Rahul@Example.COM ",
        phone="+91 98765 43210",
        company="   ",
        message="  Need an AI chatbot!  ",
        timestamp=datetime(2026, 12, 17, 10, 0, 0, tzinfo=UTC),
    )
    ig_norm = normalize_instagram_payload(ig_req)
    assert ig_norm.source == "instagram"
    assert ig_norm.external_event_id == "ig_evt_100"
    assert ig_norm.external_contact_id == "ig_user_55"
    assert ig_norm.name == "Rahul Sharma"
    assert ig_norm.normalized_email == "rahul@example.com"
    assert ig_norm.normalized_phone == "+919876543210"
    assert ig_norm.company is None
    assert ig_norm.message == "Need an AI chatbot!"
    assert ig_norm.source_metadata == {"username": "rahul_biz"}

    web_req = WebsiteWebhookRequest(
        event_id="web_evt_100",
        name="Rahul Sharma",
        email="rahul@example.com",
        phone="9876543210",
        company="ABC Technologies",
        message="Looking for automation.",
        budget=Decimal("200000"),
        timeline=" Within 30 days ",
    )
    web_norm = normalize_website_payload(web_req)
    assert web_norm.source == "website"
    assert web_norm.external_contact_id is None
    assert web_norm.normalized_phone == "9876543210"
    assert web_norm.source_metadata == {"budget": 200000, "timeline": "Within 30 days"}

    hash_a = compute_payload_hash(web_norm, explicit_timestamp=web_req.timestamp)
    hash_b = compute_payload_hash(web_norm, explicit_timestamp=web_req.timestamp)
    assert len(hash_a) == 64
    assert hash_a == hash_b
