"""Per-issuer number suggestions. A customer suffix never starts a new sequence."""
import re

DEFAULT_PATTERN = "{yyyy}-{nnnn}/{cc}"
# Earlier annual numbers lack the ID. An archive filename without metadata
# uses "_" in place of "/" because the number must stay in a single filename.
DEFAULT_SERIES = re.compile(r"(?P<year>[0-9]{4})-(?P<seq>[0-9]{1,18})(?:[/_][A-Za-z0-9]+)?")
TOKEN = re.compile(r"\{(yyyy|yy|n{1,9}|cc)\}", re.I)


def compile_pattern(pattern: str) -> re.Pattern:
    if pattern.lower() == DEFAULT_PATTERN:
        return DEFAULT_SERIES
    # Only fixed-width years may directly adjoin the variable-width counter.
    # An ID and a counter in the same segment would be ambiguous on reload.
    tokens = [key.lower() for key in TOKEN.findall(pattern)]
    if (len(pattern) > 64 or not re.fullmatch(r"[a-zA-Z0-9_/-]*", TOKEN.sub("", pattern))
            or tokens.count("yy") + tokens.count("yyyy") != 1
            or sum(key.startswith("n") for key in tokens) != 1 or tokens.count("cc") > 1
            or any("{cc}" in part and "{n" in part for part in re.split("[-_/]", pattern.lower()))):
        raise ValueError("Invalid invoice number pattern")
    fields = {"yy": r"(?P<year>[0-9]{2})", "yyyy": r"(?P<year>[0-9]{4})", "cc": r"[A-Za-z0-9]+"}
    return re.compile(TOKEN.sub(lambda m: fields.get(m[1].lower(), r"(?P<seq>[0-9]{1,18})"), pattern))


def sequence_key(parser: re.Pattern, number: str) -> tuple[str, int] | None:
    match = parser.fullmatch(number)
    return (match["year"], int(match["seq"])) if match else None


def numbering_plan(seller: dict, numbers: list[str]) -> dict:
    pattern = seller.get("invoice_number_pattern") or DEFAULT_PATTERN
    parser = compile_pattern(pattern)
    highest: dict[str, int] = {}
    for number in [*numbers, seller.get("last_invoice_number") or ""]:
        if key := sequence_key(parser, number):
            year, seq = key
            highest[year] = max(seq, highest.get(year, 0))
    return {"pattern": pattern, "next": {year: str(seq + 1) for year, seq in highest.items()}}


def initial_number(plan: dict, year: int) -> str:
    """An ID-dependent suggestion waits until a customer is selected."""
    pattern = plan["pattern"]
    if "{cc}" in pattern.lower():
        return ""
    digits = str(year) if "{yyyy}" in pattern.lower() else str(year)[-2:]
    serial = plan["next"].get(digits, "1")
    return TOKEN.sub(lambda m: digits if m[1].lower().startswith("y") else serial.zfill(len(m[1])), pattern)
