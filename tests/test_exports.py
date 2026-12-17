"""Export provenance, strict approval, precision/UTF-8 and CSV formula safeguards."""

import csv
import json
from io import StringIO

import pytest

from backend.app.services.exports import csv_cell
from backend.app.services.review_validation import normalize_correction
from tests.test_reviews import approve, change, confirm_all, ready_review


def csv_row(response):
    return next(csv.DictReader(StringIO(response.content.decode("utf-8-sig"))))


def test_default_export_labels_machine_and_draft_then_approved(classification_client):
    client = classification_client
    path = ready_review(client)
    machine = client.get(path + "/export/json")
    assert machine.status_code == 200
    body = machine.json()
    assert body["value_basis"] == "machine" and body["review"]["status"] == "pending_review"
    assert body["schema_version"] == "documind.export.v1"
    assert body["reviewed_fields"] == {} and body["machine_fields"] == body["effective_fields"]
    assert body["provenance"]["total_amount"]["origin"] == "machine"
    assert "stored_path" not in machine.text and "postgres" not in machine.text
    assert "attachment" in machine.headers["content-disposition"]
    for format_name in ("json", "csv"):
        assert client.get(path + f"/export/{format_name}?approved=true").status_code == 409
    change(client, path, {"total_amount": {"action": "correct", "value": "2450.00"}})
    draft = client.get(path + "/export/json").json()
    assert draft["value_basis"] == "review_draft" and draft["review"]["status"] == "in_review"
    assert draft["machine_fields"]["total_amount"] == "2500"
    assert (
        draft["effective_fields"]["total_amount"]
        == draft["reviewed_fields"]["total_amount"]
        == "2450.00"
    )
    assert draft["provenance"]["total_amount"]["origin"] == "human_corrected"
    confirm_all(client, path, {"total_amount": {"action": "correct", "value": "2450.00"}})
    assert approve(client, path).status_code == 200
    exported = client.get(path + "/export/json?approved=true").json()
    assert exported["value_basis"] == "human_approved" and not exported["review"]["stale"]
    assert exported["review"]["reviewer_identity"] is None
    assert exported["provenance"]["total_amount"]["evidence"]
    csv_response = client.get(path + "/export/csv?approved=true")
    row = csv_row(csv_response)
    assert row["total_amount"] == "\t2450.00" and row["total_amount__source"] == "human_corrected"
    assert row["review_status"] == "approved"
    assert csv_response.headers["content-type"].startswith("text/csv")


def test_stale_review_never_applies_old_corrections_to_new_export(classification_client):
    path = ready_review(classification_client)
    confirm_all(
        classification_client, path, {"total_amount": {"action": "correct", "value": "2450.00"}}
    )
    approve(classification_client, path)
    classification_client.post(path + "/extract-fields?reprocess=true")
    result = classification_client.get(path + "/export/json").json()
    assert result["value_basis"] == "machine" and result["review"]["stale"]
    assert (
        result["review"]["status"] == "needs_review"
        and result["reviewed_fields_scope"] == "stale_previous_source"
    )
    assert result["reviewed_fields"]["total_amount"] == "2450.00"
    assert result["effective_fields"]["total_amount"] == "2500"
    assert result["provenance"]["total_amount"]["origin"] == "machine"
    assert classification_client.get(path + "/export/json?approved=true").status_code == 409
    assert classification_client.get(path + "/export/csv?approved=true").status_code == 409


def test_utf8_large_decimal_and_nulls_are_preserved(classification_client):
    path = ready_review(classification_client)
    changes = {
        "supplier_name": {"action": "correct", "value": "Éditions Cèdre"},
        "total_amount": {"action": "correct", "value": "12345678901234567890.12"},
        "customer_name": {"action": "clear"},
    }
    assert change(classification_client, path, changes).status_code == 200
    result = classification_client.get(path + "/export/json").json()
    assert result["effective_fields"]["total_amount"] == "12345678901234567890.12"
    assert result["effective_fields"]["customer_name"] is None
    row = csv_row(classification_client.get(path + "/export/csv"))
    assert row["supplier_name"] == "Éditions Cèdre"
    assert row["total_amount"] == "\t12345678901234567890.12" and row["customer_name"] == ""
    assert row["customer_name__source"] == "human_cleared"


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "+SUM(A1)",
        "-1+1",
        "@SUM(A1)",
        " \t=2+2",
        "＝1+1",
        "＋SUM(A1)",
        "\ufeff=1+1",
        "\n=1+1",
        "\tcontact",
        "\rnote",
    ],
)
def test_csv_formula_and_control_prefixes_are_neutralized(value):
    result = csv_cell(value)
    assert result[0] in ("\t", "'") and result != value


def test_csv_quoting_prevents_formula_from_becoming_a_new_cell(classification_client):
    path = ready_review(classification_client)
    value = '=SUM(1,2)";=CMD()'
    change(classification_client, path, {"customer_name": {"action": "correct", "value": value}})
    row = csv_row(classification_client.get(path + "/export/csv"))
    assert row["customer_name"] == "\t" + value
    assert row["category"] == "invoice"


@pytest.mark.parametrize(
    ("category", "field", "value", "expected"),
    [
        ("contract", "parties", ["Éditions Cèdre", "Ada Vale"], ["Éditions Cèdre", "Ada Vale"]),
        (
            "form",
            "identified_fields",
            {"Courriel": None, "Ville": "Rabat"},
            {"Courriel": None, "Ville": "Rabat"},
        ),
        ("certificate", "recipient_name", " Inès Morel ", "Inès Morel"),
        ("invoice", "currency", "cad", "CAD"),
    ],
)
def test_structured_correction_values_are_validated(category, field, value, expected):
    assert normalize_correction(category, field, value) == expected


@pytest.mark.parametrize(
    ("category", "field", "value"),
    [
        ("contract", "parties", "Alice and Bob"),
        ("contract", "parties", ["Alice", {}]),
        ("contract", "parties", []),
        ("form", "identified_fields", {"Field": {"nested": "not allowed"}}),
        ("form", "identified_fields", {"Field": 42}),
        ("invoice", "parties", ["Ada"]),
    ],
)
def test_invalid_arrays_and_nested_objects_are_rejected(category, field, value):
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        normalize_correction(category, field, value)


def test_nested_csv_values_are_json_strings():
    encoded = csv_cell(["Éditions Cèdre", "Ada Vale"])
    assert json.loads(encoded) == ["Éditions Cèdre", "Ada Vale"]
    assert json.loads(csv_cell({"Email": None})) == {"Email": None}
