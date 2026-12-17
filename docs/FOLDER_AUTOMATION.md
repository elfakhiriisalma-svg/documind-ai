# Local folder automation

Implemented 11 December 2026. This uses the existing authenticated ingress and
Python queue worker. It does not require n8n, a paid API, a new Python dependency,
model retraining or a database migration.

## What it does

```mermaid
flowchart LR
    A[Private local folder: PDF / PNG / JPEG] --> B[Stable-file check]
    B --> C[Account-bound authenticated upload]
    C --> D[PostgreSQL durable job queue]
    D --> E[Existing Python worker]
    E --> F[OCR / digital text]
    F --> G[Existing classifier]
    G --> H[Existing field extraction]
    H --> I[DocuMind: manual review and approval]
    B --- J[Local delivery receipts: SQLite]
```

The folder process only delivers files and polls saved machine status. It does
not run OCR itself, approve reviews, export private results to third parties or
modify/delete/move your originals. PostgreSQL remains the authoritative job store.
SQLite is a standard-library local delivery ledger, not a replacement database.

## Cost

Local operation has no software subscription or paid AI API requirement. It uses
your PC, disk and electricity, and the PC must remain running. Hosting and any
external service you add can have separate costs. n8n's self-hosted Community
edition is also free, but is not required or enabled by this implementation:
[official edition documentation](https://docs.n8n.io/deploy/host-n8n/community-edition-features.md).
The prior n8n vulnerability assessment is historical; no new claim about a clean
n8n release or a live n8n execution is made here.

## Start on this Windows PC

1. Start the existing stack, or reuse it if it is already running. Do not start a
   second worker for the same backend unnecessarily.

   ```powershell
   Set-Location 'C:\Users\ilyas\Desktop\CV'
   .\.venv\Scripts\python.exe -m scripts.local_stack
   ```

2. Sign in at http://127.0.0.1:8000. In **Automation**, enable new requests and
   choose **Create integration key**. If a key already exists, reuse its private
   file; do not rotate a key that another integration still needs. Never paste a
   key into chat, a workflow JSON, a command line or source code.

3. On the local server, inspect only the private filenames:

   ```powershell
   Set-Location 'C:\Users\ilyas\Desktop\CV'
   Get-ChildItem .\data\private-integrations\*.json |
       Select-Object Name, LastWriteTime
   ```

   Choose the current file for your account. Filenames contain the account UUID
   and a verifier prefix. With multiple users/rotations, the newest file globally
   is not necessarily yours or still valid. The operator can compare the account
   UUID with the signed-in `/api/auth/me` response. Do not print file contents.

4. In a second PowerShell terminal, use the chosen filename:

   ```powershell
   Set-Location 'C:\Users\ilyas\Desktop\CV'
   .\.venv\Scripts\python.exe -m scripts.folder_automation `
       --credential-file '.\data\private-integrations\YOUR_CURRENT_FILE.json'
   ```

   Replace `YOUR_CURRENT_FILE.json` with the real filename, not its contents.
   There is no default integration credential. This command creates/watches
   `C:\Users\ilyas\Desktop\CV\data\automation-inbox` and retains private receipts
   under `data/folder-automation/`. Keep the terminal open. The importer is opt-in;
   the normal launcher does not silently start it for an arbitrary account.

5. Copy a document into the inbox. View its processing in **Automation → Execution
   history** and open it in **My Documents**. Review and explicitly approve the
   extracted fields before downloading an approved export.

Verification used isolated test keys. After verification, activation for the sole
existing active local administrator created a new dedicated key (none previously
existed), verified it against the running API and started a hidden local importer.
No existing key, password or `.env` value was rotated. The existing production
API/worker were left running unchanged; all test importers were stopped.

On this PC the active importer is already watching `data/automation-inbox`. Its
private PID/config record is in
`data/folder-automation-verification/active-importer.json`; no token is in that
record. The log is `data/folder-automation-verification/active-importer.log`.
The importer does not start automatically after Windows restarts. Once the
application is running again, restart the importer in a visible terminal with:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
$folderRun = Get-Content .\data\folder-automation-verification\active-importer.json |
    ConvertFrom-Json
.\.venv\Scripts\python.exe -m scripts.folder_automation `
    --credential-file $folderRun.credential_file
```

Do not start a second importer while the first is active. To stop the hidden
importer started during activation, check its recorded PID *and* command identity:

```powershell
$folderRun = Get-Content .\data\folder-automation-verification\active-importer.json |
    ConvertFrom-Json
$folderProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($folderRun.pid)"
if ($folderProcess -and
    $folderProcess.CommandLine.Contains('scripts.folder_automation') -and
    $folderProcess.CommandLine.Contains($folderRun.credential_file)) {
    taskkill /PID $folderRun.pid /T /F
}
```

This stops that importer and its own children only; PostgreSQL/API/worker remain.
For a later foreground run, use Ctrl+C in its terminal instead. After key rotation,
pass the new private file rather than the old path in the activation record.

## Supported input and safe delivery

- Direct PDF, PNG, JPG and JPEG files only, at most 10 MB each. No recursion.
- Hidden/unsupported files, directories, symlinks and Windows reparse points are
  ignored. Empty/oversized supported files are retained and produce a sanitized
  warning. Invalid document bytes are rejected by the existing API validation.
- Two unchanged size/mtime/file-identity observations at least two seconds apart
  precede a bounded read. Files that are locked or change while copying are
  reconsidered later. This heuristic is not a formal producer completion protocol;
  for slow copies use a longer settle time or copy under `.part` then rename.
- Each inbox/account/backend has a stable namespace. Identical bytes, including a
  renamed copy, create one delivery. Changed contents create a new document. Moving
  the inbox, switching accounts or changing backend origin starts a new namespace.
- A stable content-derived Idempotency-Key reaches the existing transactional
  PostgreSQL receipt mechanism. Lost replies and importer restarts cannot create
  duplicate documents/jobs for the same delivery key.
- Five automatic local delivery attempts maximum, with backoff. Network errors,
  HTTP 408/429 and server errors are retryable. Invalid-file/other client failures
  stop for that content. Paused/revoked/unauthorized access stops the importer
  without spending delivery attempts; correct access and restart it.
- Backend processing retries remain separate from upload retries. A delivered job
  that fails is visible in DocuMind and requires the existing explicit job retry
  action after its cause is corrected. The importer never silently reprocesses it.
- Only one importer can hold the same account/inbox/backend lock. After a crash
  the OS releases it; the retained lock file is normal and must not be deleted.
- Logs omit source filenames, text, keys and HTTP error bodies. Local receipts
  retain event hashes, IDs, attempts and status, not OCR text or extracted fields.
- Only loopback HTTP destinations are accepted. Proxy environment routing and
  redirects are disabled so the private key is not forwarded to an external host.
  Remote/server deployment is outside this local importer scope.

## Other commands

Use a different local folder or longer settling period:

```powershell
.\.venv\Scripts\python.exe -m scripts.folder_automation `
    --credential-file '.\data\private-integrations\YOUR_CURRENT_FILE.json' `
    --folder 'C:\Users\ilyas\Desktop\DocuMind Inbox' `
    --settle-seconds 10
```

A bounded delivery pass (does not wait for OCR/classification completion):

```powershell
.\.venv\Scripts\python.exe -m scripts.folder_automation `
    --credential-file '.\data\private-integrations\YOUR_CURRENT_FILE.json' --once
```

Exit 0 means no outstanding local delivery failure in the recorded ledger, not
human approval or completed OCR. Exit 1 indicates pending/failed/rejected local
delivery or skipped empty/oversized input. Exit 2 indicates configuration/access
or local storage failure. A file still changing after the bounded settling window
needs another pass. Normal continuous mode keeps checking it.

After fixing connectivity, explicitly reset exhausted *local delivery* attempts:

```powershell
.\.venv\Scripts\python.exe -m scripts.folder_automation `
    --credential-file '.\data\private-integrations\YOUR_CURRENT_FILE.json' --retry-failed
```

This retains receipts and stable keys. It does not reset rejected documents or
retry backend jobs. Fix invalid source contents to create a new delivery. After
key rotation, restart with the account's new private file; delivery identity is
unchanged. Do not delete receipts as a troubleshooting shortcut.

Ctrl+C stops only this importer. Already queued processing continues in the
existing worker; originals, receipts and PostgreSQL records remain. No scheduled
Windows task/service is installed. Use a modest inbox: each scan checks/hashes
stable supported files, and this is not a high-volume network-file ingestion service.

## Verified evidence

The live verification uses a new retained schema in the existing native
`documind_test` database, real HTTP, child importer/worker processes, real
Tesseract, the unchanged published model and rule extractors. Three fictional
scanned PNGs produced:

| Input | Classification | Fields | Job outcome |
|---|---|---:|---|
| Invoice | invoice | 9 | ready_for_review |
| Certificate | certificate | 6 | ready_for_review |
| Unfamiliar short document | unknown | 0 | needs_review |

API restart while the worker was stopped preserved three pending jobs. Importer
restart did not duplicate them. Another signed-in user saw none of those documents
or jobs. No human review or review event was created. All three originals remain.
These are functional synthetic checks, not real-world model accuracy evidence.

See [live results](folder-automation-verification.json) and the dated verification
section in [verification.md](verification.md). Run the isolated live check with:

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_folder_automation
```

It requires the existing test database and free port 8011; it refuses occupied
ports, retains its new schema/files, stops only its children and does not use a
production account. Windows ACLs must restrict inbox, receipt and private key
directories before use on a shared host.
