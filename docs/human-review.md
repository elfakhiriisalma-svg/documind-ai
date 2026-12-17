# Milestone 6 — human verification, corrections and export

The design was recorded before implementation in [milestone6-plan.md](milestone6-plan.md).
The review stage uses saved machine results. It does not run OCR, classification,
field rules or training. The published classifier and original datasets remain
unchanged; existing ML regression fixtures still train isolated temporary models.

## Machine and human data are separate

Document.fields_payload remains the machine's validated JSONB, with original
values, evidence, character offsets and extractor metadata. Human edits never
write that payload or OCR text. Each review generation stores an immutable copy
of its machine result plus its own field decisions. The original value reference
is the review ID, field name and machine_snapshot.data[field]. Human changes
have explicit provenance; machine evidence is not claimed as proof of a corrected
value that is absent from the text.

For the real fictional invoice verification: machine total_amount = "2400.00",
reviewed total_amount = "2450.00". The machine value, human correction, source
evidence and correction note remain available separately. Normalized dates are
ISO strings, money is Decimal-derived strings and absent values are null.

## Workflow and field decisions

GET /review is read-only. Before any save it reports virtual pending_review,
revision 0, with all fields unreviewed. Opening the panel does not create a row,
confirm fields or approve anything. An explicit empty PATCH can begin a review.

| Decision | Stored field state | Meaning |
| --- | --- | --- |
| Leave unreviewed | unreviewed (virtual default) | No human decision yet |
| Confirm machine value | confirmed | Explicitly accept the original machine value, including null |
| Correct value | corrected | Use a validated human-entered value |
| Clear value | cleared | Explicit reviewed absence, value null |
| Unresolved | unresolved | No reliable decision, value null; blocks approval |

Saving a draft produces in_review or needs_review if any field is unresolved.
It never approves a document. Approval is a separate POST and requires every
top-level schema field to be confirmed, corrected or cleared. Optional fields
that are genuinely absent can be confirmed as null or explicitly cleared.
Monetary values require an explicit currency before approval. Arrays/dictionaries
are reviewed as whole fields; individual entries currently have no separate state.

An approved review is read-only until explicitly reopened. Reopening retains its
decisions, increments revision and clears current approval. Approval applies only
to the last saved draft; unsaved browser form input is not submitted by approval.

## Correction validation

Only fields from the document category's existing Pydantic schema are accepted.
Request objects reject unexpected keys; nested values cannot bypass field types.

- Dates use the shared conservative parser: ISO, unambiguous numeric and supported
  English/French month names. Invalid dates and 03/04/2026 are rejected.
- Monetary corrections must be strings, not JSON floats. The shared Decimal parser
  accepts safe localized formats without rounding. Ambiguous 1,250, malformed
  digits, NaN and conflicting currency markers are rejected. Provide a separate
  currency and amount in the same PATCH if currency is missing. Approval checks
  currency again even for confirmed machine amounts.
- Currency accepts known aliases or an explicitly entered three-letter code.
  This checks code structure, not a complete external ISO registry. A bare dollar
  symbol is insufficient. No default currency is invented.
- Names use NFC Unicode normalization and trim outer whitespace, preserving French
  accents and internal punctuation. Scalars have a 512-character limit; number/
  reference fields 128, dates/amounts 80, notes 1000. Controls/invisible formatting
  characters are rejected; raw machine text is not changed.
- Parties require 1–30 strings. Additional form fields accept at most 100 labels
  (80 characters each) with string/null values (up to 1000 characters), not nested
  arbitrary objects. Empty/missing human values use clear rather than a correction
  containing null or an empty string.

Notes are optional. Events store the validated normalized human value and note;
they do not invent source evidence or automatically infer reviewer identity.

## PostgreSQL schema and audit

Migration **0005_human_reviews** follows 0004 and adds two tables without changing
any existing document value:

| Table | Main columns |
| --- | --- |
| document_reviews | UUID id, document_id FK, generation, revision, status, source_fingerprint, immutable machine_snapshot JSONB, field_reviews JSONB, created_at, updated_at, approved_at |
| review_events | integer id, document_id FK, review_id FK, revision, action, field, previous/new JSONB, note, created_at |

Foreign keys use RESTRICT. Constraints enforce positive revisions/generations,
valid stored workflow statuses and unique document/generation pairs. Document/
revision indexes support retrieval. A review revision is document-wide and
monotonically increases on each successful action; a new generation starts after
the preceding generation's final revision. Field entries retain their own last
changed revision and timestamp.

