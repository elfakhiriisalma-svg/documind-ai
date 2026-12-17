"""Live audit using newly authored fictional documents; never edits existing records.

Requires the running local API/PostgreSQL. Saves actual responses and ground
truth under ignored data/. No mock inference, training or automatic approval.
"""

import json
import time
from datetime import datetime, timezone
from io import BytesIO
from uuid import UUID

import httpx
import pymupdf
from PIL import Image, ImageEnhance, ImageFilter
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.models.document import Document
from scripts.verify_fields import sample_bytes
from scripts.verify_ocr import character_error_rate

INVOICE = (
    "INVOICE\nInvoice Number: AUD-2026-901\nSupplier: Cedar Systems\n"
    "Customer: Bay Labs\nInvoice Date: 2026-11-29\nDue Date: 2026-12-31\n"
    "Subtotal: 2000.00 MAD\nTax Amount: 400.00 MAD\nTotal: 2400.00 MAD"
)
FRENCH = (
    "FACTURE\nNuméro de facture: AUD-FR-902\nFournisseur: Atelier Boréal\n"
    "Client: Société Azur\nDate de facture: 29/11/2026\n"
    "Total HT: 1000.00 EUR\nMontant TVA: 200.00 EUR\nTotal TTC: 1200.00 EUR"
)
CONTRACT = (
    "SERVICE AGREEMENT\nContract Title: Software Support Contract\n"
    "Contract Reference: AUD-CON-903\nParty 1: Cedar Systems\nParty 2: Bay Labs\n"
    "Signing Date: 2026-11-29\nEffective Date: 2026-12-01\n"
    "Expiration Date: 2027-12-01\nContract Amount: 8000.00 MAD\n"
    "The parties agree to provide services under the terms of this contract."
)
CERTIFICATE = (
    "CERTIFICATE OF COMPLETION\nCertificate Type: Training Completion Certificate\n"
    "Certificate Number: AUD-CERT-904\nIssuer: Fictional Learning Institute\n"
    "Recipient: Lina Example\nIssue Date: 2026-11-29\n"
    "This certifies that Lina Example has completed the Python training course."
)
FORM = (
    "APPLICATION FORM\nForm Title: Training Registration Form\n"
    "Form Reference: AUD-FORM-905\nApplicant Name: Sami Example\n"
    "Submission Date: 2026-11-29\nEmail: sami@example.invalid\n"
    "Please complete the application form and submit your registration details."
)


def pdf_bytes(pages):
    with pymupdf.open() as pdf:
        for kind, text in pages:
            page = pdf.new_page()
            if kind == "digital":
                page.insert_text((40, 60), text, fontsize=13)
            else:
                page.insert_image(page.rect, stream=sample_bytes(text))
                if kind == "caption":
                    page.insert_text((40, 820), "Page 1", fontsize=9)
        return pdf.tobytes()


def cases():
    image = sample_bytes(INVOICE)
    with Image.open(BytesIO(image)) as source:
        jpeg = BytesIO()
        source.save(jpeg, format="JPEG", quality=90)
        poor = source.resize((680, 420)).filter(ImageFilter.GaussianBlur(0.8))
        poor = ImageEnhance.Contrast(poor).enhance(0.45)
        degraded = BytesIO()
        poor.save(degraded, format="JPEG", quality=30)
    invoice_fields = {"invoice_number": "AUD-2026-901", "total_amount": "2400.00"}
    return [
        ("invoice.png", image, INVOICE, "invoice", invoice_fields),
        ("invoice.jpg", jpeg.getvalue(), INVOICE, "invoice", invoice_fields),
        ("digital.pdf", pdf_bytes([("digital", INVOICE)]), INVOICE, "invoice", invoice_fields),
        ("scanned.pdf", pdf_bytes([("scan", INVOICE)]), INVOICE, "invoice", invoice_fields),
        (
            "multipage.pdf",
            pdf_bytes([("scan", INVOICE)] * 2),
            INVOICE + "\n\n" + INVOICE,
            "invoice",
            invoice_fields,
        ),
        (
            "mixed.pdf",
            pdf_bytes([("digital", INVOICE), ("scan", INVOICE)]),
            INVOICE + "\n\n" + INVOICE,
            "invoice",
            invoice_fields,
        ),
        (
            "footer.pdf",
            pdf_bytes([("caption", INVOICE)]),
            INVOICE + "\nPage 1",
            "invoice",
            invoice_fields,
        ),
        (
            "french.pdf",
            pdf_bytes([("digital", FRENCH)]),
            FRENCH,
            "invoice",
            {"invoice_number": "AUD-FR-902", "total_amount": "1200.00"},
        ),
        (
            "french.png",
            sample_bytes(FRENCH),
            FRENCH,
            "invoice",
            {"invoice_number": "AUD-FR-902", "total_amount": "1200.00"},
        ),
        (
            "contract.pdf",
            pdf_bytes([("digital", CONTRACT)]),
            CONTRACT,
            "contract",
            {"contract_reference": "AUD-CON-903"},
        ),
        (
            "certificate.png",
            sample_bytes(CERTIFICATE),
            CERTIFICATE,
            "certificate",
            {"recipient_name": "Lina Example"},
        ),
        ("form.png", sample_bytes(FORM), FORM, "form", {"applicant_name": "Sami Example"}),
        (
            "receipt.png",
            sample_bytes(
                "PAYMENT RECEIPT\nReceipt: AUD-R-906\nPaid by: Bay Labs\n"
                "Payment received: 450 MAD\nThank you for your purchase."
            ),
            None,
            "unsupported_receipt",
            {},
        ),
        (
            "unknown.png",
            sample_bytes(
                "Basalt crystals and volcanic geology\n"
                "A geological description of mantle minerals and tectonic plates."
            ),
            None,
            "unknown_probe",
            {},
        ),
        ("low-quality.jpg", degraded.getvalue(), INVOICE, "invoice", invoice_fields),
    ]


