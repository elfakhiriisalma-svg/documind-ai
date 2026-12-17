# Current user-bound automation

For the free local-folder trigger, see [FOLDER_AUTOMATION.md](FOLDER_AUTOMATION.md).

See [SAAS_AUTOMATION.md](SAAS_AUTOMATION.md) for authenticated ingress,
private key provisioning and the three inactive n8n templates. Current default
execution remains the Python worker. Earlier sections below are historical.

---

# Current automation — Python worker (Phase 2)

The default orchestrator is now `scripts/automation_worker.py`. It replaces the
small n8n polling workflow while preserving every backend job/service, queueing
control, PostgreSQL checkpoint and manual human decision. No extra runtime
package, model retraining or workflow engine is required.

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m scripts.local_stack
# Or, with an already running backend:
.\.venv\Scripts\python.exe -m scripts.automation_worker
# One bounded available batch:
.\.venv\Scripts\python.exe -m scripts.automation_worker --once
```

It polls pending metadata, atomically claims a lease, follows saved extract →
classify → fields → complete checkpoints, and stops at ready_for_review or
needs_review. Unknown classification skips specialized fields. Failed calls
retain checkpoints; the backend bounds retries and reclaims expired leases.
A stopped worker leaves jobs durable. It cannot approve/rewrite human reviews.
Requests use the private scoped automation token, loopback only, with HTTP proxy
environment routing disabled. Logs omit capabilities, credentials and OCR text.
Readiness requires a successful authenticated, valid queue response.

Real child-process/HTTP/native OCR/ML/PostgreSQL verification covered invoice,
certificate, unknown, API restart, missing-model failure and worker restart.
The recovered job completed on attempt 2 with the same OCR timestamp. Streamlit
AppTest displayed results, and a real browser subsequently displayed the saved
job status. Existing human reviews/events were unchanged. See
[phase2-worker-verification.json](phase2-worker-verification.json).

## Retained legacy n8n — offline, explicit opt-in

Fresh audit: 166 affected npm package entries for 2.45.7; the separate 2.49.8
lockfile candidate remained affected. These counts include transitive entries,
not unique proven exploits. No force downgrade/override was applied. The default
worker avoids this runtime; the retained packages are still vulnerable.

The existing store, workflow, execution history and encrypted credential are
preserved. Node is unnecessary for normal operation. `--legacy-n8n` / PowerShell
`-LegacyN8n` explicitly select the historical runtime and show a warning; do not
start both orchestrators for verification. Docker n8n also requires the explicit
`legacy-n8n` profile. Any renewed use needs an updated security assessment.
[Security evidence](phase2-security.json), [benchmark report](../BENCHMARK_REPORT.md).

The following sections are historical n8n installation/workflow evidence, not
current default startup instructions. Old execution IDs refer to actual earlier
n8n tests; they are not evidence for the new Python worker.

---

# Milestone 7: local n8n automation

## Current audit update — 29 November 2026

The native n8n durable scheduler was observed replaying old five-second timer
intervals after weeks offline, leaving actual PostgreSQL jobs pending despite
HTTP readiness. The project launcher now uses the supported
`N8N_SCHEDULER_ENABLED=false` setting: the polling timer runs in memory; the
business queue, leases and stage checkpoints remain durable in PostgreSQL.
No workflow definition, credential or old scheduler row was deleted or reset.
Real corrected executions **4112, 4116 and 4117** verify invoice/certificate,
unknown review and missing-model restart recovery. OCR was reused on attempt two.

The dependency audit still finds 166 npm package-level entries, including
critical/high alerts. A separate lockfile-only n8n 2.49.8 candidate still has
146 entries. It was not substituted into the working store/runtime. Keep n8n
optional and local; no production-security claim is made. See ../AUDIT_REPORT.md
and audit-dependency-results.json. The manual CMD launcher requires no n8n.

Historical preservation utilities intentionally pin the old engine source hashes.
For audit verification after the authorized OCR/rules fixes, use the new all-row,
original-file/model/dataset/env/workflow checks rather than rewriting old baselines:

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_preservation
# Stop API/UI/n8n first; this explicitly adds four new fictional documents:
.\.venv\Scripts\python.exe -m scripts.verify_automation --audit-preservation --prefix audit-new-run --output data/audit-new-run
```

Supply a compatible Node 24 on PATH or set DOCUMIND_NODE_EXE explicitly. This
continues to use real n8n and actual preservation assertions, not mocked results.

n8n orchestrates existing Python services. It does not implement OCR, ML, field
rules or human decisions. Queueing is explicit; uploads default to Manual.
Closing Streamlit or stopping n8n does not remove a saved PostgreSQL job.

