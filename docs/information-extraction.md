# Milestone 5 — structured information extraction

This describes the machine extraction stage. Milestone 6 adds a separate
[human review/correction and export layer](human-review.md) without editing these
machine values or evidence.

The system turns **saved OCR/digital text and saved classification** into optional
structured fields, genuine text evidence and review flags. It never repeats OCR,
loads/retrains the classifier, calculates missing invoice totals, or invents names,
dates or currencies. The existing TF-IDF + Logistic Regression classifier is ML.
**This new field stage is rule-based**, using category context, bilingual labels,
narrow phrase patterns and deterministic normalization. It is not trained NER or
an LLM. No spaCy model or new dependency was added; no measured need justified
the extra native/model footprint for this initial scope.

The plan was recorded before implementation in [milestone5-plan.md](milestone5-plan.md).

## Supported schemas

Every field defaults to null when missing or unresolvable. Dates use Python date,
money uses Decimal, and other values use strings/lists/dictionaries in Pydantic.

| Saved category | Fields |
| --- | --- |
| invoice | invoice_number, invoice_date, due_date, supplier_name, customer_name, subtotal, tax_amount, total_amount, currency |
| contract | contract_title, contract_reference, parties, signing_date, effective_date, expiration_date, contract_amount, currency |
| certificate | certificate_type, certificate_number, issuer, recipient_name, issue_date, expiration_date |
| form | form_title, form_reference, applicant_name, submission_date, identified_fields |
| other | unsupported: no specialized schema; data null |
| unknown / needs_review | review required: no category assumed; data null |

`identified_fields` preserves additional explicit form label/value pairs, including
blank values as null. Recognized standard fields are not duplicated there. Parties
are collected from explicit Party 1/2/3, employer/employee, landlord/tenant labels,
or a narrow “between X and Y” / “entre X et Y” sentence pattern. Company names
containing “and” are not split unless there is an explicit list separator.

## How rules and evidence work

1. Require completed text extraction and valid saved classification of that text.
2. Select bilingual label aliases for the category. Specific labels distinguish
   supplier/customer, invoice/due dates, subtotal/tax/total, and contract dates.
3. Bound each value by the next recognized label, newline or semicolon. Repeated
   spaces/tabs in labels are supported; missing characters/digits are not repaired.
4. Use a recognizable first-line heading for a title/type only when an explicit
   title/type label is absent. A heading conflicting with the selected category
   produces review with null specialized fields. Narrow certificate-completion
   recipient and contract-party context patterns supplement label rules.
5. Normalize safely and validate with the selected Pydantic schema. Distinct
   candidates or invalid/ambiguous values produce null plus review issues.
6. Preserve every candidate's raw value, exact saved-text snippet and real start/
   end character offsets. Even unresolved candidates remain available for review.

Original text is never normalized in storage. Lookup/value normalization does not
change saved evidence. Offsets refer to Python character positions in the complete
saved text: `saved_text[start:end] == snippet`. Existing extraction stores joined
text and page counts, not per-page offsets, so **page mapping is unavailable**.
No page number is guessed. Normalized values can differ from raw evidence (for
example DH → MAD or 28 octobre 2026 → 2026-10-28), under the rules below.

Examples of review issues include conflicting totals, ambiguous dates, blank form
fields, an unrecognized number, missing important identifiers/amounts, conflicting
currency symbols, and classification requiring review. Missing optional fields
appear in missing_fields without necessarily changing status to needs_review.
No field-level probability score is claimed. A successful “extracted” result does
not mean every possible field was found or semantically validated.

## Dates, money and currencies

- Dates: `28/10/2026`, `2026-10-28`, `October 28, 2026`, `28 octobre 2026` parse to
  ISO 8601. Numeric dates are accepted only when their interpretation is unique
  (or identical, such as 11/11); `03/04/2026` remains null even in French text.
  Invalid calendar dates and two-digit years are rejected, with raw evidence kept.
- Money: `2 500,50 MAD`, `2500.50 MAD`, `1,250.50 EUR`, `1.250,50 EUR` and nonbreaking
  grouping spaces parse exactly with Decimal. A lone `1,250`/`1.250` is ambiguous
  and remains null. No floating-point currency arithmetic is used. No total is
  derived from subtotal/tax, and OCR O/0 mistakes are not silently corrected.
- Currency: supported explicit markers include MAD/DH/DHS/dirham, EUR/euro/€,
  USD, GBP/£, CAD, CHF and JPY. A bare `$` is ambiguous and is not assumed USD.
  No currency is assumed when absent. Multiple currencies remain unresolved
  rather than being assigned to a single global currency field. Unlisted codes
  require extending rules through development data; they are not guessed.
