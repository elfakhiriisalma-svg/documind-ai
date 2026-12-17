# Current authenticated SaaS architecture

See [SAAS_ARCHITECTURE.md](SAAS_ARCHITECTURE.md) for React, sessions, ownership,
worker and migration 0007. The deployed AI model is unchanged. The remainder is
retained historical architecture evidence.

The opt-in [local folder importer](FOLDER_AUTOMATION.md) reuses authenticated
ingress; no schema or model change was required.

---

# Phase 3 research boundary — 29 November 2026

The application still runs the original word TF-IDF/Logistic Regression model.
The new offline `experiments/` package and training/evaluation scripts are not
imported by FastAPI or Streamlit. Licensed raw data, candidate artifacts, embeddings
and an original-model rollback copy stay under ignored data/phase3. No database
migration or production manifest change was needed.

```mermaid
flowchart LR
    S[Licensed sources] --> D[Issuer and duplicate groups]
    D --> T[Training only]
    D --> C[Calibration only]
    D --> V[Validation only]
    D --> X[Final test only]
    T --> M[Candidate fit]
    M --> P[Frozen base and sigmoid calibration]
    C --> P
    P --> V
    V --> F[Freeze model and rejection policy]
    F --> X
    X --> G{Promotion gates}
    G --> O[Original classifier retained]
```

Source-purpose labels cover only real English contracts and French forms.
Category coverage/annotation limits and historical regressions fail promotion
checks despite improved partial-test scores. No transformer was added to API
runtime dependencies, and human review remains manual. See
[MODEL_EVALUATION_REPORT.md](../MODEL_EVALUATION_REPORT.md),
[MODEL_CARD.md](../MODEL_CARD.md) and [the data protocol](../datasets/generalization_v1/README.md).

The earlier architecture and milestone evidence follows unchanged.

---

# Current architecture — Phase 2, 29 November 2026

![Application architecture](diagrams/architecture.svg)
![Processing pipeline](diagrams/pipeline.svg)

The default stack is Streamlit + FastAPI + PostgreSQL 17 + a local Python HTTP
worker. The worker orchestrates existing authenticated job endpoints; OCR, ML,
field rules, locks, retries and review logic stay in the backend. A loopback URL
and environment-proxy bypass keep the dedicated automation capability local.
Leases, attempts, errors and stage checkpoints remain in the existing database.
No schema migration was needed for this substitution. Training is offline.

OCR can opt into project-local French data with OCR_ADDITIONAL_LANGUAGE and
OCR_TESSDATA_DIR; empty values retain the original configuration. The native
language prefix and command are restored after each serialized call. Field
rules-1.1.0 adds semicolon labels based on frozen development evidence. Existing
cached outputs/reviews are never rewritten just because a rule version changes.
The published model and threshold were not changed.

Legacy n8n is stopped and excluded from default startup/Compose. Its files and
encrypted store remain intact; dependency advisories remain unresolved. This is
an operational replacement, not a clean-n8n claim. Read [automation](automation.md),
[benchmark results](../BENCHMARK_REPORT.md) and [operations](operations.md).

The sections below retain the milestone design history. References to default
n8n startup or rules-1.0.1 describe the earlier implementation, superseded above.

---

# Milestone 6 architecture

Current audit (29 November 2026): the same service boundaries remain in use.
See [the audit report](../AUDIT_REPORT.md) for verified fixes and limitations.
Upload validation now applies the configured pixel limit before decoding.
Short digital captions on large raster PDF pages trigger OCR and preserve any
omitted digital lines. Field rules are versioned rules-1.0.1; old persisted
results/reviews are not automatically rewritten. API Host/Origin guards restrict
browser access to the local deployment; they are not end-user authentication.
The optional n8n timer uses its in-memory scheduler, while the PostgreSQL job
queue/leases/checkpoints retain durability. This avoids replaying missed poll
intervals after long downtime. Native n8n dependency advisories remain unresolved.

The application has two Python processes, PostgreSQL storage, and an independent
n8n development service:

