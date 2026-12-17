# DocuMind AI - SaaS evolution report

Date: 4 December 2026. Scope: existing project, no rebuild of the AI pipeline.

## Delivered product

The new default is a React/TypeScript single-origin application served by FastAPI
on port 8000. The public landing has product navigation, an honest interface
preview, actual capabilities, use cases and security boundaries. Inter fonts and
Swagger assets are local; Lucide icons, shared colors, light/dark modes, mobile
navigation, collapsible sidebar, loading/error/empty states and toasts are present.
The authenticated workspace includes Overview, Services, Process Document, My
Documents, Automation, Analytics, Activity History and Settings. Admin pages cover
users/invitations, system configuration/readiness and account security events.

The document flow preserves OCR, category/confidence/unknown decisions, structured
fields, exact source-text evidence, original files, separate human decisions,
revision/source conflicts, explicit approval and JSON/CSV provenance. Library
search/category/date/OCR/derived-state filters, pagination and sorting run against
the backend. Completed means a current human approval, not just successful OCR.
Private downloads use ownership checks. PDF preview retains its deliberate
download/text fallback. Archive/restore replaces unsafe permanent deletion; exact
filename confirmation and an active-job check protect the retained file/reviews.

## Architecture and security changes

- Additive migration 0007_identity_ownership: accounts, server sessions, one-time
  access tokens, persistent login-attempt buckets, account security events,
  workflow settings, idempotency receipts and nullable document owner/archive fields.
- Argon2id passwords; opaque random session cookies with only hash verifiers in
  the database; HttpOnly, SameSite=Strict, production Secure requirement; CSRF
  verification bound to each session. Session rotation and revocation are real.
- Invitation-only standard-user registration. Initial administrator is an
  interactive local CLI, serialized on PostgreSQL. There is no default password.
  First initialization claims legacy ownership but does not invent past reviewers.
- Protected user APIs and Swagger; user-level SQLAlchemy query scoping covers
  resource reads, histories, exports, aggregate counts and automation projections.
  Even admins cannot implicitly read another user's documents. This is application
  query enforcement, not a claim of PostgreSQL RLS or DBA isolation.
- Durable login limits use PostgreSQL advisory locks. Generic failed login/reset
  messages, input validation and single-use/expiring invite/reset links are tested.
  Forgot-password requests have anonymous actors; requested users are not falsely
  attributed as the person who submitted an unauthenticated request.
- Host/Origin guards, no-store API responses, no-referrer, anti-framing, CSP,
  content-type protections and a transport size guard complement existing validated
  PDF/image bounds. Local Swagger works with self-hosted assets and a nonce.
- No global worker token or n8n credential reaches frontend code. User integration
  keys are provisioned to private operator files and transferred to a credential
  vault out of band. Only their verifiers are stored in PostgreSQL.

