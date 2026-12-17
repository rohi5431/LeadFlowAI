"""Constrained, non-LLM template rendering for approved follow-up messages."""

from app.actions.templates import load_followup_template


def _safe_name(name: str | None) -> str:
    if name and name.strip():
        return name.strip()
    return "there"


def _safe_business_need(business_need: str | None) -> str:
    if business_need and business_need.strip():
        return business_need.strip().rstrip(".")
    return "our AI automation solutions"


def generate_followup_message(
    *,
    template_name: str,
    lead_name: str | None,
    business_need: str | None,
    booking_url: str | None = None,
    clarification_question: str | None = None,
    template_version: str = "v1",
) -> str:
    """Render a constrained, personalized follow-up message without fabricating details."""
    template = load_followup_template(template_name, version=template_version)
    safe_name = _safe_name(lead_name)
    safe_need = _safe_business_need(business_need)

    if template_name == "hot":
        if booking_url:
            booking_clause = (
                " You can use our configured consultation link to arrange a discussion: "
                f"{booking_url}"
            )
        else:
            booking_clause = (
                " A member of our team can follow up with next steps to arrange a consultation."
            )
        return template.format(
            name=safe_name,
            business_need=safe_need,
            booking_clause=booking_clause,
        )

    if template_name == "warm":
        question = (
            clarification_question.strip()
            if clarification_question and clarification_question.strip()
            else "your approximate budget and target timeline?"
        )
        return template.format(
            name=safe_name,
            business_need=safe_need,
            clarification_question=question,
        )

    if template_name == "cold":
        return template.format(
            name=safe_name,
            business_need=safe_need,
        )

    raise ValueError(f"Unsupported follow-up template '{template_name}'.")