Every save adds workflow/field events in the same transaction as review changes.
Field events retain previous and new value/state. Begin/new-source events retain
the immutable snapshot reference. Approve/reopen events retain status transitions.
Events are application-append-only: there is no event update/delete API. They
are not protected against a database administrator rewriting tables. No verified
authentication exists; reviewer_identity is null, with no invented names.

Example actual invoice event, abbreviated:

```json
{
  "action": "field",
  "field": "total_amount",
  "revision": 1,
  "previous": {"state": "unreviewed", "value": "2400.00"},
  "new": {"state": "corrected", "value": "2450.00"},
  "note": "Fictional human correction for verification"
}
```

Full events include real UTC timestamps, review/document IDs, state metadata and
notes. History returns paginated events and retained review generations, with
stored_status and source_current flags. Historical approval is not a claim that
an older generation is currently valid.

## Concurrency and source invalidation

Every write first locks the same Document row used by OCR/classification/fields,
then compares expected_revision. Conflicting active locks and stale revisions
return 409; no last-write-wins overwrite occurs. Read/export requests use a shared
row lock to obtain consistent machine/review state while preventing concurrent
source mutation. Exceptions roll back human values and all pending audit events;
database failures use the existing sanitized 503 handler.

The first draft also requires the source_fingerprint returned by GET /review.
This prevents a revision-0 form from confirming machine data that changed since
the screen was opened. The frontend sends it on every draft save. Later saves
also compare the review's stored source fingerprint against the current source.

The fingerprint covers the exact field-extraction generation (timestamp/version,
payload/evidence), text hash and classification dependency/model metadata.
Successful field reprocessing creates a new generation even if values match.
Changed OCR text or classification invalidates current fields and therefore the
review. Failed reprocessing retains the previous valid source and approval.

A stale GET reports needs_review, stale=true and stored_status separately. Its
historical corrections remain readable but are **never applied** to current
machine data. If current fields do not exist, export is blocked. Once new fields
exist, explicit reopen/reset creates a new unreviewed generation; old review rows
and events remain intact. Old corrections are not automatically copied.

## API

All routes start with /api/documents/{document_id}:

| Route | Behavior |
| --- | --- |
| GET /review | Machine/current values, saved review, field decisions, status, revision, fingerprint, stale flag |
| PATCH /review | Explicit draft save; expected_revision and changes; first save requires expected_source_fingerprint |
| POST /review/approve | Explicit completeness/current-source approval; expected_revision required |
| POST /review/reopen | Reopen approved review; stale reset additionally needs reset_for_current_source=true |
| GET /review/history?limit=20&offset=0 | Audit events and historical generations |
| GET /export/json | Backend-generated stable export envelope |
| GET /export/csv | Backend-generated UTF-8 CSV |

Unknown documents return 404; malformed requests/values 422; missing supported
fields, stale source/revision, incomplete approval or active lock 409; database
failures sanitized 503. Existing processing endpoints remain unchanged.

Example PowerShell draft and approval:

```powershell
$documentId = 'REPLACE-WITH-A-PROCESSED-CLASSIFIED-EXTRACTED-UUID'
$api = "http://127.0.0.1:8000/api/documents/$documentId"
$review = Invoke-RestMethod "$api/review"
$body = @{
    expected_revision = $review.revision
    expected_source_fingerprint = $review.source_fingerprint
    changes = @{ total_amount = @{ action = 'correct'; value = '2450.00'; note = 'Checked amount' } }
} | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Patch "$api/review" -ContentType 'application/json' -Body $body
# Review every other field explicitly before approving.
$review = Invoke-RestMethod "$api/review"
$approval = @{ expected_revision = $review.revision } | ConvertTo-Json
Invoke-RestMethod -Method Post "$api/review/approve" -ContentType 'application/json' -Body $approval
Invoke-RestMethod "$api/review/history?limit=100"
```

## Export contract: documind.export.v1

JSON includes document UUID/category/original filename; extraction date/version,
model/source metadata; machine_fields; reviewed_fields; review_source_machine_fields;
effective_fields; value_basis; reviewed_fields_scope; review status/revision/
generation/stale/approval metadata; per-field provenance/evidence; exported_at.
No storage path, database credentials or original uploaded file bytes are included.
Money remains decimal strings, dates ISO, absent fields null, nested data JSON.

