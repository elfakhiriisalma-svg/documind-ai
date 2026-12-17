"""Schema, normalization, conservative rule, and exact evidence contracts."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from backend.app.core.config import PROJECT_ROOT
from backend.app.schemas.fields import FIELD_SCHEMAS, InvoiceFields
from backend.app.services.field_extraction import FieldExtractionError, extract_fields
from backend.app.services.field_normalization import currency_candidates, parse_date, parse_money
from scripts.evaluate_fields import count_fields, load_examples, summarize


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("28/10/2026", date(2026, 10, 28)),
        ("2026-10-28", date(2026, 10, 28)),
        ("October 28, 2026", date(2026, 10, 28)),
        ("28 octobre 2026", date(2026, 10, 28)),
        ("28 février 2024", date(2024, 2, 28)),
        ("10/28/2026", date(2026, 10, 28)),
        ("11/11/2026", date(2026, 11, 11)),
        ("29/02/2024", date(2024, 2, 29)),
        ("03/04/2026", None),
        ("31/02/2026", None),
        ("2026-13-01", None),
        ("28/10/26", None),
        ("2026", None),
        ("O8/10/2026", None),
        ("tomorrow", None),
    ],
)
def test_dates_are_unambiguous_and_valid(raw, expected):
    assert parse_date(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2 500,50 MAD", "2500.50"),
        ("2500.50 MAD", "2500.50"),
        ("1,250.50 EUR", "1250.50"),
        ("1.250,50 EUR", "1250.50"),
        ("2\u202f500,50 €", "2500.50"),
        ("1,234,567.89 USD", "1234567.89"),
        ("-25.50 EUR", "-25.50"),
        ("0", "0"),
        ("2500", "2500"),
        ("1,250 EUR", None),
        ("1.250", None),
        ("20%", None),
        ("2 50,50 MAD", None),
        ("100 or 200 MAD", None),
        ("25OO.50 MAD", None),
        ("NaN", None),
        ("Infinity", None),
    ],
)
def test_money_is_exact_and_never_repaired(raw, expected):
    assert parse_money(raw) == (Decimal(expected) if expected is not None else None)


@pytest.mark.parametrize("category", FIELD_SCHEMAS)
def test_schema_all_fields_optional_and_unknown_fields_rejected(category):
    schema = FIELD_SCHEMAS[category]
    assert all(value is None for value in schema().model_dump().values())
    with pytest.raises(ValidationError):
        schema.model_validate({"invented_field": "fake"})


def test_schema_serializes_dates_and_decimals_without_floats():
    record = InvoiceFields(invoice_date=date(2026, 10, 28), total_amount=Decimal("2500.50"))
    assert record.model_dump(mode="json")["total_amount"] == "2500.50"
    assert record.model_dump(mode="json")["invoice_date"] == "2026-10-28"
    with pytest.raises(ValidationError):
        InvoiceFields(total_amount=Decimal("NaN"))


DEVELOPMENT = load_examples(PROJECT_ROOT / "datasets/field_extraction/development.json")


@pytest.mark.parametrize("row", DEVELOPMENT, ids=lambda row: row["id"])
def test_development_annotations_and_genuine_evidence(row):
    original = row["text"]
    payload = extract_fields(original, row["category"]).model_dump(mode="json")
    assert count_fields(row["ground_truth"], payload["data"])["errors"] == []
    for evidence in payload["evidence"]:
        assert original[evidence["start"] : evidence["end"]] == evidence["snippet"]
        assert evidence["raw_value"] in evidence["snippet"]
    # Every nonnull field has provenance, including normalized currency and object values.
    for field, value in payload["data"].items():
        if value is not None:
            assert any(
                item["field"] == field or item["field"].startswith(field + ".")
                for item in payload["evidence"]
            )
    assert original == row["text"]


def test_supplier_customer_and_date_contexts_remain_distinct():
    payload = extract_fields(
        "INVOICE\nInvoice Number: I-8\nSupplier: Iris\nCustomer: Cedar\n"
        "Invoice Date: 28/10/2026\nDue Date: 30/11/2026\n"
        "Subtotal: 100 EUR\nTax: 20 EUR\nTotal: 120 EUR",
        "invoice",
    )
    data = payload.data
    assert data.supplier_name == "Iris" and data.customer_name == "Cedar"
    assert data.invoice_date == date(2026, 10, 28) and data.due_date == date(2026, 11, 30)
    assert data.total_amount == Decimal("120")


def test_missing_total_not_calculated_and_currency_not_defaulted():
    result = extract_fields("INVOICE\nInvoice Number: I-9\nSubtotal: 100\nTax: 20", "invoice")
    assert result.data.total_amount is None and result.data.currency is None
    assert "total_amount" in result.missing_fields and result.review_required


def test_conflicts_unreadable_numbers_and_multiple_currencies_are_flagged():
    result = extract_fields(
        "INVOICE\nInvoice Number: A\nInvoice Number: B\nTotal: 25OO MAD\n"
        "Subtotal: 100 EUR\nInvoice Date: 03/04/2026",
        "invoice",
    )
    assert result.data.invoice_number is None and result.data.total_amount is None
    assert result.data.currency is None and result.data.invoice_date is None
    assert result.review_required


def test_bare_dollar_is_not_assumed_usd():
    assert currency_candidates("$ 100") == {"ambiguous"}
    result = extract_fields("INVOICE\nInvoice Number: A-1\nTotal: $ 100.00", "invoice")
    assert result.data.total_amount == Decimal("100.00") and result.data.currency is None


def test_explicit_title_overrides_heading_and_multiple_party_labels_work():
    result = extract_fields(
        "SERVICE CONTRACT\nContract Title: Technical Support\n"
        "Party 1: Iris and Sons\nParty 2: Maple Labs\nParty 3: Cedar Bank",
        "contract",
    )
    assert result.data.contract_title == "Technical Support"
    assert result.data.parties == ["Iris and Sons", "Maple Labs", "Cedar Bank"]


def test_form_conflicting_values_never_restore_a_guess():
    result = extract_fields(
        "APPLICATION FORM\nApplicant Name: Nora\nEmail: a@test.test\n"
        "Email: b@test.test\nEmail: a@test.test",
        "form",
    )
    assert result.data.identified_fields["Email"] is None and result.review_required


@pytest.mark.parametrize(
    ("category", "status"), [("unknown", "needs_review"), ("invoice", "needs_review")]
)
def test_uncertain_category_does_not_choose_specialized_schema(category, status):
    result = extract_fields("INVOICE\nInvoice Number: EX-1\nTotal: 500 MAD", category, status)
    assert result.data is None and result.review_required


def test_other_and_wrong_category_and_empty_text_are_safe():
    assert extract_fields("Some newsletter", "other").data is None
    conflict = extract_fields("INVOICE\nInvoice Number: A", "contract")
    assert conflict.review_required and all(
        value is None for value in conflict.data.model_dump().values()
    )
    assert extract_fields("", "invoice").review_required


def test_resource_limits_and_nontext_are_explicit():
    with pytest.raises(FieldExtractionError, match="must be a string"):
        extract_fields(None, "invoice")
    with pytest.raises(FieldExtractionError, match="limit"):
        extract_fields("x" * 1_000_001, "invoice")
    with pytest.raises(FieldExtractionError, match="Too many"):
        extract_fields("Total: 100 MAD\n" * 1001, "invoice")


def test_metrics_do_not_credit_missing_as_extracted_values():
    measured = count_fields(
        {"a": "yes", "b": "wanted", "c": None, "d": None},
        {"a": "yes", "b": "wrong", "c": "invented", "d": None},
    )
    metrics = summarize(measured["counts"])
    assert (metrics["tp"], metrics["fp"], metrics["fn"], metrics["tn"]) == (1, 2, 1, 1)
    assert metrics["precision"] == pytest.approx(1 / 3)
    assert metrics["recall"] == 0.5 and metrics["exact_match_accuracy"] == 0.5
    assert metrics["missing_field_accuracy"] == 0.5


def test_evaluation_split_is_disjoint_and_annotations_complete():
    final = load_examples(PROJECT_ROOT / "datasets/field_extraction/test.json")
    assert len(final) == 20
    assert not {row["text"] for row in final} & {row["text"] for row in DEVELOPMENT}