def verify():
    output = PROJECT_ROOT / "data/audit-20261129/runtime"
    output.mkdir(parents=True, exist_ok=True)
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "source": "New fictional audit documents; not real-world accuracy evidence",
        "cases": [],
        "invalid_uploads": [],
    }
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=180) as client:
        for name, content, truth, category, expected_fields in cases():
            filename = "audit-20261129-" + name
            (output / filename).write_bytes(content)
            started = time.perf_counter()
            document = (
                client.post("/api/documents", files={"file": (filename, content)})
                .raise_for_status()
                .json()
            )
            path = f"/api/documents/{document['id']}"
            extracted = client.post(path + "/extract").raise_for_status().json()
            classified = client.post(path + "/classify").raise_for_status().json()
            fields = client.post(path + "/extract-fields").raise_for_status().json()
            with Session(engine) as db:
                saved = db.get(Document, UUID(document["id"]))
                assert saved.extracted_text == extracted["extracted_text"]
                assert saved.classification_category == classified["category"]
                assert saved.fields_payload["data"] == fields["data"]
            for evidence in fields["evidence"]:
                assert (
                    extracted["extracted_text"][evidence["start"] : evidence["end"]]
                    == evidence["snippet"]
                )
            checks = {
                key: (fields.get("data") or {}).get(key) == value
                for key, value in expected_fields.items()
            }
            result = {
                "filename": filename,
                "document_id": document["id"],
                "expected_category": category,
                "actual_category": classified["category"],
                "classification_status": classified["status"],
                "confidence": classified["confidence"],
                "model_version": classified["model_version"],
                "method": extracted["method"],
                "pages": extracted["page_count"],
                "ocr_pages": extracted["ocr_page_count"],
                "ocr_seconds": extracted["processing_time_seconds"],
                "pipeline_seconds": time.perf_counter() - started,
                "normalized_cer": character_error_rate(truth, extracted["extracted_text"])
                if truth
                else None,
                "expected_field_matches": checks,
                "fields_status": fields["status"],
                "missing_fields": fields["missing_fields"],
                "review_issues": fields["review_issues"],
                "database_and_evidence_verified": True,
                "result": "PASS"
                if classified["category"] == category and all(checks.values())
                else "PARTIAL",
            }
            report["cases"].append(result)
            (output / (name + ".responses.json")).write_text(
                json.dumps(
                    {"extraction": extracted, "classification": classified, "fields": fields},
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            print(filename, result["result"], classified["category"], checks, flush=True)
        for filename, content, expected in [
            ("empty.pdf", b"", 400),
            ("corrupt.pdf", b"%PDF-1.7\nbroken\n%%EOF", 400),
            ("corrupt.png", b"\x89PNG\r\n\x1a\ninvalid", 400),
            ("unsupported.txt", b"hello", 415),
        ]:
            response = client.post("/api/documents", files={"file": (filename, content)})
            assert response.status_code == expected
            report["invalid_uploads"].append(
                {"filename": filename, "status": response.status_code, "result": "PASS"}
            )
        content = sample_bytes(INVOICE)
        # Duplicate uploads deliberately remain separate UUID records; no claimed deduplication.
        duplicate = (
            client.post("/api/documents", files={"file": ("audit-20261129-invoice.png", content)})
            .raise_for_status()
            .json()
        )
        assert duplicate["id"] != report["cases"][0]["document_id"]
        report["duplicate_upload"] = {
            "document_id": duplicate["id"],
            "distinct_uuid": True,
            "policy": (
                "Allowed separate original; automatic jobs deduplicate per document generation"
            ),
        }
    engine.dispose()
    (PROJECT_ROOT / "docs/audit-runtime-results.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    verify()