Default export overlays saved current draft decisions on machine values, with
value_basis=review_draft. A current approved review uses human_approved. An
unreviewed/stale review uses current machine values with value_basis=machine;
historical reviewed_fields are labeled stale_previous_source and are not applied.
Unresolved human decisions export null with human_unresolved provenance and
needs_review status. Default draft export is permitted but is never called verified.

`?approved=true` on either export requires an explicitly approved **current**
review; stale/unapproved states return 409. Export filenames use UUIDs and response
headers specify attachment and no-store. Files represent their export timestamp;
an already downloaded file cannot be revoked if source data changes later.

Actual fictional exports: [invoice JSON](examples/review-invoice.json),
[invoice CSV](examples/review-invoice.csv), [certificate JSON](examples/review-certificate.json),
[contract JSON](examples/review-contract.json), [form JSON](examples/review-form.json).
The unresolved form export is intentionally an unapproved draft.

CSV uses one row/document, UTF-8 with BOM for accented text, quoted cells and
CRLF. Metadata columns precede category-schema fields in fixed order, followed
by field__source columns. Null is an empty CSV cell; JSON preserves the null type.
Parties/identified_fields use compact JSON strings inside a cell. Monetary cells
are prefixed with a tab to preserve text precision in spreadsheet import; the
prefix remains in programmatic CSV data and should be removed only from those
documented monetary columns. Formula-like ASCII/full-width prefixes and leading
control cases are escaped; embedded separators/quotes stay inside quoted cells.
See [OWASP CSV Injection](https://community.owasp.org/attacks/CSV_Injection).
Spreadsheet behavior varies, especially after saving/reopening. JSON is the
lossless canonical export; do not execute cell contents or use float conversion.

For example, the actual invoice CSV's total_amount cell is `"\t2450.00"` (the file
contains a literal leading tab), with total_amount__source=human_corrected,
review_status=approved and value_basis=human_approved. The source machine total
remains 2400.00 in the JSON layer and database.

## Streamlit workflow

After Extract Information, open **Review & Correct Information**. Each field
shows its original machine value, editable review value, type, evidence, state,
and available ambiguity warnings. Select a decision; text is used only for Correct
value, and arrays/objects require JSON. Save review draft explicitly. Reruns do
not persist edits; browser form input can be lost on navigation/refresh, so save
drafts before leaving. All widgets are keyed by document/revision.

Approve saved review is separate from form submission. Approved records can be
reopened. A stale review is read-only until Start review of current extraction.
Load review history exposes events and retained generations. Prepare JSON and
CSV exports fetches actual backend bytes; the frontend does not manufacture
export data. Require approved export enforces the stricter API mode. Prepared
downloads refresh backend bytes when rendered to avoid presenting stale approvals.
Existing OCR text, machine fields, classification and downloads remain visible.

## Run and verify on Windows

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
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Second terminal:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

Open localhost:8501 or localhost:8000/docs. Keep the existing private .env and
model; no new dependency or model training is needed. Full/native checks:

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

With ports 8000/8501 free, repeat the real verification:

```powershell
# Adds four new synthetic documents/reviews; preserves prior records/history.
.\.venv\Scripts\python.exe -m scripts.verify_review
# Adds one more invoice to verify a changed source before the first draft save.
.\.venv\Scripts\python.exe -m scripts.verify_review --source-guard-only
```

Both scripts use real HTTP, AppTest form submissions, Tesseract, published local
ML, field rules, SQL inspection and exports read back from disk. Only their own
servers stop afterward; PostgreSQL remains running. This is automated UI testing,
not manual browser/Excel interaction. Results are in human-review-verification.json
and the chronological verification record. Downloads are checked as UTF-8 JSON/
CSV bytes; no spreadsheet application was used to execute/open formulas.

## Limitations and next milestone

No verified authentication/real reviewer attribution, roles, signatures, encryption
at rest, tamper-resistant audit storage or production multi-tenant authorization
exists. The application appends audit events, but database administrators retain
write privileges. Storing audit copies increases local sensitive data retention;
back up database/uploads/private configuration together and restrict access.

Approval records explicit human action, not objective correctness. Corrections
are not automatically checked against source text or legal/accounting semantics.
Dates/amounts remain conservatively limited to supported parsing formats. Nested
values use one field-level decision. Bulk export and correction migration across
source generations are not implemented. Before Milestone 7, prioritize real
authentication/permissions, attributable audit, retention/backups, independent
real-document testing, and a clear approved-data policy before workflow automation.