```text
Browser ──> Streamlit (127.0.0.1:8501)
                  │ HTTP /health, /api/documents, /{id}/extract, /{id}/text
                  ▼
             FastAPI (127.0.0.1:8000)
                  ├──> Local uploads/<UUID>.<verified-extension>
                  │ SQLAlchemy + psycopg
                  ▼
             PostgreSQL (Docker or configured native server)

Browser ──> n8n (Docker, localhost:5678; workflows added later)
```

- `backend/app/main.py` builds FastAPI through an application factory.
- `backend/app/api/router.py` collects feature routers. The first feature is
  `routes/health.py`. `routes/documents.py` handles uploads, paginated history,
  and individual metadata retrieval. Future features can register routers here.
  The same document router exposes synchronous extraction and stored-text retrieval.
- `backend/app/core/config.py` validates environment settings using Pydantic.
  Process environment variables take precedence over the project-root `.env`.
  `SecretStr` masks the password in settings representations, and SQLAlchemy's
  URL object handles special characters without manual URL encoding.
- `backend/app/db/session.py` provides a cached engine and session dependency.
  Database connections open only when a caller needs one. Document endpoints use
  this dependency, and the upload service commits write transactions explicitly.
- `models/document.py` defines UUID metadata, a unique relative stored path,
  document status, and a timezone-aware creation timestamp. PostgreSQL uses
  its native UUID and `TIMESTAMP WITH TIME ZONE` types. API timestamps normalize
  to UTC. `schemas/document.py` defines the response contract.
  The existing `status` now supports uploaded/processing/processed/failed. Nullable
  extraction columns store text, method, page/OCR-page counts, duration, UTC date,
  and sanitized error information. `schemas/extraction.py` provides a consistent
  extraction result, including empty successes and failed attempts.
- `backend/migrations/` and `alembic.ini` manage the database schema. Migrations
  reuse application configuration and can receive an explicit test connection.
  There is no `create_all()` or automatic migration at startup.
  Migration `0002_document_extraction` adds nullable columns without changing
  existing document metadata or stored files; legacy upload status remains valid.
- `services/file_validation.py` bounds reads to 10 MB plus one byte, normalizes
  the display filename, and checks content with pypdf/Pillow. The MIME header
  is not trusted; extensions must match the parsed format. This parses file
  structure and image data, without OCR or text extraction.
- `services/documents.py` writes to a generated UUID path with exclusive file
  creation, flushes/refreshes metadata, builds the response, and commits. It
  performs no database query after commit. A database exception triggers rollback
  and deletion of this upload; a failed cleanup is logged and reported.
- `frontend/app.py` presents the upload panel, paginated history, and details.
  `frontend/api.py` handles real HTTP requests and readable error messages. Health
  has a three-second timeout, reads have ten seconds, and uploads have thirty
  seconds. Extraction requests allow 610 seconds to accommodate the maximum
  configurable backend deadline plus response time. Requests are never retried automatically. A success message
  follows a valid HTTP 201 response; unavailable data is shown as an error.
  `frontend/extraction.py` adds extraction/reprocessing controls, actual stored
  text with Streamlit's copy icon, method/page/duration metadata, and UTF-8 text
  download. The dashboard reloads committed state after successful processing.
- `services/text_extraction.py` is the processing engine: PyMuPDF handles PDF
  opening, page text, and rendering; Pillow validates image dimensions before
  loading and applies EXIF/grayscale preprocessing; pytesseract invokes local
  Tesseract with configured language and timeout. No content is sent externally.
- `services/extractions.py` is the transaction coordinator. It looks up the
  verified record, acquires a PostgreSQL `FOR UPDATE NOWAIT` lock, returns a
  cached success when available, validates storage containment, runs the engine,
  and commits a response prepared before commit. A single process-level lock
  serializes PyMuPDF use and bounds simultaneous image allocations. Additional
  work is rejected with 429; same-document row conflicts return 409 across
  separate database connections/API processes.
