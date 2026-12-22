"""Optional company details shared by the issuer form, invoice and CII export."""

from i18n import t

LEGAL_FIELDS = (
    "legal_form", "registered_office", "register_court", "register_number",
    "managing_directors", "legal_extra",
)


def company_fields(seller: dict) -> dict[str, str]:
    return {key: value for key in LEGAL_FIELDS if (value := (seller.get(key) or "").strip())}


def legal_information(seller: dict, language: str, *, include_register_number: bool = False,
                      compact: bool = False) -> str:
    """BT-33 text. Only the visible invoice also needs the separate BT-30 value."""
    labels = t(language)
    parts = []
    for field, value in company_fields(seller).items():
        if field == "register_number" and not include_register_number:
            continue
        if field in ("registered_office", "managing_directors") or (field == "register_court" and not compact):
            value = f"{labels[field]}: {value}"
        parts.append(value)
    return " · ".join(parts)