- JSON serialization uses ISO dates and **decimal strings**, such as `"2500.50"`.
  Missing values are JSON null. Lists/dictionaries remain structured JSON.

Actual outputs for all four schemas, including source and evidence, are in
[field-extraction-examples.json](field-extraction-examples.json). For example,
the measured development invoice output's data object is:

```json
{
  "invoice_number": "DEV-101",
  "invoice_date": "2026-10-28",
  "due_date": "2026-11-30",
  "supplier_name": "Cedar Systems",
  "customer_name": "Bay Labs",
  "subtotal": "2000.00",
  "tax_amount": "400.00",
  "total_amount": "2400.00",
  "currency": "MAD"
}
```

## Database and dependency invalidation

Migration **0004_structured_fields**, following 0003, adds independent nullable
fields_status, fields_category, fields_payload (PostgreSQL JSONB), UTC timestamp,
extractor version, duration, text SHA-256, classification fingerprint and sanitized
error fields. The JSONB payload contains validated data, evidence, missing fields,
review issues and review_required. SQLite JSON is used only by isolated unit tests.
Document ID remains the existing UUID primary key; original records are retained.

The existing extraction status and classification fields keep their meanings.
Structured status is not_extracted (null SQL status), extracted, needs_review,
unsupported or failed. Review/unsupported decisions are valid cacheable results.

All three stages share the same PostgreSQL `FOR UPDATE NOWAIT` document lock;
conflicting requests return 409. Successful responses are built before committing.
Initial processing failures store a sanitized error; failed reprocessing of a
valid result rolls back and preserves it. Database errors roll back and return
the existing safe 503 response, never a claimed successful persistence.

Changed OCR text invalidates classification and fields in the same transaction.
A changed classification category/status/version/confidence/reason/source digest
invalidates fields. An identical decision or timestamp-only change retains them.
Failed upstream reprocessing preserves all dependent results. Stored fields also
check both source fingerprints on GET/cache so externally altered source data
cannot make stale values appear current. GET does not run OCR, ML or field rules.
Normal requests reuse cached results until explicit reprocess=true, including
after an extractor code upgrade; the stored extractor version is visible.

No history of superseded results or manual corrections is added in this milestone.
Resource bounds include a one-million-character field input limit, at most 1,000
recognized label candidates, 100 additional form fields, bounded phrase patterns
and existing upload/OCR limits. Content is never executed or logged in full.
Evidence/output may contain document content and remains local/private with
uploads and the database. This local academic app still has no authentication.

## API and Streamlit

- POST `/api/documents/{id}/extract-fields`: extract from persisted prerequisites,
  or reuse a valid cached result.
- POST `/{id}/extract-fields?reprocess=true`: explicitly rerun the current rules.
- GET `/{id}/fields`: retrieve valid saved structured results without processing.

Unknown UUID → 404; malformed UUID → 422; missing/stale prerequisites or concurrent
operation → 409; resource violation → 422; operational/database failure → safe 503.
Missing fields are normal JSON nulls; unknown/needs_review and other return 200
with review/unsupported metadata, not a fabricated specialized schema.

After upload, Extract Text and Classify Document, the **Extract Information** panel
shows the saved category, field/value table, “Not found” for nulls, exact evidence,
review warnings, UTC timestamp/version/duration and **JSON download**. Re-extract
is explicit. The existing OCR text/copy/text download remains above for comparison.
No editing/correction persistence is implemented.

## Measured synthetic evaluation

The [dataset card](../datasets/field_extraction/README.md) describes 12 development
and 20 separate final documents. Rules were developed against development/unit
cases. Final evaluation was used for reporting, not adding aliases/patterns for
its misses. No original classification dataset or trained model was modified.
Final field evaluation uses annotated categories to isolate the rules; combined
classification/OCR generalization is not measured by these numbers.

Final distribution: four each invoice/contract/certificate/form, two other and
two unknown; 16 specialized documents, 112 top-level field slots. Overall:
**81 TP, 0 FP, 8 FN, 23 TN**. A null is never credited as an extracted true positive.

| Category | Documents | Precision | Recall | F1 | Exact field match | Null handling |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| invoice | 4 | 100% | 100% | 100% | 100% | 100% |
| contract | 4 | 100% | 88.46% | 93.88% | 90.63% | 100% |
| certificate | 4 | 100% | 83.33% | 90.91% | 87.50% | 100% |
| form | 4 | 100% | 88.89% | 94.12% | 90.00% | 100% |
| overall | 16 | 100% | 91.01% | 95.29% | 92.86% | 100% |

