# Current SaaS operations

Use [SAAS_OPERATIONS.md](SAAS_OPERATIONS.md): current default UI/API is port 8000
and private access requires an invited account. Port 8501 is legacy Streamlit.
The historical procedures below retain their original context.

---

# Current Windows operations — Phase 2

Double-click `start_documind.cmd` or run:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m scripts.local_stack
```

The default launches the existing native PostgreSQL cluster if needed, applies
Alembic, then starts FastAPI, Streamlit and the authenticated Python queue worker.
No Node/Docker/Codex runtime path is used. Keep the launcher open; Ctrl+C stops
only owned application children and retains PostgreSQL. The current smoke test
verified authenticated worker readiness and ownership-scoped cleanup; it did
not stop/restart PostgreSQL in this phase. Preserve .env, data/postgres, uploads,
models and the archived n8n store. Never initialize a replacement cluster.

`--without-automation` selects manual-only use; `--check-only` is read-only;
`--smoke-test` launches/checks/stops owned application services. An occupied
frontend port is a clear error; unrelated services are never killed. Historical
Node arguments have effect only with explicit `--legacy-n8n`. Known legacy
advisories remain; it is offline by default, not patched.

Optional project-local bilingual OCR uses the pinned language setup command in
README. Original credentials remain unchanged. Phase 2 private checkpoint backups
are under ignored data/phase2, including PostgreSQL dump, consistent legacy
SQLite copy, source backup and file hashes. Backups contain secrets; keep them
private and do not publish data/.

Read [README](../README.md) for current commands and [benchmark report](../BENCHMARK_REPORT.md)
for measured limits. The application remains trusted-local: no complete end-user
authentication/authorization is claimed. The historical procedures below are
retained for context; default n8n/temporary Node startup is superseded above.

---

# Local operations and security boundaries

Audit update — 29 November 2026: double-click the root start_documind.cmd for
verified manual-mode startup, which needs neither Node nor a PowerShell policy
change. Keep its window open; Ctrl+C stops owned API/UI services. Windows CMD
may ask “Terminate batch job (Y/N)?” after cleanup; answer Y to close it.
PostgreSQL remains running. The existing PowerShell helper still supports the
optional full automatic stack with an explicitly selected Node 24 runtime.
Both startup modes and subsequent result persistence were actually checked.
The current n8n package has unresolved npm advisories: see ../AUDIT_REPORT.md.
Its supported N8N_SCHEDULER_ENABLED=false setting now avoids obsolete timer replay;
business job durability remains in PostgreSQL. No .env key or workflow was reset.

DocuMind AI is a trusted-local academic prototype. It is not production-secure.
The document, review, export and workspace APIs have no verified end-user
authentication or authorization. The automation token protects only its separate
router. Any local user/process able to access these services may use those APIs.
No reviewer identities are invented: audit records represent changes and source
generations, not an authenticated human identity.

## Windows startup

Keep the existing .env, .venv, uploads/, models/, data/postgres/ and
data/n8n-home/.n8n/. Never recreate a cluster, regenerate an existing n8n encryption
key, reset n8n, or copy .env.example over .env to fix a startup problem.

The helper starts existing PostgreSQL only for the configured native loopback
55432 cluster. It never runs initdb or creates a replacement database. It applies
pending Alembic migrations, launches API/UI and the prepared n8n workflow, checks
readiness and supervises only its own child handles. PostgreSQL remains running
after Ctrl+C. Existing identified API/n8n listeners are not owned or stopped;
unidentified port owners and an occupied frontend port cause a clear error.
Failures stop only the services started by that invocation. Private diagnostics
go to ignored data/startup.log.

Final verification on 1 November 2026 passed the complete automatic smoke test
starting from the stopped preserved database. On Windows pg_ctl output is not
captured through a pipe: PostgreSQL may inherit it and prevent a launcher from
returning even after readiness. Server diagnostics remain in data/postgres.log;
the controller wait is bounded to 90 seconds. The helper's application-service
readiness and ownership-scoped cleanup were verified, not assumed.

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
# With a durable Node 24 installation on PATH:
.\scripts\start_documind.ps1 -NodeExe (Get-Command node -ErrorAction Stop).Source
# Manual mode does not require n8n or Node:
.\scripts\start_documind.ps1 -WithoutAutomation
# Read-only configuration checks; starts no services/applies no migrations:
.\scripts\start_documind.ps1 -NodeExe 'C:\path\to\node.exe' -CheckOnly
```

The current machine's only verified Node 24 is supplied by Codex. It can be
explicitly selected for this checkout:

```powershell
.\scripts\start_documind.ps1 -NodeExe 'C:\Users\ilyas\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
```

