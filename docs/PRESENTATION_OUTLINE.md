> **Phase 2 update — 29 November 2026:** Current startup uses the Python queue
> worker, without Node/n8n. The legacy runtime is retained offline because its
> dependency audit remains affected. Present the measured synthetic/external
> results and limitations in [BENCHMARK_REPORT.md](../BENCHMARK_REPORT.md), not
> historical synthetic scores as real-world accuracy. Updated diagrams and real
> screenshots are in [README.md](../README.md). Historical milestone content below
> remains evidence of the original delivery; current commands take precedence.

# DocuMind AI — 12-slide engineering presentation

Use this outline to author slides; no slide deck or invented screenshot is claimed.
Suggested talk: 10–12 minutes, followed by the separate 5–7 minute live demo.

## 1. Title and project identity (30 seconds)

DocuMind AI — Intelligent Document Processing Platform. Academic AI & Data
Science engineering project. Show the actual dashboard screenshot from
screenshots/dashboard.jpg if present; do not substitute a fabricated UI.

Speaker notes: “The project converts local documents into information that a
person can verify. I built the complete flow and deliberately kept machine and
human decisions separate.” Add your real name/institution yourself.

## 2. Problem and motivation (45 seconds)

Digital PDFs, scans and mixed pages; slow manual entry; the cost of incorrect
dates/amounts; why unsupported automation must expose uncertainty.

Speaker notes: Explain that readable text is only the first step. Classification,
field evidence, correction history and dependable processing are distinct needs.
Avoid unsupported claims about business savings or industrial deployment.

## 3. Objectives and delivered scope (45 seconds)

Upload → text → category → structured fields → human review → export.
Optional durable n8n processing. Local execution without paid AI APIs.

Speaker notes: Name the five classifier categories and unknown abstention. Explain
that specialized fields support four categories; other/unknown do not get invented
schemas. State that this is an academic prototype, not production-secure software.

## 4. Global architecture (60 seconds)

Use the actual Mermaid architecture in FINAL_PROJECT_REPORT.md: Streamlit →
FastAPI → PostgreSQL/upload storage, with separate OCR, ML, fields and review;
n8n uses authenticated stage APIs and its own private credential store.

Speaker notes: “Training is offline. Upload never trains a model. n8n orchestrates
Python services rather than replacing them. The database persists each stage.”

## 5. Technology and database decisions (50 seconds)

FastAPI, Streamlit, PostgreSQL/SQLAlchemy/Alembic, PyMuPDF/Tesseract/Pillow,
sklearn/skops, n8n, pytest/Ruff. Show the six-table responsibility map:
Document, DocumentReview, ReviewEvent, AutomationJob, AutomationEvent and Alembic
version metadata. Model class names map to five application tables plus Alembic.

Speaker notes: Explain why human decisions are not written back into OCR or
machine field columns. Mention JSONB for structured payloads, row locks/revisions
for conflicts and migrations for preserving old records.

## 6. OCR pipeline (60 seconds)

Prefer meaningful digital text per PDF page; render/OCR scanned pages; combine
mixed documents. Limits, English Tesseract language data and cached text.
Show actual normalized/raw CER and duration table from final-evaluation.json.

Speaker notes: Define CER and explain whitespace normalization. Clean synthetic
zero normalized CER is not evidence of real-world perfect OCR. Digital extraction
is reported separately from Tesseract recognition. No handwriting claim is made.

## 7. Supervised ML classification (70 seconds)

TF-IDF → Logistic Regression; 120 synthetic EN/FR documents, balanced five classes;
80/20/20 group split. Raw test 20/20; baseline 20%; 95% accepted coverage.
Show the measured confusion matrix and one actual abstention reason.

Speaker notes: Explain term weighting and learned class weights. Probability is
uncalibrated. The final test was not used to select a new threshold. Seven of
eight fixed unknown probes abstain; one is accepted as other. Do not turn this
small synthetic result into a claim of general accuracy.

## 8. Structured extraction and evidence (60 seconds)

Invoice/contract/certificate/form rules; conservative dates/Decimal amounts;
exact snippets/character offsets; nulls and ambiguity warnings.
Synthetic precision 100%, recall 91.01%, F1 95.29%, slot match 92.86%.

Speaker notes: Explain the eight missed values and why leaving a value missing
can be safer than guessing. There is no fabricated field-confidence percentage
or claim of PDF page-level evidence mapping.

## 9. Human-in-the-loop review and export (60 seconds)

Compare machine/evidence/human value; confirm/correct/clear/unresolved; save draft;
explicit approval/reopen; source generations and audit. JSON/CSV provenance.

Speaker notes: “Approval applies to a saved current draft. Stale source and
concurrent edits are rejected. Machine values stay unchanged. Reviewer identity
is not authenticated in this prototype.” Show only a real synthetic review image.

## 10. Durable n8n automation (60 seconds)

Schedule → pending metadata → claim → OCR → ML → supported fields → human review.
PostgreSQL queue, idempotency, per-attempt lease, three attempts and checkpoints.
Use the actual Mermaid workflow from the final report and real execution IDs
listed in the final verification evidence.

Speaker notes: Show that jobs survive a stopped browser/worker. Explain the
missing-model recovery without repeating OCR. Distinguish n8n execution success
from a business outcome such as needs_review or retry_pending. Never imply that
the workflow approves, exports or transmits documents.

## 11. Testing, reliability and UX (60 seconds)

Present the final actually measured full-suite count from verification.md, not
an estimated number. Separate unit tests, native PostgreSQL, real OCR, AppTest,
actual browser testing, startup/restart and real n8n. Dashboard metrics come from
real rows; library filters/pagination run on the backend.

Speaker notes: Explain preservation hashes and the difference between fault
injection and physically reproducing every outage. Final verification passed
405 tests with no skips, including 14 native PostgreSQL cases and 6 real OCR
integration cases. Real n8n executions 21, 26 and 33 demonstrate the normal and
checkpoint-recovery paths. Mention cold-start preparation.

## 12. Conclusion and future work (40 seconds)

Complete local engineering flow, traceable evidence and explicit human control.
Future: real annotated datasets, confidence calibration, robust layouts/languages,
authenticated roles, maintained deployment, tested backups and monitoring.

Speaker notes: “The project is ready to demonstrate the verified academic flow
when its local services are prepared. It is not production-ready. My strongest
result is a complete tested system with clearly documented limits.” Transition
to the live demo; do not claim features that are only future work.
