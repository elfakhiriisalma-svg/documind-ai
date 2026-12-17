> **Phase 2 update — 29 November 2026:** Current startup uses the Python queue
> worker, without Node/n8n. The legacy runtime is retained offline because its
> dependency audit remains affected. Present the measured synthetic/external
> results and limitations in [BENCHMARK_REPORT.md](../BENCHMARK_REPORT.md), not
> historical synthetic scores as real-world accuracy. Updated diagrams and real
> screenshots are in [README.md](../README.md). Historical milestone content below
> remains evidence of the original delivery; current commands take precedence.

# DocuMind AI — 5–7 minute live demonstration

Use only clearly fictional documents. Never replace a failed stage with fabricated
results. Prewarm services before the timed demonstration; native n8n can start
slowly. Follow operations.md for the helper/manual startup commands.

## Preparation checklist

- Keep private .env, uploads, PostgreSQL cluster, model artifacts and n8n store.
- Make a private database/files backup using the documented backup procedure.
- Confirm PostgreSQL 127.0.0.1:55432, API :8000, Streamlit :8501 and n8n :5678.
- Wait for n8n /healthz/readiness, verify the published DocuMind workflow and its
  Header Auth credential; never display credential values during the talk.
- Run the final tests/evaluation before the presentation and retain their reports.
- Use data/milestone8-demo/m8-demo-invoice.png if already generated, or generate
  an equivalent synthetic invoice with readable English text. Label it fictional.
- Have a known certificate and an unknown/unsupported sample available as extras.
- Keep the actual n8n Executions view open if authenticated locally; otherwise
  show the retained real execution evidence file and clearly identify its date.
- Confirm the upload mode; Manual is the safe default. Do not queue existing
  user documents accidentally. Use a newly uploaded demo file for corrections.
- Close personal documents/other sensitive tabs before screen sharing.

## Timed scenario

### 0:00–0:40 — Dashboard

Show actual uploaded/text-extracted/waiting/current-approved totals and charts.
Explain that OCR, classification, human review and automation states are separate.
API liveness is not a claim that n8n is connected. Numbers will change as real
demo records are added; do not narrate a memorized fixed count.

### 0:40–1:20 — Upload and queue

In Upload Documents choose Automatic Processing and upload the synthetic PNG.
Show the actual upload acknowledgement. It proves storage, not processing.
Use Open document analysis or select the new document in Document Library.
In Automation Monitor refresh the selected document's status/history.

Expected visible state: pending or processing while the worker acts. If n8n is
stopped, the job stays pending. Do not claim completion before backend confirmation.

### 1:20–2:00 — Real n8n execution

Open the actual local Executions view. Select the new scheduled run and point
out polling, claim, extraction, classification, field branch and completion.
Confirm the document/job ID and actual terminal business status in Streamlit.
If execution access is unavailable, say so and use the previously measured
execution report as dated evidence, not a claim that this new job ran.

### 2:00–3:00 — Document Analysis

Open Document Analysis. Show the real saved pipeline, optional image thumbnail,
OCR text, model category/probability estimate/version and extracted field table.
Open exact field evidence. Explain that the confidence is uncalibrated and that
field rules do not invent their own probability score. For a PDF, use the clean
text/evidence fallback instead of promising an embedded preview.

### 3:00–4:30 — Human review

Open Human Review for this new demo document. Compare machine value, evidence and
review state. The prepared example's machine total is 2400 MAD. For demonstration,
deliberately correct it to 2450.00 and explain that this is a **fictional human
correction**, not evidence that OCR recognized 2450.00. Add a note if useful.
Confirm other fields or explicitly clear/mark unresolved as appropriate.

Save review draft. Show that machine total remains 2400 and reviewed total is
2450.00. Approval remains blocked if any field is unresolved/unreviewed. Resolve
those decisions, save, then click Approve saved review explicitly. Do not describe
this as an authenticated identity or an automatic n8n approval.

### 4:30–5:20 — Export and audit

Leave Require approved export selected, click Prepare JSON and CSV exports and
download actual backend output. Show the reviewed provenance and precise amount.
Load Review history to show saved revisions, correction and approval events.
The machine values and original file remain unchanged. Reopening is a separate
explicit action; do not reprocess the source unless demonstrating stale review.

### 5:20–6:30 — Limits and optional extra case

Show a certificate if time permits, or an unknown case with needs_review/no
specialized fields. Explain other versus unknown and that CVs are not a supported
specialized schema. State the actual small synthetic metrics and show the final
test/evaluation report. Mention the real checkpoint recovery evidence and local
security/deployment limitations. Finish within seven minutes.

## Fallback when n8n is unavailable

State the actual problem. A queued job is durable, but do not process its source
manually while the worker may return: that changes its source generation. For a
manual fallback, upload a **separate** synthetic file in Manual mode. Use Extract
Text → Classify Document → Extract Information, then the same review/export
steps. No Node runtime is needed for that mode. Leave the automatic job for later
recovery; if its source was changed, follow the safe requeue/error guidance.

## Failure handling during the talk

- Database unavailable: show a clear error and check the configured cluster;
  never initialize/reset data or change credentials live.
- OCR/model unavailable: explain which dependency is missing. Use a previously
  saved result only if you explicitly label it as prior persisted evidence.
- Unknown/ambiguous: valid review outcomes; show null/warnings instead of guessing.
- Conflict/stale review: refresh and inspect the source; do not overwrite another
  revision or silently apply an old approval.
- Export failure: fix the current approval/source state and retry; no fake download.
- Slow n8n: wait outside the timed segment or use the clearly labelled manual
  fallback. There is no real-time processing-duration promise.

Actual screenshot and browser/AppTest/n8n verification modalities are recorded
separately in verification.md. Do not present screenshots as a live execution.
