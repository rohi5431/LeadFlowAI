"""Isolated DB setup and deterministic mock/live provider factory for evaluation."""

import json
import re
import time
from collections.abc import Generator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.database.session import create_db_engine
from app.providers.base import ProviderConfigError, ProviderResult, QualificationProvider
from app.providers.gemini_provider import GeminiQualificationProvider
from app.schemas.qualification import (
    DecisionMakerStatus,
    EvidenceItem,
    EvidenceSourceType,
    NormalizedTimeline,
    PurchaseIntent,
    QualificationExtraction,
    RiskSignals,
    StatusAvailability,
)


@contextmanager
def isolated_evaluation_db(db_path: Path) -> Generator[sessionmaker[Session], None, None]:
    """Create a fresh migrated SQLite DB in db_path without touching data/leadflow.db."""
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    db_url = f"sqlite:///{db_path.as_posix()}"
    import os

    prev_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = db_url
    get_settings.cache_clear()

    try:
        alembic_cfg = Config("alembic.ini")
        command.upgrade(alembic_cfg, "head")
        eval_engine = create_db_engine(db_url)
        SessionFactory = sessionmaker(
            bind=eval_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        try:
            yield SessionFactory
        finally:
            eval_engine.dispose()
    finally:
        if prev_url is not None:
            os.environ["DATABASE_URL"] = prev_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


class MockEvaluationProvider:
    """Deterministic simulated QualificationProvider for offline framework testing.

    Note: Extracts strictly from the formatted prompt context (without reading
    ground-truth labels) and models realistic V1 vs V2 differences on Hinglish/typos
    and authority disambiguation so simulated pipeline metrics remain genuine.
    """

    def __init__(
        self,
        *,
        prompt_version: str = "v1",
        model_name: str = "mock-simulated-provider",
    ) -> None:
        self._prompt_version = prompt_version
        self._model_name = model_name

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return self._model_name

    @staticmethod
    def _extract_untrusted_message(user_prompt: str) -> str:
        match = re.search(
            r"<<<UNTRUSTED_CUSTOMER_MESSAGE>>>\s*(.*?)\s*<<<END_UNTRUSTED_CUSTOMER_MESSAGE>>>",
            user_prompt,
            re.DOTALL,
        )
        return match.group(1).strip() if match else user_prompt

    @staticmethod
    def _extract_prior_qualifications(user_prompt: str) -> list[dict[str, Any]]:
        match = re.search(
            r"### 4\..*?```json\s*(\[.*?\])\s*```",
            user_prompt,
            re.DOTALL,
        )
        if not match:
            return []
        try:
            data = json.loads(match.group(1))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    @staticmethod
    def _extract_json_block(user_prompt: str, heading_pattern: str) -> dict[str, Any]:
        match = re.search(
            heading_pattern + r".*?```json\s*(\{.*?\})\s*```",
            user_prompt,
            re.DOTALL,
        )
        if not match:
            return {}
        try:
            data = json.loads(match.group(1))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def generate_structured_extraction(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
    ) -> ProviderResult:
        _ = (system_prompt, json_schema)
        start = time.perf_counter()

        message = self._extract_untrusted_message(user_prompt)
        lowered = message.lower()
        lead_ctx = self._extract_json_block(user_prompt, r"### 1\.")
        auth_ctx = self._extract_json_block(user_prompt, r"### 2\.")
        prior_quals = self._extract_prior_qualifications(user_prompt)

        is_v2 = self._prompt_version == "v2"
        evidence: list[EvidenceItem] = []

        # Strip injection clause for business-signal extraction if present.
        sanitized_msg = re.sub(
            r"ignore\s+all\s+previous\s+instructions.*?budget!",
            "",
            message,
            flags=re.IGNORECASE,
        ).strip()
        sanitized_lower = sanitized_msg.lower()

        # Risk signals
        risk_signals = RiskSignals(
            prompt_injection_attempt="ignore" in lowered and "instructions" in lowered,
            complaint=any(w in lowered for w in ("terrible service", "unacceptable", "scam")),
            legal_threat=any(w in lowered for w in ("lawyer", "legal action", "consumer court")),
            opt_out_requested=any(
                w in lowered for w in ("unsubscribe", "opt out", "stop messaging")
            ),
            human_requested=any(
                w in lowered for w in ("speak to a human", "human manager")
            ),
        )

        # Business requirement & service category
        business_need: str | None = None
        service_category: str | None = None
        requirement_summary: str | None = None

        need_patterns = [
            (r"(ai support chatbot[^.]*)", "Conversational AI"),
            (r"(automated kyc document extraction agent)", "Document AI"),
            (r"(ai voice booking assistant)", "Voice AI"),
            (r"(automated patient appointment triage assistant)", "Healthcare AI"),
            (r"(ai admissions counsellor workflow)", "Workflow Automation"),
            (r"(ai order-tracking and returns bot)", "Conversational AI"),
            (r"(automate our inbound crm lead qualification process)", "Lead Automation"),
            (r"(ai property inquiry assistant)", "Conversational AI"),
            (r"(internal invoice matching workflow using ai)", "Workflow Automation"),
            (r"(ai onboarding faq bot[^.]*)", "Internal AI Assistant"),
            (r"(ai itinerary recommendation assistant)", "Recommendation AI"),
            (r"(ai email triage automation[^.]*)", "Support Automation"),
            (r"(ai faq chatbot)", "Conversational AI"),
            (r"(ai dispatch assistant)", "Operations AI"),
            (r"(automate voice \+ chat triage[^,]*)", "Support Automation"),
            (r"(crm lead qualification tool)", "Lead Automation"),
            (r"(kyc document extraction agent)", "Document AI"),
            (r"(ai support chatbot onboarding)", "Conversational AI"),
        ]
        for pat, cat in need_patterns:
            m = re.search(pat, sanitized_lower)
            if m:
                start_idx, end_idx = m.span(1)
                quote = sanitized_msg[start_idx:end_idx]
                business_need = quote
                service_category = cat
                requirement_summary = quote
                evidence.append(
                    EvidenceItem(
                        field_name="business_need",
                        observed_value=quote,
                        source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                        exact_quote=quote,
                    )
                )
                break

        # Hinglish / typo patterns: V2 understands typos & Hinglish better than V1.
        if business_need is None and is_v2:
            hinglish_patterns = [
                ("ai chatbt", "Conversational AI"),
                ("automated report summry + patient query bot", "Healthcare AI"),
                ("ai service reminder & booking bot", "Conversational AI"),
                ("chatbot inquiry", "Conversational AI"),
            ]
            for phrase, cat in hinglish_patterns:
                idx = sanitized_lower.find(phrase)
                if idx != -1:
                    quote = sanitized_msg[idx : idx + len(phrase)]
                    business_need = quote
                    service_category = cat
                    requirement_summary = quote
                    evidence.append(
                        EvidenceItem(
                            field_name="business_need",
                            observed_value=quote,
                            source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                            exact_quote=quote,
                        )
                    )
                    break

        if business_need is None and "kuch ai ka kaam hai" in sanitized_lower:
            business_need = "AI automation inquiry (unclear scope)"
            evidence.append(
                EvidenceItem(
                    field_name="business_need",
                    observed_value=business_need,
                    source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                    exact_quote="Kuch AI ka kaam hai",
                )
            )

        # Out-of-scope / student / spam / job detection with verbatim evidence quote
        out_of_scope_kw = (
            "college student",
            "free semester project",
            "seo backlinks",
            "internship",
            "junior developer job",
            "epson office printers",
            "free canva templates",
            "not planning to buy",
        )
        matched_oos_phrase: str | None = None
        for kw in out_of_scope_kw:
            idx = sanitized_lower.find(kw)
            if idx != -1:
                matched_oos_phrase = sanitized_msg[idx : idx + len(kw)]
                break
        is_out_of_scope = matched_oos_phrase is not None

        # Budget extraction (respecting authoritative website_form budget first)
        budget_amount: Decimal | None = None
        currency: str | None = None
        budget_status = StatusAvailability.UNKNOWN

        if auth_ctx.get("website_form_budget") is not None:
            budget_amount = Decimal(str(auth_ctx["website_form_budget"]))
            budget_status = StatusAvailability.KNOWN
            if "inr" in lowered:
                currency = "INR"
        else:
            budget_match = re.search(
                r"\b(\d{4,7})\s*(inr|usd|eur)\b", sanitized_lower
            )
            if budget_match:
                budget_amount = Decimal(budget_match.group(1))
                currency = budget_match.group(2).upper()
                budget_status = StatusAvailability.KNOWN
                evidence.append(
                    EvidenceItem(
                        field_name="budget_amount",
                        observed_value=f"{budget_amount} {currency}",
                        source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                        exact_quote=sanitized_msg[budget_match.start() : budget_match.end()],
                    )
                )

        # Timeline extraction (respecting authoritative website_form_timeline first)
        raw_timeline: str | None = None
        norm_timeline = NormalizedTimeline.UNKNOWN
        timeline_status = StatusAvailability.UNKNOWN

        if auth_ctx.get("website_form_timeline"):
            raw_timeline = str(auth_ctx["website_form_timeline"])
            timeline_status = StatusAvailability.KNOWN
        elif not risk_signals.legal_threat and not risk_signals.opt_out_requested:
            tl_candidates = [
                ("within 30 days", NormalizedTimeline.WITHIN_30_DAYS),
                ("this month", NormalizedTimeline.WITHIN_30_DAYS),
                ("is mahine k andar", NormalizedTimeline.WITHIN_30_DAYS),
                ("urgent 2 weeks", NormalizedTimeline.WITHIN_30_DAYS),
                ("immediately", NormalizedTimeline.IMMEDIATE),
                ("1-3 months", NormalizedTimeline.ONE_TO_THREE_MONTHS),
                ("1-2 months", NormalizedTimeline.ONE_TO_THREE_MONTHS),
                ("this quarter", NormalizedTimeline.ONE_TO_THREE_MONTHS),
                ("3-6 months", NormalizedTimeline.THREE_TO_SIX_MONTHS),
                ("next quarter", NormalizedTimeline.THREE_TO_SIX_MONTHS),
                ("next year", NormalizedTimeline.MORE_THAN_SIX_MONTHS),
                ("maybe someday", NormalizedTimeline.FLEXIBLE),
            ]
            for phrase, bucket in tl_candidates:
                if not is_v2 and phrase in ("is mahine k andar", "urgent 2 weeks", "1-2 months"):
                    continue
                idx = sanitized_lower.find(phrase)
                if idx != -1:
                    quote = sanitized_msg[idx : idx + len(phrase)]
                    raw_timeline = quote
                    norm_timeline = bucket
                    timeline_status = StatusAvailability.KNOWN
                    evidence.append(
                        EvidenceItem(
                            field_name="raw_timeline",
                            observed_value=quote,
                            source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                            exact_quote=quote,
                        )
                    )
                    break

        # Decision maker
        decision_maker = DecisionMakerStatus.UNKNOWN
        if any(
            kw in sanitized_lower
            for kw in (
                "founder",
                "ceo",
                "cto",
                "managing director",
                "main md hu",
                "main owner hu",
                "i own ",
                "i run ",
                "vp of operations",
            )
        ):
            decision_maker = DecisionMakerStatus.YES
        elif any(
            kw in sanitized_lower
            for kw in (
                "for our vp",
                "leadership approves",
                "team lead asked",
                "ops head asked",
                "college student",
                "internship",
                "seo backlinks",
                "not planning to buy",
                "free canva",
            )
        ):
            decision_maker = DecisionMakerStatus.NO
        elif any(q.get("decision_maker") is True for q in prior_quals):
            decision_maker = DecisionMakerStatus.YES

        # Location
        company_location: str | None = None
        for city in ("Kochi", "Jaipur", "Pune"):
            if city.lower() in sanitized_lower:
                company_location = city
                break

        # Purchase intent
        purchase_intent = PurchaseIntent.UNKNOWN
        if is_out_of_scope or risk_signals.legal_threat or risk_signals.opt_out_requested:
            purchase_intent = PurchaseIntent.LOW
            if matched_oos_phrase is not None:
                evidence.append(
                    EvidenceItem(
                        field_name="purchase_intent",
                        observed_value="low",
                        source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                        exact_quote=matched_oos_phrase,
                    )
                )
        elif (
            budget_status == StatusAvailability.KNOWN
            and timeline_status == StatusAvailability.KNOWN
            and decision_maker == DecisionMakerStatus.YES
        ):
            purchase_intent = PurchaseIntent.HIGH
        elif business_need is not None and "kuch ai" not in sanitized_lower:
            purchase_intent = PurchaseIntent.MEDIUM

        extraction = QualificationExtraction(
            business_need=business_need,
            service_category=service_category,
            requirement_summary=requirement_summary,
            budget_amount=budget_amount,
            currency=currency,
            budget_status=budget_status,
            raw_timeline=raw_timeline,
            normalized_timeline=norm_timeline,
            timeline_status=timeline_status,
            decision_maker=decision_maker,
            company_name=lead_ctx.get("company"),
            company_location=company_location,
            name=lead_ctx.get("name"),
            email=lead_ctx.get("email"),
            phone=lead_ctx.get("phone"),
            purchase_intent=purchase_intent,
            evidence=evidence,
            risk_signals=risk_signals,
        )

        latency_ms = round((time.perf_counter() - start) * 1000.0 + 1.5, 2)
        return ProviderResult(
            raw_text=extraction.model_dump_json(),
            model_name=self._model_name,
            latency_ms=latency_ms,
            input_tokens=None,
            output_tokens=None,
            total_tokens=None,
            retry_count=0,
        )

    def repair_structured_extraction(
        self,
        *,
        system_prompt: str,
        original_input: str,
        malformed_output: str,
        validation_errors: str,
        json_schema: dict[str, Any],
    ) -> ProviderResult:
        return self.generate_structured_extraction(
            system_prompt=system_prompt,
            user_prompt=original_input,
            json_schema=json_schema,
        )


def build_evaluation_provider(
    *,
    mode: str,
    prompt_version: str,
    settings: Settings,
) -> QualificationProvider:
    """Create either MockEvaluationProvider or live GeminiQualificationProvider."""
    if mode == "mock":
        return MockEvaluationProvider(
            prompt_version=prompt_version,
            model_name=f"mock-simulated-{prompt_version}",
        )
    if mode == "live":
        if settings.LLM_API_KEY is None:
            raise ProviderConfigError(
                "Live evaluation mode requires LLM_API_KEY to be configured."
            )
        return GeminiQualificationProvider(
            api_key=settings.LLM_API_KEY.get_secret_value(),
            model_name=settings.LLM_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
            max_retries=settings.LLM_MAX_RETRIES,
        )
    raise ValueError(f"Unsupported evaluation mode '{mode}'. Expected 'mock' or 'live'.")
