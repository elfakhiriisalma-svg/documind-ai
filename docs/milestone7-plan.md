# Milestone 7 implementation plan

Inspected services/routes, source invalidation, human review/audit, PostgreSQL
models/migrations, frontend, configuration/Compose and existing tests. Docker,
npm and n8n are absent on PATH; bundled Node 24.22.1 is available. Registry n8n
2.45.7 requires Node >=24; current official docs deprecate npm installs from 3.0.
Use a pinned, project-local 2.x installation for academic verification; Docker
Compose remains recommended. No system install/PATH changes or public tunnel.

The native database was restarted without reinitialization. A queried baseline
contains 20 documents, 5 review rows and 51 audit events; all rows/files are
snapshotted privately. Counts will be queried again, not assumed.

1. Add automation_jobs and automation_events, scoped automation-token auth and
   validated local settings. Generate missing secrets privately, preserving all
   existing .env values. Poll metadata only: never OCR text, human values or paths.
2. Queue explicitly; default uploads stay manual. Lock Document for queue/claim/
   steps, compare source-generation signatures and unique idempotency keys.
   Claims get expiring per-attempt leases. Bound attempts/backoff; expired claims
   become claimable, with stale workers denied. Persist checkpoints and history.
3. Invoke existing Python coordinators inside a savepoint adapter so their own
   commit/rollback is scoped, while job/checkpoint and machine result commit
   atomically in the outer transaction. Never force reprocessing: retry completed
   stages/cache results. Do not touch human review/approval/export endpoints.
4. Import a real Schedule Trigger/HTTP/IF/Split Out/Loop workflow. HTTP header
   auth uses n8n credentials, not embedded secrets/environment expressions.
   Business unknown/ambiguous outcomes route to human review without retries or
   invented fields. Network failures report safely; leases recover unreachable
   failure-report calls. Separate native/container API addressing.
5. Add opt-in Automatic Processing upload controls, job metadata/history, refresh
   and bounded manual retry. Browser need not remain open and does not wait.
6. Add security/lifecycle/concurrency/recovery/regression tests and real n8n
   scheduled invoice/certificate/unknown executions. Stop/restart n8n, verify
   durable pending jobs/recovery, inspect execution records and native SQL.
7. Document actual commands, installation limits, node graph, statuses, auth,
   retry guarantees/limitations and verified results. Preserve all original rows,
   files, review history and published ML/rule artifacts. No staging/commits.

Recovery completion: all seven steps completed. The interrupted local npm install
was repaired; its blocked SQLite native hook, runner-secret configuration and
readiness gating were corrected after real startup checks. n8n 2.45.7 executed
invoice/certificate/unknown jobs and an attempt-2 checkpoint recovery. A separate
real editor/API-offline poll check passed. Final full suite: 383 passed, no skips;
all original 20 rows/files, 5 reviews, 51 audit events and engine/model hashes
preserved. See docs/verification.md and the two automation verification JSON files.