- `compose.yaml` starts PostgreSQL and n8n with persistent Docker volumes.
  n8n uses SQLite in its own volume for this development foundation. It does
  not access the application's PostgreSQL database. Its image is pinned;
  PostgreSQL follows the supported version 17 image series.
- `tests/` preserves the original health/configuration tests and adds validation,
  upload persistence, failure cleanup, security, pagination, migration, and
  Streamlit interaction tests. Unit tests apply Alembic to temporary SQLite
  resources through dependency overrides. The application always uses PostgreSQL.
  The opt-in PostgreSQL integration test creates and removes its own schema
  inside an explicitly configured test database.

There is no generative model, authentication, or
automation workflow in this milestone. These are deliberate boundaries for incremental development. The
health response means the API process responds; it makes no database readiness
claim. This is a local development foundation, not a production deployment.

## Extraction flow and result preservation

The extraction flow is selected document → POST `/extract` → row lock → cache
check → one available processing slot → safe source path → per-page extraction
→ transactional result persistence → HTTP response. GET `/text` reads the last
committed result and never runs OCR. Original files are opened read-only.

For each PDF page, any Unicode letter or digit makes digital text usable. There
is no minimum number of characters or words, so `A` and `7` use direct extraction.
Whitespace/replacement/punctuation-only pages are rendered for OCR. Digital text
retains internal line/paragraph breaks; pages are joined with blank lines in
source order. A result is digital, ocr, or mixed according to the pages processed.
This is a page-level heuristic; it does not separately OCR image regions on a
page that already has usable digital text.

Successful empty text is stored as an empty string with status processed and is
cached. Missing Tesseract instead produces a failed result with a sanitized
dependency error and HTTP 503. Initial failures store their timestamp/duration
and error. Explicit `reprocess=true` replaces a previous result only on success;
failed reprocessing rolls back the transient processing status and leaves every
previous successful field unchanged. Its failed-attempt metadata is returned to
the caller, with `previous_result_available=true`, without an attempt-history
table. Database errors roll back and return the standard safe HTTP 503 error.

The row lock is held while processing. The transient processing status is flushed
inside that transaction; other readers see the last committed status. This avoids
stale permanently-processing records after a crash. A process crash releases
the PostgreSQL lock and rolls back its uncommitted changes. The design is
deliberately synchronous, without Celery/Redis or background jobs.

## Resource boundaries and native dependencies

Defaults are 20 PDF pages, 150 DPI, 12 million pixels per source image/rendered
page, one million output characters, a 20-second Tesseract timeout per call, and
a 120-second cooperative extraction deadline. PDFs exceeding the page limit are
rejected rather than truncated. Pages are rendered sequentially in grayscale;
embedded image dimensions (including inline images) are checked before rendering.
Pillow decompression safeguards remain enabled. NUL characters are removed for
PostgreSQL compatibility and line endings are normalized without flattening text.
PDF JavaScript/content is never executed, and annotations are not rendered.
Native PDF diagnostics are disabled so source tokens do not leak through logs.

PyMuPDF 1.28.2 avoids the larger layout/ONNX/LLM dependency stack included in 2.x.
It has a compatible Windows wheel for Python 3.14.3. Tesseract is a separately
installed executable; `pytesseract` only supplies the Python wrapper. Command,
language, OCR timeout, and resource limits come from environment settings.
English is the default; `eng+fra` is possible after installing French data.

The overall deadline is checked between native calls; native PDF parsing/rendering
cannot be preempted mid-call. The limits reduce ordinary memory/CPU use but are
not an OS sandbox. Complex layout reading order, rotated/poor scans, handwriting,
and the quality of recognition remain limitations. Real OCR is now verified on
five clean synthetic invoice cases with Tesseract 5.4.0.20240606 and English data;
all had 0% whitespace-normalized CER. These samples do not establish accuracy on
arbitrary documents. See the later verification record and measured JSON report.

