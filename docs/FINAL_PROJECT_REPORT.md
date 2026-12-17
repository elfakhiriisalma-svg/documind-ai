> **Phase 2 update — 29 November 2026:** Current startup uses the Python queue
> worker, without Node/n8n. The legacy runtime is retained offline because its
> dependency audit remains affected. Present the measured synthetic/external
> results and limitations in [BENCHMARK_REPORT.md](../BENCHMARK_REPORT.md), not
> historical synthetic scores as real-world accuracy. Updated diagrams and real
> screenshots are in [README.md](../README.md). Historical milestone content below
> remains evidence of the original delivery; current commands take precedence.

# DocuMind AI — Intelligent Document Processing Platform

## 1. Introduction

DocuMind AI is a locally tested academic engineering application for converting
PDFs and scanned images into inspectable, structured information. It combines
real OCR, a supervised text classifier, explainable field rules, human review
and durable workflow orchestration. Its central design principle is traceability:
original files, machine outputs, human corrections and automation state are
separate. This is a demonstrable prototype, not a production deployment.

## 2. Problem statement

Documents arrive as digital PDFs, image-only scans and mixed files. Re-entering
their contents is slow, while unchecked automated extraction can silently create
incorrect dates, parties or amounts. A useful system must expose evidence and
uncertainty, retain successful results, and require explicit human decisions.

## 3. Objectives

Accept supported documents, persist them safely, extract text locally, predict
a document category, extract category-specific fields with evidence, support
correction/approval/export, and coordinate those stages without losing queued
work when a browser or automation worker stops. The final milestone adds a
coherent interface, reproducible local startup and measured delivery evidence.

## 4. Functional requirements

- Upload one validated PDF/PNG/JPEG, maximum 10 MB, using UUID storage.
- Browse/filter a paginated library and inspect real dashboard totals.
- Extract digital PDF text or recognize scanned pages/images with Tesseract.
- Classify invoice, contract, certificate, form or other, with unknown abstention.
- Extract supported structured fields, exact source evidence and review issues.
- Save separate human decisions, resolve fields, approve/reopen and inspect audit.
- Export actual backend JSON/CSV with machine/draft/approved provenance.
- Explicitly queue, monitor and retry bounded authenticated automation jobs.

Document deletion, generative AI and external document transmission are not
implemented. Unknown/other categories receive no invented specialized fields.

## 5. Nonfunctional requirements

Maintain understandable modular Python, preserve records/files/history, bound
file/pixel/page/time resources, sanitize operational errors, avoid duplicate
jobs, retain successful cached results, and make tests reproducible. Services
are restricted to trusted loopback access. Synthetic metrics and uncalibrated
probabilities must be labelled honestly. No paid API or GPU is required.

## 6. Technology stack

| Layer | Implementation |
|---|---|
| API / validation | Python, FastAPI, Pydantic, httpx |
| Interface | Streamlit native tabs, metrics, charts, forms and tables |
| Persistence | PostgreSQL 17.9, SQLAlchemy, psycopg, Alembic |
| Text extraction | PyMuPDF, Pillow, pytesseract, native Tesseract 5.4 / English |
| Classification | scikit-learn Pipeline: TF-IDF + Logistic Regression |
| Model artifacts | Locally produced skops with integrity/type/version checks |
| Fields | Conservative English/French rules and Decimal/date normalization |
| Orchestration | Local n8n 2.45.7, Node 24.22.1, authenticated REST requests |
| QA | pytest, native PostgreSQL tests, real OCR, AppTest, browser, Ruff, pip check |

Docker configuration exists but Docker is unavailable on this Windows checkout.
Native npm n8n is a deprecated 2.x academic fallback. No LLM is used.

## 7. Complete architecture

```mermaid
flowchart LR
  U[Browser] --> S[Streamlit workspace]
  S -->|HTTP: explicit operations| A[FastAPI]
  A --> F[Validated UUID upload storage]
  A --> P[(PostgreSQL)]
  A --> O[PyMuPDF / Tesseract]
  A --> M[Published TF-IDF / Logistic Regression]
  A --> E[Field rules and source evidence]
  A --> H[Human review / revision checks]
  H --> X[Backend JSON / CSV]
  N[n8n schedule / HTTP / conditions / loop] -->|Scoped token / leased jobs| A
  N --> Q[(Private n8n workflow / credential store)]
```

OCR, classification, fields and human decisions remain independently callable
services. n8n coordinates existing Python operations; it does not contain those
algorithms. Manual processing uses the same services. Training is offline and
never runs during upload. Read-only workspace projections and bounded thumbnail
previews add no new persistence model or migration.

## 8. Database design

Document stores UUID/file metadata and separate extraction/classification/field
columns. Structured payloads use JSONB. DocumentReview stores immutable machine
snapshots, source fingerprints, human decisions, generations and revisions.
ReviewEvent appends previous/new decisions or workflow actions. AutomationJob
stores source generations, checkpoints, attempts, hashed leases and timestamps;
AutomationEvent stores sanitized status/attempt/step codes, never OCR text.

