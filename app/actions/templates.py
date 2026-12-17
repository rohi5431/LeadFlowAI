"""Versioned follow-up message template loader."""

from pathlib import Path

_TEMPLATES_ROOT = Path(__file__).resolve().parents[2] / "prompts" / "follow_up"


def load_followup_template(template_name: str, *, version: str = "v1") -> str:
    """Load a versioned follow-up template ('hot', 'warm', or 'cold')."""
    template_path = _TEMPLATES_ROOT / version / f"{template_name}.md"
    if not template_path.exists():
        raise FileNotFoundError(
            f"Follow-up template '{template_name}' for version '{version}' was not found."
        )
    return template_path.read_text(encoding="utf-8").strip()
