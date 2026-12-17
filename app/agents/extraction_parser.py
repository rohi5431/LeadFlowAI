"""JSON extraction parsing, evidence verification, and data precedence reconciliation."""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from app.agents.context_builder import QualificationContext
from app.schemas.qualification import (
    DecisionMakerStatus,
    EvidenceItem,
    EvidenceSourceType,
    NormalizedTimeline,
    PurchaseIntent,
    QualificationExtraction,
    StatusAvailability,
)


@dataclass
class VerificationResult:
    """Validated qualification extraction paired with evidence and conflict audit data."""

    extraction: QualificationExtraction
    verified_evidence: list[EvidenceItem] = field(default_factory=list)
    rejected_evidence: list[dict[str, Any]] = field(default_factory=list)
    unsupported_fields: list[str] = field(default_factory=list)
    conflicts: dict[str, Any] = field(default_factory=dict)


def strip_markdown_fences(raw_text: str) -> str:
    """Remove optional ```json markdown code fences surrounding model output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def parse_qualification_json(raw_text: str) -> QualificationExtraction:
    """Parse and validate raw JSON string against QualificationExtraction."""
    cleaned = strip_markdown_fences(raw_text)
    return QualificationExtraction.model_validate_json(cleaned)


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _infer_timeline_bucket(raw_timeline: str) -> NormalizedTimeline:
    """Map explicit structured timeline phrases to standardized timeline buckets conservatively."""
    lowered = raw_timeline.strip().lower()
    if any(token in lowered for token in ("immediate", "asap", "right away", "urgent")):
        return NormalizedTimeline.IMMEDIATE
    if any(token in lowered for token in ("30 day", "within a month", "2 week", "this month")):
        return NormalizedTimeline.WITHIN_30_DAYS
    if any(
        token in lowered
        for token in ("1-3 month", "1 to 3 month", "next month", "60 day", "90 day")
    ):
        return NormalizedTimeline.ONE_TO_THREE_MONTHS
    if any(token in lowered for token in ("3-6 month", "3 to 6 month")):
        return NormalizedTimeline.THREE_TO_SIX_MONTHS
    if any(token in lowered for token in ("6+ month", "more than 6 month", "next year")):
        return NormalizedTimeline.MORE_THAN_SIX_MONTHS
    if "flexible" in lowered:
        return NormalizedTimeline.FLEXIBLE
    return NormalizedTimeline.UNKNOWN


def _verify_evidence_item(
    item: EvidenceItem, context: QualificationContext
) -> tuple[bool, str | None]:
    """Verify that an EvidenceItem actually originates from its claimed source."""
    if item.source_type == EvidenceSourceType.ORIGINAL_MESSAGE:
        if not item.exact_quote:
            return False, "Missing exact_quote for original_message evidence."
        if _normalize_text(item.exact_quote) not in _normalize_text(
            context.original_message
        ):
            return False, "Quoted text was not found in the original customer message."
        return True, None

    if item.source_type == EvidenceSourceType.WEBSITE_FORM:
        field_key = (item.source_field or item.field_name).lower()
        if field_key in ("budget", "budget_amount"):
            if context.authoritative_budget is None:
                return False, "No structured website budget exists in context."
            try:
                observed_num = Decimal(str(item.observed_value).replace(",", "").strip())
                if observed_num == context.authoritative_budget:
                    return True, None
            except (InvalidOperation, ValueError):
                pass
            if str(context.authoritative_budget) in item.observed_value:
                return True, None
            return False, "Website budget evidence does not match stored form budget."

        if field_key in ("timeline", "raw_timeline", "normalized_timeline"):
            if context.authoritative_timeline is None:
                return False, "No structured website timeline exists in context."
            if _normalize_text(context.authoritative_timeline) in _normalize_text(
                item.observed_value
            ) or _normalize_text(item.observed_value) in _normalize_text(
                context.authoritative_timeline
            ):
                return True, None
            return False, "Website timeline evidence does not match stored form timeline."

        return False, f"Unsupported website_form source_field '{field_key}'."

    if item.source_type == EvidenceSourceType.INSTAGRAM_METADATA:
        if context.instagram_username and _normalize_text(
            context.instagram_username
        ) in _normalize_text(item.observed_value):
            return True, None
        return False, "Instagram metadata evidence does not match stored username."

    if item.source_type == EvidenceSourceType.VERIFIED_CRM:
        crm_values = [
            v
            for v in (
                context.lead_name,
                context.lead_email,
                context.lead_phone,
                context.lead_company,
            )
            if v is not None
        ]
        norm_obs = _normalize_text(item.observed_value)
        if any(_normalize_text(val) == norm_obs for val in crm_values):
            return True, None
        return False, "Verified CRM evidence does not match stored CRM lead values."

    return False, "Unknown evidence source_type."


def _downgrade_unsupported_field(
    extraction: QualificationExtraction,
    field_name: str,
    context: QualificationContext,
) -> bool:
    """Clear an unsupported LLM-extracted field unless backed by authoritative sources."""
    key = field_name.strip().lower()
    if key in ("business_need", "need") and extraction.business_need is not None:
        extraction.business_need = None
        return True
    if key == "service_category" and extraction.service_category is not None:
        extraction.service_category = None
        return True
    if key == "requirement_summary" and extraction.requirement_summary is not None:
        extraction.requirement_summary = None
        return True
    if key in ("budget", "budget_amount", "currency") and context.authoritative_budget is None:
        changed = extraction.budget_amount is not None or extraction.currency is not None
        extraction.budget_amount = None
        extraction.currency = None
        extraction.budget_period = None
        extraction.budget_status = StatusAvailability.UNKNOWN
        return changed
    if (
        key in ("timeline", "raw_timeline", "normalized_timeline")
        and context.authoritative_timeline is None
    ):
        changed = (
            extraction.raw_timeline is not None
            or extraction.normalized_timeline != NormalizedTimeline.UNKNOWN
        )
        extraction.raw_timeline = None
        extraction.normalized_timeline = NormalizedTimeline.UNKNOWN
        extraction.timeline_status = StatusAvailability.UNKNOWN
        return changed
    if key == "decision_maker" and extraction.decision_maker != DecisionMakerStatus.UNKNOWN:
        extraction.decision_maker = DecisionMakerStatus.UNKNOWN
        return True
    if key in ("company", "company_name") and context.lead_company is None:
        if extraction.company_name is not None:
            extraction.company_name = None
            return True
    if key in ("location", "company_location") and extraction.company_location is not None:
        extraction.company_location = None
        return True
    if key == "country" and extraction.country is not None:
        extraction.country = None
        return True
    if key == "industry" and extraction.industry is not None:
        extraction.industry = None
        return True
    if key == "purchase_intent" and extraction.purchase_intent != PurchaseIntent.UNKNOWN:
        extraction.purchase_intent = PurchaseIntent.UNKNOWN
        return True
    return False


def _ensure_missing_field(missing_fields: list[str], field_name: str) -> None:
    if field_name not in missing_fields:
        missing_fields.append(field_name)


def _remove_missing_field(missing_fields: list[str], *candidates: str) -> None:
    lowered = {c.lower() for c in candidates}
    missing_fields[:] = [item for item in missing_fields if item.lower() not in lowered]


def verify_and_reconcile_extraction(
    extraction: QualificationExtraction,
    context: QualificationContext,
) -> VerificationResult:
    """Verify evidence citations and enforce authoritative CRM/form data precedence."""
    verified_evidence: list[EvidenceItem] = []
    rejected_evidence: list[dict[str, Any]] = []
    verified_field_names: set[str] = set()
    rejected_field_names: set[str] = set()

    for item in extraction.evidence:
        is_valid, reason = _verify_evidence_item(item, context)
        if is_valid:
            verified_evidence.append(item)
            verified_field_names.add(item.field_name.strip().lower())
        else:
            rejected_field_names.add(item.field_name.strip().lower())
            rejected_evidence.append(
                {
                    "field_name": item.field_name,
                    "source_type": item.source_type.value,
                    "reason": reason or "Evidence failed verification.",
                }
            )

    unsupported_fields: list[str] = []
    for rejected_field in sorted(rejected_field_names):
        if rejected_field not in verified_field_names:
            if _downgrade_unsupported_field(extraction, rejected_field, context):
                unsupported_fields.append(rejected_field)
                _ensure_missing_field(extraction.missing_fields, rejected_field)
            reason = f"Unverified evidence rejected for '{rejected_field}'."
            if reason not in extraction.review_reasons:
                extraction.review_reasons.append(reason)

    conflicts: dict[str, Any] = {}

    # Precedence Rule 1: Authoritative Website Form Budget / Conflict
    if context.budget_conflict is not None:
        conflicts["budget"] = context.budget_conflict
        extraction.budget_amount = None
        extraction.budget_status = StatusAvailability.CONFLICTING
        _ensure_missing_field(extraction.missing_fields, "budget")
        msg = "Conflicting budget values across structured website submissions."
        if msg not in extraction.review_reasons:
            extraction.review_reasons.append(msg)
    elif context.authoritative_budget is not None:
        extraction.budget_amount = context.authoritative_budget
        extraction.budget_status = StatusAvailability.KNOWN
        _remove_missing_field(extraction.missing_fields, "budget", "budget_amount")
        if not any(
            e.source_type == EvidenceSourceType.WEBSITE_FORM
            and e.field_name.lower() in ("budget", "budget_amount")
            for e in verified_evidence
        ):
            verified_evidence.append(
                EvidenceItem(
                    field_name="budget_amount",
                    observed_value=str(context.authoritative_budget),
                    source_type=EvidenceSourceType.WEBSITE_FORM,
                    source_field="budget",
                )
            )
    elif (
        extraction.budget_amount is not None
        and extraction.budget_status == StatusAvailability.UNKNOWN
    ):
        extraction.budget_status = StatusAvailability.KNOWN

    # Precedence Rule 2: Authoritative Website Form Timeline / Conflict
    if context.timeline_conflict is not None:
        conflicts["timeline"] = context.timeline_conflict
        extraction.raw_timeline = None
        extraction.normalized_timeline = NormalizedTimeline.UNKNOWN
        extraction.timeline_status = StatusAvailability.CONFLICTING
        _ensure_missing_field(extraction.missing_fields, "timeline")
        msg = "Conflicting timeline values across structured website submissions."
        if msg not in extraction.review_reasons:
            extraction.review_reasons.append(msg)
    elif context.authoritative_timeline is not None:
        extraction.raw_timeline = context.authoritative_timeline
        extraction.timeline_status = StatusAvailability.KNOWN
        if extraction.normalized_timeline == NormalizedTimeline.UNKNOWN:
            extraction.normalized_timeline = _infer_timeline_bucket(
                context.authoritative_timeline
            )
        _remove_missing_field(
            extraction.missing_fields, "timeline", "raw_timeline", "normalized_timeline"
        )
        if not any(
            e.source_type == EvidenceSourceType.WEBSITE_FORM
            and e.field_name.lower() in ("timeline", "raw_timeline")
            for e in verified_evidence
        ):
            verified_evidence.append(
                EvidenceItem(
                    field_name="raw_timeline",
                    observed_value=context.authoritative_timeline,
                    source_type=EvidenceSourceType.WEBSITE_FORM,
                    source_field="timeline",
                )
            )
    elif (
        extraction.raw_timeline is not None
        and extraction.timeline_status == StatusAvailability.UNKNOWN
    ):
        extraction.timeline_status = StatusAvailability.KNOWN

    # Precedence Rule 3: Verified CRM Contact Details (never overwrite with LLM guesses)
    extraction.name = context.lead_name
    extraction.email = context.lead_email
    extraction.phone = context.lead_phone
    if context.lead_company is not None:
        extraction.company_name = context.lead_company

    # Ensure critical missing fields list reflects final state accurately.
    if extraction.business_need is None:
        _ensure_missing_field(extraction.missing_fields, "business_need")
    if extraction.budget_status != StatusAvailability.KNOWN:
        _ensure_missing_field(extraction.missing_fields, "budget")
    if extraction.timeline_status != StatusAvailability.KNOWN:
        _ensure_missing_field(extraction.missing_fields, "timeline")
    if extraction.decision_maker == DecisionMakerStatus.UNKNOWN:
        _ensure_missing_field(extraction.missing_fields, "decision_maker")

    extraction.evidence = verified_evidence

    return VerificationResult(
        extraction=extraction,
        verified_evidence=verified_evidence,
        rejected_evidence=rejected_evidence,
        unsupported_fields=unsupported_fields,
        conflicts=conflicts,
    )