This path is temporary, machine-specific and not a portable dependency. The
helper warns when it is chosen and has no hidden fallback to it. For delivery,
install a maintained Node 24 runtime through its official vendor/package manager
with the machine owner's permission, then pass its absolute path or put it on
PATH. DOCUMIND_NODE_EXE may also be configured explicitly; its value is a path,
not a secret. No system-level installation is done by the helper.

Native n8n 2.45.7/npm is a deprecated 2.x academic fallback. Docker remains
unavailable here. Its cold start can take several minutes; readiness allows up
to seven minutes. There is no guarantee of instant startup. Workflow import and
credential setup are a separate deliberate operation in automation.md; ordinary
startup never overwrites a workflow or credential. Source code and Python
dependencies must already be installed; this is a launcher, not an installer.
If PowerShell blocks local scripts, use the manual commands below or
`python -m scripts.local_stack`; do not weaken machine security policies.

## Independent fallback commands

Terminal 1:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
$postgresControl = 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe'
& $postgresControl -D '.\data\postgres' status
if ($LASTEXITCODE -ne 0) {
    & $postgresControl -D '.\data\postgres' -l '.\data\postgres.log' -o '-h 127.0.0.1 -p 55432' -w start
}
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```

Terminal 3, optional for automatic processing:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
$env:DOCUMIND_NODE_EXE = 'C:\Users\ilyas\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
.\.venv\Scripts\python.exe -m scripts.n8n_local start
```

Use the actual durable Node path when available. URLs are
http://127.0.0.1:8501, http://127.0.0.1:8000/docs and http://127.0.0.1:5678.
API /health is liveness only. n8n /healthz/readiness includes its store migrations
and initialization; inspect execution records to verify actual processing.

## Audit and deployment limitations

- Project services bind loopback. Do not use public binds, tunnels or port
  forwarding. The pre-existing Windows PostgreSQL service on 5432 is unrelated
  and was not changed or certified by this project.
- Credentials remain in ignored private configuration and encrypted n8n storage;
  workflow exports contain only credential references. Scope tokens are not full
  user auth. Restrict folder access and rotate secrets through a deliberate plan.
- Uploads use validated PDF/PNG/JPEG content, UUID storage, size/pixel/page/time
  limits and safe source paths. Image previews return only bounded re-encoded
  PNG thumbnails; no arbitrary paths or active PDF embedding is exposed.
- The trusted local sklearn artifact is integrity/version/type checked with
  skops. Hashes are not signatures; an attacker controlling both application
  files and manifests is outside this local trust boundary.
- Review mutations use source fingerprints, row locks, expected revisions and
  separate human values/events. Those events are not tamper-proof against a DB
  administrator. There is no authenticated reviewer attribution or consent model.
- Decimal monetary strings, UTF-8 JSON/CSV and formula-prefix protection are
  retained. JSON is the canonical lossless export; approval is checked by the API.
- OCR and classification are fallible; probabilities are uncalibrated. English
  OCR data is installed; French NLP examples do not imply French OCR support.
- SQL filename/category/OCR filters precede pagination. Exact review filters and
  dashboard review totals stream batches of 25 through existing fingerprint
  logic. Memory is bounded, but scan cost grows with the library; a larger
  deployment needs an indexed transactional projection and performance testing.
- Native n8n execution data can contain filenames and short-lived lease tokens;
  protect its store. The launcher configures seven-day execution pruning. Original
  documents and human audit rows have no automatic deletion/retention policy.
- Filesystem writes and database commits cannot be fully atomic across a machine
  crash. Worker checkpoints are transactionally persisted, but upload-file orphan
  reconciliation, disaster recovery, distributed reliability and load testing are
  not certified. Do not place real personal documents in a public demo.

Before real deployment: independently reviewed user auth/RBAC, TLS/network
isolation, managed secrets/ACLs, malware scanning, encrypted backups, retention/
deletion policy, restore testing, signed/trusted model deployment, monitoring and
real annotated OCR/ML evaluation are necessary. These are future scoped work.

## Backup and retention procedure

No unattended backup job is claimed. Before a demonstration, stop application
writes and n8n, use the existing PostgreSQL 17 pg_dump tool to create a custom
format dump, and copy uploads/, models/, private .env and the stopped n8n home
together into access-controlled private storage. Do not put a password on a
command line or commit any of those copies. Keep the n8n encryption key with its
credential database. A raw copy of a running PostgreSQL directory is not a
verified backup. Test restoration into a separate instance/location; never
restore over the working cluster to test a backup. Define retention with the
owner before using real data. Verification snapshots/hashes prove preservation
for these tests and do not replace a recoverable database backup.
