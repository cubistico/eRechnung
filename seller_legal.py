"""Optional company details shared by the issuer form, invoice and CII export."""

from i18n import t

LEGAL_FIELDS = (
    "legal_form", "registered_office", "register_court", "register_number",
    "managing_directors", "legal_extra",
)


def legal_information(seller: dict, language: str, *, include_register_number: bool = False) -> str:
    """BT-33 text. Only the visible invoice also needs the separate BT-30 value."""
    labels = t(language)
    parts = []
    for field in LEGAL_FIELDS:
        if field == "register_number" and not include_register_number:
            continue
        value = (seller.get(field) or "").strip()
        if not value:
            continue
        if field in ("registered_office", "register_court", "managing_directors"):
            value = f"{labels[field]}: {value}"
        parts.append(value)
    return " · ".join(parts)