Six Alembic migrations preserve prior records; M8 needs no schema change. Foreign
keys restrict unsafe deletion, generation uniqueness supports idempotency, and
row locks plus optimistic revisions protect concurrent writers. A stale source
does not overwrite or silently apply old corrections. Current approval totals
use the existing exact fingerprint logic, not a stored approximation.

## 9. OCR methodology

Digital pages use PyMuPDF text extraction. Pages without usable digital text are
rendered and recognized with the real configured Tesseract executable. Mixed
PDFs report total and OCR page counts. Image preprocessing handles EXIF orientation
and conservative grayscale conversion. Numbers, names, dates and French accents
are retained in saved text. Configurable file/page/pixel/output/deadline limits
bound processing. A failed reprocessing attempt retains previous valid outputs.

Final OCR evaluation generates new copies of known synthetic fixtures in an
ignored directory. Original verification documents remain unchanged. Both raw
CER and whitespace-normalized CER are reported with durations and page counts.
Character error rate is Levenshtein edits divided by reference characters; it
is sensitive to normalization and must not be presented without that definition.
See final-evaluation.json for actual values and the digital/scanned distinction.

## 10. ML classification methodology

TF-IDF weights document terms by their within-document frequency and rarity
across training documents. Logistic Regression learns class weights over those
features and provides probability estimates. The sklearn Pipeline keeps
normalization/vectorization/prediction consistent. This is supervised learning,
not keyword-only if/else category selection. Logistic Regression was chosen for
local speed, understandable behavior and probability support without paid APIs.

A most-frequent DummyClassifier is the trivial baseline. The fixed validation
policy considers probability, margin, vocabulary familiarity and sufficient
text. Probabilities are uncalibrated; they are not guarantees or complete
out-of-distribution detection. The published model was evaluated without
retraining or selecting a new threshold in M8.

## 11. Dataset description

The classification dataset is explicitly authored **synthetic** fictional
English/French content: 120 examples, 24 per category, 12 template families per
category with two language examples each. Seed 42 assigns entire template groups
to 80 training, 20 validation and 20 test documents. Each test category has four
examples. Group membership is disjoint across partitions; near-duplicate template
leakage is reduced, but a shared author/vocabulary and small test set remain.

Field evaluation uses separate established development and final synthetic
sets. The final set contains 20 documents: four each invoice/contract/certificate/
form plus two other and two unknown, with 16 supported-schema documents and 112
top-level field slots. Neither final dataset was modified or tuned against in
M8. No real personally identifiable documents are needed for demonstration.

## 12. Model training and evaluation

The dedicated training script validates IDs/text/labels, splits groups, fits the
pipeline, selects abstention on validation data, evaluates once against test
data and publishes a trusted versioned artifact/report. M8 loads that existing
artifact and repeats evaluation for delivery reproducibility.

Measured final raw test accuracy, macro precision, recall and F1 are **100% on
20 synthetic test examples**, compared with **20% baseline accuracy**. The
application accepts **19/20 (95% coverage)**; all 19 accepted predictions are
correct on this benchmark. Those statements describe different denominators.
Seven of eight fixed unknown challenges abstain; one French out-of-domain text
is accepted as other, demonstrating a concrete detection limitation.

Confusion matrix: rows=true labels, columns=raw predictions:

| True / predicted | Invoice | Contract | Certificate | Form | Other |
|---|---:|---:|---:|---:|---:|
| Invoice | 4 | 0 | 0 | 0 | 0 |
| Contract | 0 | 4 | 0 | 0 | 0 |
| Certificate | 0 | 0 | 4 | 0 | 0 |
| Form | 0 | 0 | 0 | 4 | 0 |
| Other | 0 | 0 | 0 | 0 | 4 |

Precision measures correctness among predicted labels; recall measures recovery
of true labels; F1 combines precision/recall; macro averages weight every category
equally. Coverage measures accepted predictions after abstention. This small
synthetic result is not evidence of general real-world accuracy.

## 13. Structured field extraction

Existing explainable rules support invoice, contract, certificate and form schemas.
They consume saved text/classification without repeating OCR. Evidence includes
exact snippets and character offsets, not fabricated PDF page locations. Dates
use conservative unambiguous normalization, monetary amounts retain Decimal
precision, and conflicting/missing values become null with review issues.

Final exact field precision is **100%**, recall **91.01%**, F1 **95.29%** and
exact slot match **92.86% (104/112)**. There are 81 true positives, 0 false
positives, 8 false negatives and 23 true absent slots. True absent slots do not
inflate precision/recall. Invoice has no missed field in four cases; contracts
miss three values, certificates three and forms two. List/dictionary fields use
strict whole-field comparison. These are synthetic schema benchmarks, not
real-world extraction confidence estimates.

## 14. Human review and audit

The UI compares machine value, exact evidence, review value and field state.
Users explicitly confirm, correct, clear or mark unresolved, then save a draft.
Approval applies only to that saved draft; unresolved/unreviewed fields and stale
sources block approval. Reopening and source-generation reset retain old history.
JSON/CSV exports distinguish machine-generated, draft and current approved
values. Stale corrections are not overlaid on current machine results. User
identity attribution is intentionally absent until a separate auth system exists.