The upload flow is browser → Streamlit → multipart FastAPI request → content
validation → UUID file storage → PostgreSQL commit → HTTP 201 → refreshed history.
List queries order by creation timestamp and UUID descending, with bounded
limit/offset pagination. PostgreSQL outages and missing migrations yield HTTP
503 instead of false success. Storage failures yield HTTP 500, and absent
document IDs yield HTTP 404.

The filesystem and SQL transaction are separate resources. Handled errors have
cleanup, but a sudden crash or ambiguous commit response can leave them out of
sync. Durable reconciliation is reserved for a later requirement. Keep the
uploads directory and database together when backing up or relocating data.

The source remains in `CV`. It currently contains only this project and generated
Python tooling. Moving source appears safe, but the existing Windows virtual
environment must be recreated and parent Git membership considered. No folder
or unrelated service was moved or modified during this milestone.

## Local ML classification

Offline: `datasets/synthetic_documents.jsonl` → validated group split → training
partition → sklearn Pipeline (shared Unicode/OCR normalization, TF-IDF word
unigrams/bigrams, Logistic Regression) → validation-only abstention selection →
final held-out evaluation → versioned `models/<version>/pipeline.skops` and
metadata → atomic `models/current.json` publication. No training runs in API
startup, upload, extraction or prediction. See [ML details](classification.md).

Runtime: selected document → POST `/api/documents/{id}/classify` → shared document
row `FOR UPDATE NOWAIT` → require completed extraction → return cached result or
load verified local artifact → transform saved text → predict/abstain → commit
classification columns only → display actual result. GET `/{id}/classification`
only reads persisted state. No OCR, upload parsing, or external request occurs in
the classifier. Multiple documents can be classified independently; simultaneous
classification/extraction of the same document returns 409 through PostgreSQL.

`ml/preprocessing.py`, `dataset.py`, `model.py`, and `artifacts.py` separate text
normalization, data validation/splitting, sklearn inference, and trusted local
artifact loading. `services/classifications.py` coordinates transactions;
`schemas/classification.py` defines results; the existing document router exposes
the two endpoints. `frontend/classification.py` renders actual metadata and review
warnings. The history schema adds only category/status, without embedding text.

Migration `0003_document_classification` adds nullable category, candidate,
confidence, status, model version, UTC timestamp, review reason, sanitized error
fields and source-text SHA-256. Existing `status` still describes extraction;
classification status is independently not_classified (null in SQL), classified,
needs_review or failed. An abstention is a valid cached result with category
unknown, not an operational failure. Blank/insufficient text has no confidence.

Normal POST requests reuse the stored version/policy until explicit
`reprocess=true`; model replacement does not silently reclassify history. Cache
validity checks the saved text digest. Failed reclassification rolls back every
previous result field and returns sanitized attempt metadata. Initial operational
failures are persisted for diagnosis/retry. DB failures roll back and use the
existing safe 503 handler. A successful extraction that actually changes text
clears classification metadata in the same transaction; identical or failed
extraction leaves it intact. Original extracted text and files are never changed
by classification. All success responses are prepared before commit.

The artifact loader confines paths to the configured trusted local directory,
checks SHA-256 for model/metadata, checks preprocessing and dependency versions,
and uses skops with only the project's normalization function explicitly trusted.
It rejects other unknown types rather than automatically trusting serialized
contents. Verified deserialization is cached by content (two models maximum).
Local manifests provide integrity, not authenticity against a writer who controls
the whole model directory. Model files cannot be supplied through document APIs.

Classification itself performs no entity extraction, LLM, model download, workflow, or
background work. Docker remains optional; actual verification uses native
PostgreSQL 17 on localhost:55432.

## Structured information extraction

The independent fields stage is selected document → POST /{id}/extract-fields →
same PostgreSQL NOWAIT row lock → validate saved text/classification fingerprints
→ valid cached result or category-aware rules → Pydantic validation → JSONB
payload/metadata commit → Streamlit field/evidence table and JSON download.
GET /{id}/fields performs stored retrieval with dependency checks only. No OCR,
classifier/model loading or training is invoked by this stage.