See [architecture](SAAS_ARCHITECTURE.md). Session design references include
[OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
These controls are implemented and tested, not a penetration-test certification.

## Automation: what is actually running

The existing Python worker remains the default, over the original durable job,
lease, retry and checkpoint services. User queue/retry and in-app terminal-job
notifications are functional. Workflow pause blocks new requests while retaining
existing jobs. Authenticated ingress binds files to one user and atomically stores
the document/receipt/job. Stable-event retries return one document/job; key reuse
for different bytes is rejected. Results can be read only for that integration's
received documents. It has no approval operation.

Three new inactive n8n JSON templates cover authenticated webhook, IMAP attachment
and scheduled-source ingress. Their structure is validated; live import/execution
is not claimed. External mailbox/source credentials were absent. No external
messages, payments or irreversible actions were performed. New template status
retrieval samples the asynchronous job after a wait; additional bounded polling
and downstream delivery require source-specific setup and testing.

A fresh lockfile-only assessment of npm n8n 2.50.7 found 150 affected package
entries (2 low, 43 moderate, 75 high, 30 critical). These are package/metavulnerability
entries, not unique exploitable CVEs. It was not installed over the retained
2.45.7 runtime. Legacy n8n stays offline; its workflows/encrypted credentials
remain unchanged. [Configuration and remaining steps](SAAS_AUTOMATION.md).
Transport idempotency is not a complete semantic duplicate-invoice detector.

## Actual verification

### Software and schema

- Full pytest: **480 passed, zero failures/errors/skips**, 176.52 seconds console
  duration. Includes all 450 prior cases, 25 new identity cases and five new native
  PostgreSQL security cases; 19 native PostgreSQL cases total.
- Eight React/API-client tests passed across two Vitest files; TypeScript checking,
  production build and Prettier check passed. The client-only build reports two
  upstream Lucide `use client` directive warnings; they are not failed builds.
- Ruff lint and formatting passed; pip check passed. Python audit: zero known
  advisories across 112 scanned installed distributions. Final web npm audit:
  zero known advisories. Scan results have a time and dependency scope, not a
  guarantee against unknown vulnerabilities.
- After the final analytics/mobile refinements, 30 targeted identity/security cases
  passed again (five native PostgreSQL, zero skips), alongside the real browser
  checks. The 480-case full run is recorded separately above.
- Native Alembic current: 0007_identity_ownership (head). Schema comparison reports
  no new upgrade operations. SQLite tests remain isolated unit resources.
- Windows launcher automatic smoke test passed: API, compiled React and an
  authenticated queue worker started, became ready and stopped only owned
  children. PostgreSQL was retained. No Node runtime is needed after building.

An earlier suite attempt encountered 11 native test setup errors while PostgreSQL
was stopped. The preserved cluster was restarted safely; subsequent full suites
passed. The database was never recreated. Verification scripts pass an explicit
test backend URL so test workers cannot accidentally poll production.

### Real HTTP, worker, OCR and human data

In a fresh schema of the existing native documind_test database, a fictional
scanned invoice passed upload -> durable queue -> actual Python worker -> actual
Tesseract -> unchanged published classifier -> rule fields -> PostgreSQL. Invoice
classification and total 2400.00 MAD were verified. A deliberate fictional
customer-name correction was saved and approved; the original machine customer
remained unchanged. Approved JSON/CSV downloads succeeded. The API was stopped
and restarted, and its existing session and approved review remained valid.

This is real HTTP/database/OCR execution, not a mocked n8n run. Private evidence:
data/saas-redesign/runtime-verification.json. No production review was approved.

### Actual browser journey

The in-app Chromium browser verified public landing, sign-in, dashboard, services,
library, analysis, settings, admin users/monitor/audit and local Swagger. A second
fictional scanned certificate was uploaded through the real file chooser and
processed by the live worker. OCR returned its text; the published model predicted
certificate (49.7% uncalibrated leading score); six intended fields were visible.
Six explicit confirmations were saved in the browser, then the saved review was
approved. The pipeline showed Completed and approved CSV was actually downloaded.
An approved invoice JSON was also downloaded through the browser.

Search/category/completed filtering, same-page top-bar search, review history,
logout/relogin, dark mode, desktop width 1440 and mobile width 390 were checked.
The mobile document width was 375 CSS pixels (no page-wide horizontal overflow;
tables scroll within their container). Keyboard focus was visibly outlined.
No console error was observed in the checked navigation sample. Final mobile
navigation excludes the closed drawer from keyboard/accessibility navigation.
This is targeted visual/accessibility checking, not a full WCAG certification.

[Browser evidence](saas-browser-verification.json) and
[screenshots](saas-screenshots/dashboard.jpg) distinguish these new schema-only
checks from the historical original workspace and earlier test counts.

## Data and AI preservation

Production remains 60 documents, seven reviews, 75 review events, 20 jobs and 123
automation events. Every original column is unchanged. All 90 original
upload/model/dataset hashes match. Private .env bytes and archived n8n definitions
and credentials match. AI preprocessing/model/loading, OCR and field-rule core
files are byte-identical to the source snapshot. Existing approvals were not
reopened or overwritten. Verification documents and accounts are in a separate
schema; original production admin count remains zero until owner initialization.

No production training, model promotion or confidence change occurred. Existing
OCR/ML/extraction/unknown regression cases passed. The historical model accuracy
limits still apply; a UI redesign is not an improvement in AI generalization.
Historical benchmark and model-card numbers are not rerun or relabeled as new
independent accuracy evidence. A paired before/after UI/auth latency study was not
performed; extraction durations displayed in the UI are saved measurements only.

[Preservation report](saas-preservation.json). Private source/row backups are under
ignored data/saas-redesign. No Git staging, commit or change to sibling projects.

## Remaining deployment work

- The owner must initialize the real first administrator; no real password was
  invented, printed or inserted into source. Existing documents are retained but
  unowned until this explicit action.
- SMTP/mailbox/source credentials and a security-assessed n8n deployment are not
  available. Recovery links use deliberate admin delivery. New n8n templates have
  no real execution evidence and must stay inactive until configured/tested.
- Docker build/run was not verified because Docker Desktop is unavailable. HTTPS,
  reverse-proxy trust, Windows ACLs, backup/restore drills, parser isolation,
  operational monitoring and realistic load/security review remain necessary.
- Archive is reversible retention, not physical erasure. No automatic purge,
  external payment, MFA, organization billing or multi-tenant compliance guarantee.
- Existing model generalization, CV support, handwriting/layout coverage and
  confidence calibration limitations remain documented. PDF inline preview is
  intentionally not provided; JSON remains the lossless structured export.

Launch/admin instructions: [SAAS_OPERATIONS.md](SAAS_OPERATIONS.md).
File inventory and exact check summaries are linked from the final README.

Final housekeeping stopped only the owned verification API/worker. Native
PostgreSQL and retained verification schemas/files remain. Preservation was checked
again; all original values match. Current documentation links and the 63-created /
25-modified file inventory resolve. An exact-value scan of long private .env values
found no match in those publishable text files; this is a scoped check, not a claim
of exhaustive secret scanning.
