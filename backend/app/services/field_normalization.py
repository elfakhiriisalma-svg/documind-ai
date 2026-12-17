"""Conservative date/currency/money parsing; no inferred locale or OCR digit repair."""

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "january jan janvier",
            "february feb février fevrier",
            "march mar mars",
            "april apr avril",
            "may mai",
            "june jun juin",
            "july jul juillet",
            "august aug août aout",
            "september sep sept septembre",
            "october oct octobre",
            "november nov novembre",
            "december dec décembre decembre",
        ),
        1,
    )
    for name in names.split()
}
CURRENCIES = {
    "MAD": "MAD",
    "DH": "MAD",
    "DHS": "MAD",
    "DIRHAM": "MAD",
    "DIRHAMS": "MAD",
    "EUR": "EUR",
    "€": "EUR",
    "EURO": "EUR",
    "EUROS": "EUR",
    "USD": "USD",
    "GBP": "GBP",
    "£": "GBP",
    "CAD": "CAD",
    "CHF": "CHF",
    "JPY": "JPY",
}
CURRENCY_PATTERN = re.compile(
    r"(?<!\w)(?:MAD|DHS?|DIRHAMS?|EUR|EUROS?|USD|GBP|CAD|CHF|JPY)(?!\w)|[€£$]",
    re.IGNORECASE,
)


def clean(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split()).strip(" ;")


def parse_date(value: str) -> date | None:
    value = clean(value).casefold().rstrip(".")
    iso = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", value)
    day_first = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", value)
    named = re.fullmatch(r"(\d{1,2})\s+([\w]+)\.?\s+(\d{4})", value)
    month_first = re.fullmatch(r"([\w]+)\.?\s+(\d{1,2}),?\s+(\d{4})", value)
    try:
        if iso:
            return date(*map(int, iso.groups()))
        if day_first:
            first, second, year = map(int, day_first.groups())
            if first <= 12 and second <= 12 and first != second:
                return None  # 03/04 is intentionally ambiguous, even in French text.
            day, month = (first, second) if first > 12 or first == second else (second, first)
            return date(year, month, day)
        if named and named[2] in MONTHS:
            return date(int(named[3]), MONTHS[named[2]], int(named[1]))
        if month_first and month_first[1] in MONTHS:
            return date(int(month_first[3]), MONTHS[month_first[1]], int(month_first[2]))
    except ValueError:
        return None
    return None


def currency_candidates(value: str) -> set[str]:
    # A bare dollar sign has several possible currencies and must not imply USD.
    return {
        CURRENCIES.get(match.group().upper(), "ambiguous")
        for match in CURRENCY_PATTERN.finditer(value)
    }


def parse_money(value: str) -> Decimal | None:
    value = clean(value)
    # Sentence/OCR punctuation after an explicit currency is not a decimal
    # separator. Preserve numeric punctuation and never repair uncertain digits.
    if value.endswith(".") and any(
        match.end() == len(value) - 1 for match in CURRENCY_PATTERN.finditer(value)
    ):
        value = value[:-1]
    value = CURRENCY_PATTERN.sub("", value).strip()
    if not re.fullmatch(r"-?\d[\d .,]*", value):
        return None
    negative = value.startswith("-")
    value = value.removeprefix("-")
    # Validate grouping spaces before removing them. Never concatenate two amounts.
    if " " in value:
        if not re.fullmatch(r"\d{1,3}(?: \d{3})+(?:[.,]\d{2})?", value):
            return None
        value = value.replace(" ", "")
    if "." in value and "," in value:
        separator = "." if value.rfind(".") > value.rfind(",") else ","
        grouping = "," if separator == "." else "."
        if not re.fullmatch(rf"\d{{1,3}}(?:\{grouping}\d{{3}})+\{separator}\d{{2}}", value):
            return None
        value = value.replace(grouping, "").replace(separator, ".")
    elif "." in value or "," in value:
        # A lone 1,250 could be a thousands separator or three fractional digits.
        if not re.fullmatch(r"\d+[.,]\d{2}", value):
            return None
        value = value.replace(",", ".")
    if len(value) > 30:
        return None
    try:
        result = Decimal(("-" if negative else "") + value)
        return result if result.is_finite() else None
    except InvalidOperation:
        return None