`schemas/fields.py` defines optional invoice, contract, certificate and form
fields and common evidence/review/response contracts. `services/field_extraction.py`
uses bilingual label matching, bounded context phrases and conservative heading
fallbacks. `field_normalization.py` parses dates and Decimal money without guessing
locale or OCR digits. This is rule-based information extraction; the existing
classification component remains the trained ML system. No spaCy/LLM dependency
was added. `structured_fields.py` handles transactions, caching, safe errors and
reprocessing; `field_state.py` centralizes dependency hashing/invalidation.

Migration 0004 adds independent fields_* columns to Document: status/category,
validated payload JSONB, UTC timestamp, version, duration, source-text digest,
classification fingerprint and sanitized error metadata. The payload contains
domain data, exact saved-text evidence with real character spans, missing fields,
review issues and review_required. Existing text, classification and source files
are retained. The isolated SQLite tests use SQLAlchemy's JSON variant.

Changing successful OCR text clears both dependent stages. A meaningful changed
classification (category/status/version/source/confidence/reason) clears fields;
timestamp-only changes or identical decisions retain them. Failed reprocessing
of any stage preserves current valid dependencies. GET/cache additionally rejects
stale fingerprints, including externally edited rows. Cached unsupported/review
results are explicit decisions, not fabricated successful schemas. Operational
failures are separate and sanitized; previous valid payloads survive failed
reprocessing. Processing attempt history remains outside the field stage;
human review generations and audit events are described below.

`frontend/fields.py` adds the Extract Information controls, read-only tables,
evidence snippets, Not found values, review warnings, version/date/duration and
JSON download. It keeps existing OCR/classification panels and raw text visible.
The evaluation and live verification scripts run separately from API processing.
See [information-extraction.md](information-extraction.md) for schemas, rules,
metrics, limitations and exact commands; the implementation plan preceded code.

## Human reviews and exports

Migration 0005 adds DocumentReview and ReviewEvent without altering Document's
machine fields. A review generation stores immutable machine JSONB and its source
fingerprint, separate human field decisions, a document-wide revision, workflow
status and UTC timestamps. Unique generation/positive revision/status constraints,
RESTRICT foreign keys and document/revision indexes support consistency. Audit
events append previous/new field state or workflow actions in the same transaction.
There is no audit mutation/deletion API or fabricated reviewer identity.

GET /review is read-only and returns virtual pending_review/revision 0 until an
explicit draft save. reviews.py locks the Document row, checks expected_revision,
validates corrections, appends events, prepares the response and commits. The
first save must also supply the source fingerprint the reviewer saw; this closes
the revision-0 race. Read/export operations share-lock the row for consistent
source/review data. Existing processing writes use the same row lock. Errors
roll back both human state and audit writes; active/stale conflicts return 409.

The source hash includes exact field generation/version/payload/evidence and
text/classification dependencies. Changed source makes an old review stale
dynamically without deleting it. Old corrections are not overlaid on current
machine values. Explicit reset starts a new generation and retains the old review
and events. Failed reprocessing preserves current valid approvals. Confirmed null
or cleared optional fields are resolved; unresolved/unreviewed fields block
explicit approval. Approved reviews must be explicitly reopened for changes.

schemas/review.py provides strict request/result types; review_validation.py
reuses conservative date/Decimal normalization with category, type and size
checks. routes/reviews.py exposes read/draft/approve/reopen/history and exports.
exports.py builds documind.export.v1 with machine, reviewed and effective fields,
provenance, stale/status and version metadata. Default exports label drafts;
approved=true requires current human approval. CSV is UTF-8, fixed-order, quoted,
formula-prefix protected and uses exact text for monetary cells. JSON retains
null/nested types and is the canonical lossless format.

frontend/review.py uses explicit forms and revision-scoped widget state; opening
or rerunning never persists confirmation. Save draft, approve and reopen are
separate actions. History exposes retained generations. Download widgets use
actual backend bytes and refresh backend state before rendering. Original OCR,
machine fields and classification remain visible. See [human-review.md](human-review.md)
for API contracts, validation, storage/export semantics and security limitations.

