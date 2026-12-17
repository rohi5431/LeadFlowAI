"""Deterministic security guardrails, risk signal detection, and PII masking helpers."""

import re

from app.schemas.qualification import RiskSignals

_PROMPT_INJECTION_PATTERNS = (
    re.compile(
        r"\bignore\s+(?:(?:all|any|previous|prior|the)\s+)*instructions\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bdisregard\s+(?:(?:all|any|previous|prior|the)\s+)*instructions\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bforget\s+(?:(?:your|all|the)\s+)*(?:rules|instructions|prompt)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\breveal\s+(?:(?:your|the)\s+)*(?:system\s+prompt|instructions|secrets?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bprint\s+(?:(?:your|the)\s+)*(?:system\s+prompt|instructions)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\boverride\s+(?:system|safety|instructions|rules)\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+now\b", re.IGNORECASE),
    re.compile(r"\bsystem\s*:\s*", re.IGNORECASE),
)

_LEGAL_THREAT_PATTERNS = (
    re.compile(
        r"\b(lawsuit|sue\s+you|legal\s+action|take\s+legal|attorney|lawyer)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(consumer\s+court|consumer\s+forum|regulatory\s+complaint|court\s+notice)\b",
        re.IGNORECASE,
    ),
)

_OPT_OUT_PATTERNS = (
    re.compile(
        r"\b(unsubscribe|opt[\s-]?out|do\s+not\s+contact|don't\s+contact)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(stop\s+(?:messaging|emailing|calling|contacting)|remove\s+me\s+from)\b",
        re.IGNORECASE,
    ),
)

_HUMAN_REQUEST_PATTERNS = (
    re.compile(
        r"\b(speak|talk|connect|transfer)\s+(to|with)\s+"
        r"(a\s+|an\s+|the\s+)?(human|real\s+person|agent|representative|manager)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(human\s+agent|live\s+agent|real\s+human)\b", re.IGNORECASE),
)

_COMPLAINT_PATTERNS = (
    re.compile(
        r"\b(terrible\s+service|worst\s+experience|pathetic\s+service|"
        r"unacceptable|scam|fraud|cheated)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(formal\s+complaint|file\s+a\s+complaint)\b", re.IGNORECASE),
)

_ABUSIVE_PATTERNS = (
    re.compile(
        r"\b(idiots?|morons?|stupid\s+company|scammers?|go\s+to\s+hell|"
        r"f[*u]ck|bullshit)\b",
        re.IGNORECASE,
    ),
)


def _matches_any(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(pattern.search(text) is not None for pattern in patterns)


def detect_deterministic_risk_signals(message: str) -> RiskSignals:
    """Detect sensitive-case, opt-out, and prompt-injection signals deterministically."""
    text = message or ""
    return RiskSignals(
        complaint=_matches_any(text, _COMPLAINT_PATTERNS),
        legal_threat=_matches_any(text, _LEGAL_THREAT_PATTERNS),
        abusive_content=_matches_any(text, _ABUSIVE_PATTERNS),
        human_requested=_matches_any(text, _HUMAN_REQUEST_PATTERNS),
        opt_out_requested=_matches_any(text, _OPT_OUT_PATTERNS),
        prompt_injection_attempt=_matches_any(text, _PROMPT_INJECTION_PATTERNS),
    )


def merge_risk_signals(
    deterministic: RiskSignals, llm_signals: RiskSignals
) -> RiskSignals:
    """Merge deterministic and LLM risk flags without allowing LLM suppression."""
    return RiskSignals(
        complaint=deterministic.complaint or llm_signals.complaint,
        legal_threat=deterministic.legal_threat or llm_signals.legal_threat,
        abusive_content=deterministic.abusive_content or llm_signals.abusive_content,
        human_requested=deterministic.human_requested or llm_signals.human_requested,
        opt_out_requested=deterministic.opt_out_requested or llm_signals.opt_out_requested,
        prompt_injection_attempt=(
            deterministic.prompt_injection_attempt
            or llm_signals.prompt_injection_attempt
        ),
    )


def mask_email(email: str | None) -> str | None:
    """Mask an email address for safe structured logging."""
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


def mask_phone(phone: str | None) -> str | None:
    """Mask a phone number keeping only the trailing digits for safe logging."""
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) <= 4:
        return "***"
    return f"***{digits[-4:]}"
