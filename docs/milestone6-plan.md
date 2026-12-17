# Milestone 6 design, recorded before implementation

Reviewed Document, field schemas/normalization, source fingerprints, JSONB
coordinator, classification/OCR invalidation, API/Streamlit panels, Alembic
metadata and test/native PostgreSQL fixtures. Native PostgreSQL is running on
127.0.0.1:55432. Preserve all 13 rows/files and existing machine artifacts.

- Add document_reviews and review_events, without editing machine payloads.
  Each review generation has an immutable machine snapshot and dependency hash,
  separate field states/values, revision, status and UTC timestamps. Old source
  generations remain stored. Events append previous/new field state or workflow
  actions, notes, timestamp, revision and document/review IDs. No fake identity.
- GET is read-only: opening a screen does not begin/confirm a review. PATCH
  explicitly starts/saves a draft, requiring expected_revision. All mutations
  lock the same Document row, then compare revisions. Approved reviews must be
  explicitly reopened before editing. All fields need explicit resolution for
  approval; confirming/clearing absent optional values is allowed. Unresolved
  fields block approval. Money approval requires an explicit currency.
- Reuse domain schemas and conservative date/Decimal normalization with strict
  field names, string/list/object types, lengths and notes. States distinguish
  unreviewed, confirmed machine, corrected, cleared and unresolved values.
- Hash the exact structured result generation, text/classification dependencies,
  payload/evidence and extractor version. Changed sources make review stale
  dynamically; old corrections are never silently transferred. Explicitly start
  a new generation through reopen/reset after re-extraction. Failed reprocessing
  retains a valid review. Historical generations/events remain readable.
- Add review/history/PATCH/approve/reopen and per-document JSON/CSV export routes.
  Default exports use current draft reviewed values when current, otherwise
  current machine values, with explicit provenance/status/stale labels. An
  approved=true request requires a current approved review. JSON includes both
  layers and metadata; CSV has stable effective fields/source columns, precise
  strings, UTF-8 and formula-prefix escaping. No original bytes/private paths.
- Streamlit uses explicit forms for field decisions and draft save, separate
  approval/reopen controls, history, and downloads fetched from actual backend
  bytes. No implicit saves on reruns. Existing panels/downloads stay intact.
- Verify normalization, workflow, append-only application audit, revisions,
  PostgreSQL rollback/concurrency/restart, source changes and exports; run full
  regression and live HTTP/AppTest real OCR/ML/rules/review/export flows on new
  fictional invoice/certificate/contract/form samples. No retraining or n8n.

Implementation review identified a first-save race: revision 0 alone cannot bind
an unopened draft to a particular extraction. GET now also exposes the machine
source fingerprint, required by the first PATCH and sent on every UI save. This
additional guard was verified with a changed source over real HTTP.