## Durable local orchestration (Milestone 7)

Streamlit's optional automatic mode queues through a separate authenticated
automation router; Manual remains the default. The browser does not wait for
processing. n8n polls metadata using its own Header Auth credential and calls
FastAPI stage endpoints. OCR, the published sklearn model, field rules and human
review remain existing, separate Python services. No training runs in the worker.

Migration 0006 adds AutomationJob and AutomationEvent with RESTRICT foreign keys,
a unique document/generation key, status/attempt constraints, JSONB checkpoints
and due-job/history indexes. The source signature tracks only machine generation
state, never human edits. Queue/claim/stage operations lock Document then Job in
a consistent order. NOWAIT rejects concurrent writers, random hashed leases
reject stale workers, and expired processing becomes pollable. Three attempts
and bounded backoff prevent indefinite automatic retry. Duplicate queue calls
reuse the active or matching completed generation.

The existing service coordinators commit/rollback internally. A small Session
adapter scopes those calls to a savepoint; the real outer Session atomically
commits the machine write and job checkpoint. Cached service rollback releases
only its empty savepoint. PostgreSQL tests verify this transaction boundary,
including failure of the final commit. Stages resume from checkpoints/caches;
source changes outside a job fail safely. No automation path calls human review,
approval or export services. Unknown categories bypass structured extraction.

The entire automation router requires a dedicated strong constant-time-checked
header token. Unconfigured auth fails closed. Responses/history contain only
metadata and fixed errors; n8n never receives OCR text or human corrections.
n8n's private credential store encrypts the token, while workflow exports retain
only credential references. This is narrow worker authentication, not application-wide
user authentication. Native API/UI/n8n bind loopback; no public tunnel is used.
See [automation.md](automation.md) for nodes, statuses, failure handling and commands.

## Final workspace and local supervision (Milestone 8)

The UI composes the existing controls into seven native Streamlit tabs. A
persistent selected_document_id is separate from the library picker widget:
upload/navigation/remounted widgets cannot silently switch analysis to a prior
document. Technical metadata/JSON is optional; primary views use readable
metrics, charts, stage states, comparison tables, evidence and provenance labels.
No view opening, tab switch or refresh creates a human decision.

GET /api/workspace/summary and /api/workspace/documents are read-only document
projections under the existing trusted-local application boundary. Ordinary
filename/category/OCR filters run in SQL before bounded pagination. Exact review
filters and summary review counts stream batches of 25 through the existing
machine_source fingerprint logic. Stale stored approvals are never counted as
current approvals. This avoids a schema change or inaccurate cached review state,
at the cost of linear review-filter scan time; it is not a large-scale indexed
status projection. No all-document list is sent to or accumulated in Streamlit.

GET /api/automation/summary, /jobs and /document-statuses remain behind the
existing dedicated token. The last endpoint accepts at most 100 UUIDs and fetches
latest job statuses for one bounded library page in a single request, avoiding
one HTTP call per table row. Global job lists retain backend pagination and
never return full OCR text, credentials or human values.

GET /api/documents/{id}/preview resolves only a saved UUID and uses existing safe
source-path checks. PNG/JPEG input is bounded by 10 MB and configured pixel limits,
re-encoded into a maximum 1100×800 PNG thumbnail with no-store/nosniff headers.
PDFs get an explicit unavailable response and text/evidence fallback; no arbitrary
filesystem path, active PDF embed, deletion or new original-file mutation exists.

scripts/start_documind.ps1 delegates to a small Python supervisor. It validates
the preserved local configuration, starts only the known existing cluster when
needed, applies Alembic and supervises its own API/UI/n8n children. Existing
unidentified listeners are left alone. Node must be explicit/on PATH, with a
warning for the current temporary Codex runtime. n8n setup/import is separate
and never automatic during ordinary startup. See operations.md for scope,
readiness, error behavior, cleanup ownership, backup and security limits.
