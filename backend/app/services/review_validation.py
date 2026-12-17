"""Strict human-input validation with shared date and exact-money normalization."""

import re
import unicodedata

from fastapi import HTTPException

from backend.app.schemas.fields import FIELD_SCHEMAS
from backend.app.services.field_extraction import DATE_FIELDS, MONEY_FIELDS
from backend.app.services.field_normalization import currency_candidates, parse_date, parse_money


def text_value(value, limit: int = 512) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise HTTPException(422, "Enter a nonempty text value within the field length limit.")
    if any(unicodedata.category(char).startswith("C") for char in value):
        raise HTTPException(
            422, "Values cannot contain control or invisible formatting characters."
        )
    return unicodedata.normalize("NFC", value.strip())


def normalize_correction(category: str, field: str, value):
    if field not in FIELD_SCHEMAS[category].model_fields:
        raise HTTPException(422, "Unknown field for this document category.")
    if field in DATE_FIELDS:
        parsed = parse_date(text_value(value, 80))
        if parsed is None:
            raise HTTPException(
                422, "Invalid or ambiguous date. Enter an unambiguous date, preferably YYYY-MM-DD."
            )
        return parsed.isoformat()
    if field in MONEY_FIELDS:
        parsed = parse_money(text_value(value, 80))
        if parsed is None:
            raise HTTPException(
                422, "Invalid or ambiguous monetary amount. Use exact decimal text."
            )
        return str(parsed)
    if field == "currency":
        raw = text_value(value, 20)
        codes = currency_candidates(raw)
        if len(codes) == 1 and "ambiguous" not in codes:
            return next(iter(codes))
        if re.fullmatch(r"[A-Za-z]{3}", raw) and raw.upper() not in {"NAN", "INF"}:
            return raw.upper()  # Explicit human code, not a guessed currency.
        raise HTTPException(
            422, "State an explicit three-letter currency code; ambiguous symbols are not accepted."
        )
    if field == "parties":
        if not isinstance(value, list) or not 1 <= len(value) <= 30:
            raise HTTPException(422, "Parties must be a nonempty array of at most 30 names.")
        return [text_value(item) for item in value]
    if field == "identified_fields":
        if not isinstance(value, dict) or len(value) > 100:
            raise HTTPException(
                422, "Additional form fields must be an object of at most 100 text/null values."
            )
        result = {}
        for key, item in value.items():
            label = text_value(key, 80)
            if label in result:
                raise HTTPException(422, "Duplicate normalized form labels.")
            result[label] = text_value(item, 1000) if item is not None else None
        return result
    limit = 128 if "number" in field or "reference" in field else 512
    return text_value(value, limit)


def validate_currency(values: dict, corrected_amounts: dict | None = None) -> None:
    if not any(values.get(field) is not None for field in MONEY_FIELDS):
        return
    if not values.get("currency"):
        raise HTTPException(
            422,
            "An explicit currency is required for monetary values "
            "before approval or amount correction.",
        )
    for raw in (corrected_amounts or {}).values():
        codes = currency_candidates(raw)
        if codes and codes != {values["currency"]}:
            raise HTTPException(
                422,
                "The amount currency conflicts with the reviewed currency. "
                "Use a number and a separate currency code.",
            )
