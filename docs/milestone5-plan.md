# Milestone 5 implementation plan

Architecture reviewed: existing document metadata, OCR coordinator and limits,
classification pipeline/artifact loader, APIs, additive Alembic migrations,
Streamlit panels, PostgreSQL test schemas and regression tests. The configured
native PostgreSQL cluster on 127.0.0.1:55432 is running. The previous classifier
and its dataset/model will be preserved.

Planned integration, recorded before implementation:

1. Add optional Pydantic field schemas for invoice, contract, certificate and form.
   Return separate structured-processing metadata, genuine saved-text evidence,
   missing fields and explicit review issues. Other is unsupported; unknown or
   needs_review classification never selects a specialized extractor.
2. Add a small local, category-aware rule pipeline: bilingual label/value matching,
   conservative title/context patterns, precise Decimal money and unambiguous
   date parsing. This stage is rule-based; the existing classifier is ML. No new
   trained NER model is justified without evidence of benefit on this small task.
3. Add nullable fields_* metadata and JSONB payload to documents with migration
   0004. Reuse PostgreSQL NOWAIT row locks and prepare responses before commit.
   Cache valid results, preserve prior successful payloads on failed reprocessing,
   and invalidate dependent fields after successful text/classification changes.
   Source fingerprints also prevent stale reads. No OCR or model training/loading
   occurs in field extraction.
4. Add POST /{id}/extract-fields and GET /{id}/fields to the existing router.
   Add a Streamlit table, evidence, missing/review warnings, re-extract and JSON
   download panel. Existing raw text remains accessible in the OCR panel.
5. Author separate synthetic development and frozen final evaluation fixtures,
   with explicit null ground truth and difficult bilingual/ambiguous examples.
   Report field precision/recall/F1, exact matches, absent-field accuracy, timings
   and per-category errors. Do not alter the classification dataset/test split.
6. Add engine, schemas, normalization, API, transactional failure/invalidation,
   native PostgreSQL/concurrency and UI tests. Verify live HTTP OCR -> ML ->
   fields -> SQL -> Streamlit for invoice PNG/PDF, certificate, contract, form
   and an incomplete case. Restart the API and check original records/files.
7. Run regression, evaluation, PostgreSQL, Ruff, pip and Alembic checks; document
   actual results and limitations. No correction persistence or n8n workflow.