## 15. n8n automation

```mermaid
flowchart TD
  U[Explicit automatic upload or queue] --> J[(PostgreSQL job)]
  S[Schedule: 5-second polls] --> L[Metadata / loop / atomic claim]
  J --> L
  L --> O[Existing OCR endpoint]
  O --> C[Existing ML endpoint]
  C --> D{Supported category?}
  D -->|yes| F[Existing field endpoint]
  D -->|no| N[needs_review; no fields]
  F --> R[ready_for_review or needs_review]
  N --> H[Explicit human review]
  R --> H
  O -. operational failure .-> B[Bounded retry / durable checkpoint]
  C -. operational failure .-> B
  F -. operational failure .-> B
  B --> J
```

The default budget is three attempts, 900-second leases and bounded retry backoff.
Document/job row locks and per-attempt token hashes reject simultaneous claims
and stale workers. A savepoint adapter atomically persists machine results and
job checkpoints. Completed stages/caches are reused. Unknown is a business review
outcome, not a system failure. The workflow never approves, corrects or exports.
Actual execution evidence is retained in the local n8n store and verification JSON.

## 16. Security and reliability

Local-only binds, upload validation, safe path resolution, bounded re-encoded
image previews, scoped constant-time automation auth, trusted artifact loading,
sanitized errors, CSV formula protection and source-safe review are implemented.
General end-user auth, RBAC, TLS, malware scanning, signed artifacts, encrypted
disaster-recovery backups and formal data retention are not verified features.
An administrator can modify database audit rows directly; they are not a
cryptographically tamper-proof log. See operations.md for backup and deployment
requirements. No public tunnel or external document-sharing workflow is used.

## 17. Experiments and measured results

The final evaluation JSON records real OCR/digital/mixed samples, the unchanged
classifier's held-out predictions, confusion matrix/abstention and field metrics.
Final verification records full pytest/native/OCR/ML/field/review/automation
checks, AppTest, actual browser interaction, startup/restart tests and preservation.
Those modalities are reported separately; AppTest is not described as a manual
browser test. Fresh M8 n8n execution 21 processed the invoice, certificate and
unknown cases; execution 26 recorded the deliberately missing-model path and
execution 33 completed recovery without changing the saved OCR timestamp.
The actual browser journey corrected a fictional total from machine 2400.00 to
human 2450.00, explicitly approved revision 2 and downloaded real JSON/CSV.
All saved stage/review/audit responses matched exactly after restart and reboot.
The final full suite passed 405 tests with no skips, including 14 native database
and 6 real OCR integration cases. Lint/format/pip/schema checks and the complete
Windows startup smoke test passed. Genuine screenshots are retained under
screenshots/; public evidence is in final-verification.json,
final-automation-verification.json and final-browser-verification.json.

The fresh M8 baseline is **24 documents, 5 reviews, 51 review events, 4 automation
jobs and 25 automation events**. Every original row/file/artifact is guarded by
a private snapshot/hash baseline. The final measured totals are **29 documents,
6 reviews, 63 review events, 8 automation jobs and 50 automation events**. All
original rows and all 24 original upload/15 artifact hashes are unchanged, as
are the original n8n workflow definitions and credentials. The five additions
are identified synthetic demonstration/test documents. Resumed verification
added no further production records. Consult verification.md for detailed checks.

## 18. Limitations

Small clean synthetic samples underrepresent poor scans, handwriting, complex
layouts, multilingual OCR, long contracts and unfamiliar document domains. The
classifier can confidently accept an unfamiliar type, and other is distinct from
unknown. No CV schema is promised. Rules miss unlabeled/complex values, evidence
has character rather than page coordinates, and review is essential. Exact review
filtering streams bounded batches but has linear scan cost at larger scale.
Native n8n cold startup is slow and its npm deployment is deprecated. Operational
failure injection and a few real recoveries do not establish production uptime.

## 19. Future improvements

Collect consented real annotations with independent source-held-out evaluation;
expand OCR languages/layout robustness; calibrate confidence and test OOD
detection; improve rules using separately validated cases; add authenticated
reviewer roles; build secure previews/PDF page evidence; adopt maintained managed
deployment, tested backup/retention and operational monitoring. Larger libraries
need measured performance and an indexed transactional status projection.
These are future scoped projects, not claimed completed features.

## 20. Conclusion

DocuMind AI provides a coherent example of local intelligent document processing
with real OCR, supervised classification, evidence-based fields, explicit human
review and durable workflow orchestration. Its value lies in the complete,
inspectable engineering flow and honest evaluation boundaries. The completed
verification includes 405 passing tests, a real browser correction/approval/export
journey, and real n8n invoice/certificate/unknown/restart cases. It is ready for an
academic demonstration after the documented local preparation and service warmup;
production readiness is not claimed. See verification.md for dated evidence.

Implementation/evidence sources: README.md, architecture.md, classification.md,
information-extraction.md, human-review.md, automation.md, operations.md,
final-evaluation.json, verification.md and the corresponding source modules/tests.