The four other/unknown probes returned no specialized data; both unknown cases
required review. They have no applicable schema slots and are reported separately.
The final extraction run took **0.02236 seconds total** across all 20 examples;
these are local rule-engine timings, excluding OCR/HTTP/database work. Timing
varies by machine/run. Development matched all 84 annotated slots (60 TP, 24 TN).

Precision = TP/(TP+FP); recall = TP/(TP+FN); F1 is their harmonic mean. Incorrect
nonnull predictions count as FP and FN if a real value was expected. Exact match
counts correct nonnull and correct null slots over all applicable slots. Null
handling is correctly unfilled fields over all expected nulls (absent or
intentionally unresolved). Parties lists and identified_fields dictionaries use
strict whole-field matches, not inflated per-token scores. Monetary values use
Decimal equivalence; dates use ISO; other strings preserve case/accents with no
fuzzy matching. These definitions and every mismatch are saved in
[the final report](field-extraction-test-evaluation.json).

All eight misses remain documented:

- Prose contract: missed signing_date, contract_amount and currency outside
  supported labels/phrases.
- Prose certificate: missed issuer, recipient_name and issue_date in unfamiliar
  award wording.
- Form: unfamiliar “Volunteer” and “Sent on” labels remain identified_fields,
  while specialized applicant_name and submission_date are null.

Small fictional data, familiar labels and clean text make this an optimistic
functional benchmark, **not real-world accuracy**. Line-based values, multiline
names/addresses, complex tables, same-page mixed document purposes, handwriting,
unsupported labels/currencies and severe OCR corruption remain limitations.
The category-conflict heuristic is a safeguard, not verification that a document's
classification is correct. Rules can still extract an incorrect value from a
misleading explicit label; human verification remains necessary.

## Exact PowerShell commands

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m pip install -r requirements/dev.txt
$postgresControl = 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe'
& $postgresControl -D '.\data\postgres' status
if ($LASTEXITCODE -ne 0) {
    & $postgresControl -D '.\data\postgres' -l '.\data\postgres.log' -o '-h 127.0.0.1 -p 55432' -w start
}
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m scripts.evaluate_fields --split development
.\.venv\Scripts\python.exe -m scripts.evaluate_fields --split test
```

No field model training is needed. Keep the existing private .env and trained
classification artifacts; do not replace credentials or retrain for extraction.
Start the backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Second PowerShell terminal:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

Use localhost:8501 and localhost:8000/docs. Example API requests:

```powershell
$documentId = 'REPLACE-WITH-A-REAL-PROCESSED-AND-CLASSIFIED-UUID'
$api = "http://127.0.0.1:8000/api/documents/$documentId"
Invoke-RestMethod -Method Post -Uri "$api/extract-fields"
Invoke-RestMethod -Method Get -Uri "$api/fields"
Invoke-RestMethod -Method Post -Uri "$api/extract-fields?reprocess=true"
```

Run full/native tests without printing credentials:

```powershell
$env:TEST_DATABASE_URL = @'
from backend.app.core.config import get_settings
print(get_settings().database_url.set(database="documind_test").render_as_string(hide_password=False))
'@ | .\.venv\Scripts\python.exe -
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -m integration -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pip check
$env:TEST_DATABASE_URL = $null
```

With application ports 8000/8501 free, repeat the real live verification:

```powershell
# Adds six new, clearly named synthetic uploads; preserves existing records.
.\.venv\Scripts\python.exe -m scripts.verify_fields
```

The script uses actual HTTP Uvicorn, native OCR, the existing ML artifact, rule
extraction, direct SQL verification and Streamlit AppTest controls, then restarts
Uvicorn. It also checks an actual Streamlit server health endpoint. This is
automated UI verification, not manual browser interaction. Only its own server
children are stopped; PostgreSQL remains running. See the current
[verification record](verification.md) for measured application results.

## Before Milestone 6

Collect consented real annotated documents and keep vendor/template/source groups
separate; measure unknown and incorrect classification propagation, OCR mistakes
and per-field ambiguity. Prioritize multiline/layout evidence and missing label
coverage from development data. Compare a small trained NER model only if it
improves named-entity extraction on independent data. For future corrections,
design auditable raw/normalized/corrected values with provenance and versioning;
do not overwrite original evidence. No correction persistence is included here.
