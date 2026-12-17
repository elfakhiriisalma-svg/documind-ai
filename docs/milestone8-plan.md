# Milestone 8 implementation plan

Inspected routes/models/migrations, all frontend components, OCR/classifier/field
and review/export/automation coordinators, training/artifact validation, scripts,
tests, configuration and existing measured reports. A private AST/content
inventory records every Python module. The actual native PostgreSQL configuration
and current counts are queried before changes; data/milestone8-before.json guards
all existing rows, files, published models/datasets and workflow export bytes.

High-impact gaps: one long page with raw metadata as the primary view; no global
dashboard, database-side filename/category/OCR filtering or global job monitor;
no original preview; manual startup depends on a Node runtime often supplied by
Codex; final delivery/report/demo material is missing. Existing service errors,
review concurrency, exports, workflow leases and caching are already tested.

1. Add read-only workspace summary/library queries. Push filename/category/OCR
   filters into SQL and paginate on the backend. Compute exact review currentness
   with existing review logic, never infer approval from upload/job status. For
   review filters/summary stream bounded batches instead of loading all documents
   into a list. Document the scan cost of exact review fingerprints. No migration.
2. Add authenticated global job pagination/counts; preserve existing endpoints,
   token checks, source signatures and worker rules. Never expose automation
   details through unauthenticated workspace queries.
3. Reorganize existing UI components into seven native tabs. Keep stable controls,
   bounded library pagination and explicit review/processing actions. Add real
   metrics/charts, readable details/pipeline, review comparison/provenance, clear
   export labels and a global monitor. Technical JSON remains optional only.
4. Add UUID-only, bounded, re-encoded image thumbnail preview using the existing
   safe source-path checks. No arbitrary paths, file deletion or active PDF
   embedding. PDFs get a truthful text/evidence fallback. Test resource limits.
5. Provide a supervised Windows startup helper with explicit Node/pg_ctl options,
   readiness/error checks and ownership-scoped cleanup. Never kill/reconfigure
   existing listeners, overwrite .env, initialize a cluster, auto-import/reset
   n8n or silently depend on a temporary Codex runtime. Keep manual commands.
6. Reuse established OCR/ML/field datasets and evaluation code. Evaluate the
   unchanged published classifier without training or threshold tuning. Write
   new final reports, preserving established held-out sets and earlier reports.
7. Preserve all 383 test cases; add meaningful workspace/filter/preview/monitor/UI
   and startup regression checks. Run full/native/OCR/ML/review/automation checks,
   real n8n, actual browser manual journey if available, restart/preservation,
   lint/format/pip/Alembic. Distinguish AppTest from browser interaction.
8. Produce FINAL_PROJECT_REPORT.md (20 requested sections), 12-slide outline with
   speaker notes, timed DEMO_GUIDE.md, updated README/architecture/automation/
   verification and measured JSON evidence. Document local-only security,
   synthetic metrics, uncalibrated confidence, npm deprecation and backup/retention.

No architecture rebuild, paid APIs, LLM, new authentication subsystem, model
retraining, schema/data reset, public bindings, staging or commits.