```mermaid
flowchart TD
  A[Streamlit: explicit automatic upload or Queue] --> B[(PostgreSQL job)]
  S[n8n Schedule: every 5 seconds] --> P[Authenticated metadata polling]
  P --> L[Split jobs / Loop one at a time]
  L --> C[Claim: row lock and per-attempt lease]
  C --> E[FastAPI: existing extraction / cached checkpoint]
  E --> M[FastAPI: existing local classifier]
  M --> I{Supported category?}
  I -->|yes| F[FastAPI: existing field rules]
  I -->|no| N[needs_review: no invented fields]
  F --> R[ready_for_review or needs_review]
  N --> H[Streamlit: explicit human review]
  R --> H
  H --> U[User alone saves, corrects, approves and exports]
  E -. failure .-> T[Bounded retry or failed]
  M -. failure .-> T
  F -. failure .-> T
  T --> B
```

## Local environment and installation

This checkout uses native PostgreSQL 17 on **127.0.0.1:55432**, preserving the
existing `data/postgres` cluster. Never run initdb, delete its data or use Compose
to replace it. Docker Desktop is unavailable on this machine.

The project-local academic fallback pins **n8n 2.45.7** with **Node 24.22.1**.
Its npm package requires Node >=24. The official installation documentation
[deprecates npm installations from n8n 3.0](https://github.com/n8n-io/n8n-docs/blob/main/docs/deploy/host-n8n/install-options/install-with-npm.md).
Use maintained Docker deployment for a future production setup; this is a pinned
2.x compatibility exercise, not a production support/security certification.
No global software installation, PATH change, public bind or tunnel is needed.
The installer approves only SQLite's native dependency install script under npm
12's lifecycle policy and verifies its binding. Other blocked optional hooks are
not blanket-approved. The interrupted install needed this explicit local repair.

From the existing project, using PowerShell:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
# Existing compatible bundled runtime; this changes only the current shell.
$env:Path = "C:\Users\ilyas\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin;$env:Path"
node --version
# Only necessary if installation is incomplete; reuses the same local directory.
.\.venv\Scripts\python.exe -m scripts.install_n8n
.\.venv\Scripts\python.exe -m scripts.configure_automation
.\.venv\Scripts\python.exe -m scripts.build_automation_workflow
# n8n must be stopped for CLI import/publish. Initializes only this private store.
.\.venv\Scripts\python.exe -m scripts.n8n_local prepare
```

`configure_automation` generates missing strong private secrets and preserves
existing .env values. Never replace an existing N8N_ENCRYPTION_KEY: its credential
database depends on it. Preserve `data/n8n-home` and .env together in private
backups. The setup creates a local n8n owner only for a new store, logs in on
subsequent runs, imports a header credential, then removes its temporary private
plaintext import file. It refuses to reset an existing owner with different
credentials. Do not run prepare merely to restart the application.

## Start the complete application

First terminal, restart the existing cluster only if status reports stopped:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
& 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe' -D '.\data\postgres' status
# Run only when this dedicated cluster is stopped:
& 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe' -D '.\data\postgres' -l '.\data\postgres.log' -o '-h 127.0.0.1 -p 55432' -w start
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Second terminal:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```

Third terminal:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
$env:Path = "C:\Users\ilyas\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin;$env:Path"
.\.venv\Scripts\python.exe -m scripts.n8n_local start
```

Open Streamlit at http://127.0.0.1:8501, Swagger at http://127.0.0.1:8000/docs,
and n8n at http://127.0.0.1:5678. The local owner email is
`local-owner@documind.invalid`; use the private N8N_OWNER_PASSWORD value locally.
Do not paste the password/token into screenshots, workflow exports or support logs.
Stop the launcher with Ctrl+C; queue data remains in PostgreSQL.
The launcher uses an authenticated, loopback-only external task-runner broker.
No Code nodes or external runner are needed by this workflow: OCR/ML execute in
FastAPI. The private runner token is distinct from the API automation token.

## Workflow import and node behavior

`automation/workflows/documind-processing.json` is inactive on export. The setup
script imports and publishes it using n8n's CLI while n8n is stopped. To import
through the editor instead, import that JSON, create/select a **Header Auth**
credential named `DocuMind automation header` with header `X-Automation-Token`
and the private AUTOMATION_TOKEN value, assign it to every HTTP node, then publish.
The export contains credential IDs/names, never their values.

1. **Poll schedule**: Schedule Trigger, five seconds by default.
2. **Pending jobs**: GET metadata only, at most five due jobs.
3. **Jobs available / Split jobs / One job at a time**: IF, Split Out and Loop
   Over Items; the loop's output 1 processes individual jobs, output 0 finishes.
4. **Claim job / Claimed**: atomic claim; losers/busy workers skip safely.
5. **Extract text / Extraction saved**: existing extraction, checkpoint or cache.
6. **Classify document / Classification saved**: existing trained pipeline;
   no retraining and no repeated OCR.
7. **Supported category**: invoice, contract, certificate and form may proceed
   to **Extract fields / Fields saved**; unknown/other bypass fields.
8. **Ready for human review**: stores terminal status; warnings require review.
9. **Report interrupted request**: transport/HTTP error branch records a bounded
   retry using a fixed sanitized error code. If that request also fails, lease
   expiry recovers the job. Stage business failures already persist retry/failed
   metadata and return ok=false; the loop continues with the next document.

HTTP nodes allow 660 seconds for the API's bounded extraction deadline. No
automatic HTTP-node retry increments an attempt outside the backend lease logic.
Successful execution records mean the orchestrator ran; inspect the job's
terminal status as well, since needs_review/failed are explicit business states.

Native n8n uses http://127.0.0.1:8000. A container's localhost is the container;
generate a separate export with `--api-base-url http://host.docker.internal:8000`
only after testing trusted host connectivity for your Docker environment. Do not
solve it with a public FastAPI bind or tunnel. The Compose alternative is not
verified on this PC. A new container volume requires its own owner/credential
setup; the native CLI operates only on the native data directory.

## Persistence, idempotency and recovery

Migration 0006 adds automation_jobs and append-only automation_events. Jobs store
document ID, machine source/generation hashes, status, checkpoint steps, bounded
attempt count, worker, hashed per-attempt lease, expiry/backoff and timestamps.
Events store attempt/status/step and a fixed diagnostic code. No OCR text, review
values or document payload is copied into either table or polling responses.

Queueing locks Document; one active job per document is reused. A unique
(document_id, generation_key) prevents duplicates for the original generation;
the advancing source signature also recognizes a completed job's resulting
machine generation. Source changes made outside the job fail safely: explicitly
queue the current generation. Exhausted identical jobs are not silently reset.

Claims lock Document then Job with NOWAIT, and issue a random per-attempt lease
token; only its SHA-256 hash is stored in PostgreSQL. A stale worker cannot write
after a new claim. An expired processing job becomes pollable without a separate
cron cleanup. Default lease is 900 seconds. Attempts default to three; retryable
409/429/503/504 stage errors use 15/30-second backoff, capped at 300. Manual retry
does not reset the attempt budget. Corrected permanent failures can be retried
manually while budget remains. Other HTTP errors stop automatic retries.

Existing service commit/rollback calls are scoped to SQLAlchemy savepoints;
the outer transaction commits machine results and the job checkpoint together.
Database failure rolls back both. Retry skips saved stages and otherwise reuses
existing caches. It never forces OCR/model/field reprocessing and never writes
reviews, corrections, approval or exports. The usual review UI reads the saved
machine result. Opening it creates no human decision.

## Authenticated API

Every route below is under `/api/automation` and requires the dedicated header,
including queueing/status/history/retry. Unconfigured auth fails closed (503),
wrong/missing token returns 401; comparison is constant-time.

| Method | Path | Purpose |
|---|---|---|
| POST | /documents/{id}/queue | Explicit durable enqueue / idempotent reuse |
| GET | /documents/{id}/jobs | Latest 20 jobs for a document |
| GET | /jobs/pending | Up to 20 due/expired jobs, metadata only |
| GET | /jobs/{id} | Persisted status |
| GET | /jobs/{id}/history | Latest 100 diagnostic events |
| POST | /jobs/{id}/claim | worker_id; returns per-attempt lease |
| POST | /jobs/{id}/steps/{extract,classify,fields,complete} | lease_token required |
| POST | /jobs/{id}/failure | lease_token and allowlisted error_code |
| POST | /jobs/{id}/retry | Explicit bounded retry |

The token grants automation scope, not end-user identity or full authentication
for the older application routes. Keep API/UI local and trusted. n8n execution
storage can contain short-lived lease tokens and filenames; protect its local
store and retain it only as needed (launcher prunes after seven days). It does
not receive OCR text or human corrections.

## UI and troubleshooting

Choose Automatic Processing before upload, or explicitly Queue an existing
document. Upload succeeds independently of queueing; a queue error advises
refresh/retry without duplicating the file. Refresh status reads backend state;
the browser never waits for n8n. Status, step, attempts, error, timestamps and
history remain available. ready_for_review means ready for a person, not approved.

- Pending while n8n is stopped: expected; start n8n and check publication.
- HTTP 401: align the private API/Streamlit/n8n header credential, restart API/UI
  after configuration changes; do not put the token into workflow JSON.
- Database 503: check pg_ctl status, .env host/port and Alembic head; never recreate.
- Retry pending: fix the dependency/network issue and let backoff elapse.
- Processing after worker crash: lease expiry allows bounded reclaim.
- Failed/source_changed: inspect current machine source and queue it explicitly.
- Unknown/ambiguous: valid human-review outcome; no invented category or values.
- n8n npm startup error: run the pinned local repair installer; preserve the home
  directory and encryption key. See actual results in verification.md.

Verification must inspect actual **Executions** in n8n and job/history/SQL state,
including restart and partial-stage recovery. Static workflow validation and
mocked API tests alone do not demonstrate a real n8n execution.

## Verified on 31 October 2026

Real scheduled executions **1, 7 and 15** in the preserved native n8n store
processed three OCR documents and a fourth recovery invoice. Invoice/certificate
finished ready_for_review; unknown finished needs_review with no fields. The
fourth invoice encountered an intentionally missing model, then completed on
attempt 2 after API/n8n restart with its OCR timestamp unchanged. Streamlit
AppTest used live HTTP, including actual upload, queue, refresh and result panels;
the separate live Streamlit server health endpoint was checked. This verifies
Streamlit components/server and HTTP behavior, not a browser screenshot audit.

The local verification stopped its own API/UI/n8n processes afterwards; PostgreSQL
remains available. The workflow stays published for the next local n8n startup.
One in-flight metadata-only poll (execution 14) was marked crashed by intentional
shutdown; the processing execution and persisted job recovered successfully.
No automatic approval or human-review writes occurred. All original records and
files were preserved. See [measured evidence](automation-verification.json).

To reproduce (adds new synthetic test uploads; never edits original documents):

```powershell
# Stop application API/UI/n8n first; this script owns temporary local servers.
.\.venv\Scripts\python.exe -m scripts.verify_automation
# Resume this script's already uploaded named synthetic cases after a check fails:
.\.venv\Scripts\python.exe -m scripts.verify_automation --resume-existing
```

The full suite passed **383 tests, no skips**, including 14 native PostgreSQL
cases and 29 new automation cases. Concurrency, lease expiration and operational
failure branches also use isolated automated fault injection; not every possible
physical machine/network/database outage was reproduced. Synthetic successes do
not establish real-world OCR/ML accuracy or production reliability.

An additional real smoke check returned HTTP 200 for the n8n editor HTML while
FastAPI was deliberately offline. Scheduled execution **20** recorded
ECONNREFUSED in Pending jobs and left every persisted job unchanged. Its success
status means the error branch was handled; it does not mean documents were
processed while FastAPI was down. See [editor/outage evidence](automation-editor-verification.json).
Cold-start scheduling logged a late task; the queue/claim design handled restart
catch-up without duplicate processing. This is not a real-time scheduler guarantee.

Run the full checks with the existing isolated test database, without displaying
its password (PowerShell captures the generated URL into the environment):

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
$env:TEST_DATABASE_URL = & .\.venv\Scripts\python.exe -c "from backend.app.core.config import get_settings; print(get_settings().database_url.set(database='documind_test').render_as_string(hide_password=False))"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check backend frontend scripts tests
.\.venv\Scripts\python.exe -m ruff format --check backend frontend scripts tests
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
Remove-Item Env:TEST_DATABASE_URL
```

## Final workspace (Milestone 8)

The global Automation Monitor and library status column use authenticated,
read-only monitoring endpoints. GET /api/automation/jobs supports status filtering
and limit/offset pagination; /summary returns real historical job counts;
/document-statuses accepts up to 100 UUIDs for one library page's latest states.
The original queue/claim/stage/retry/lease rules and workflow export are unchanged.
API health is never labelled as an n8n connection check. Human review lives in
its own tab and remains explicit.

The supervised launcher and independent commands are in operations.md. A runtime
on PATH or explicit DOCUMIND_NODE_EXE is required; temporary Codex paths are not
silently selected. For fresh final verification without overwriting the earlier
M7 logs/sample filenames, stop application services and run:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
$env:DOCUMIND_NODE_EXE = 'C:\path\to\node.exe'
.\.venv\Scripts\python.exe -m scripts.verify_automation --prefix m8-automatic --output data/milestone8-automation
```

The prefix must be letters/numbers/hyphens. This verification adds four clearly
identified synthetic uploads, keeps prior source/review data, and owns only its
temporary child servers. It uses live HTTP and Streamlit AppTest; it is reported
separately from the actual browser journey in final-browser-verification.json.
