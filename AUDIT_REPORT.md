# DocuMind AI — Functional, AI and Security Audit

Audit date: **29 November 2026**. Target: the existing Windows checkout at
`C:\Users\ilyas\Desktop\CV`. The application is a functional trusted-local
academic prototype. This report distinguishes executing software from model
accuracy and production security. Historical milestone reports retain their
original dates/results; this audit is the current assessment.

## Scope, baseline and recovery protection

Inspected all 169 source/configuration/documentation text files in the initial
inventory, API routes, six migrations, models, OCR/ML/rule/review/export/job
coordinators, Streamlit controls, dependencies and startup utilities. The parent
Git repository is Desktop; CV was entirely untracked. Unrelated sibling work
was left alone. No staging, commits, Git reset or database reset was performed.

Before source changes, `data/audit-20261129/source-before.zip` captured all 183
source/report files plus the private .env. An additional PostgreSQL custom-format
dump, original upload/model/dataset archive and SQLite backup are kept in that
ignored directory. These backups contain private data and must not be published.
All five application tables were snapshotted by primary key, including every
original value, and 41 original upload/model/dataset files were hashed. .env and
the existing published n8n workflow/encrypted credential are checked separately.

Initial database: **30 documents, 6 reviews, 63 review events, 8 automation jobs,
50 automation events**. The unchanged baseline suite actually passed **405 tests
in 104.60 seconds**, including native PostgreSQL and real OCR tests. PostgreSQL
17.9 recovered the preserved cluster on loopback port 55432 after an unclean
shutdown. The unrelated Windows PostgreSQL service was not altered.

## Architecture before and after

```mermaid
flowchart LR
  UI[Streamlit workspace] --> API[FastAPI]
  API --> DB[(PostgreSQL / SQLAlchemy)]
  API --> FILES[Validated UUID uploads]
  API --> OCR[PyMuPDF / Tesseract]
  API --> ML[Local TF-IDF + Logistic Regression]
  API --> RULES[Evidence-based field rules]
  API --> REVIEW[Separate human review / JSON and CSV]
  N8N[Optional n8n polling timer] --> API
  DB --> JOBS[Durable jobs / leases / checkpoints]
```

The component boundaries are retained. Changes fix demonstrated failures rather
than replacing working architecture. No additional AI model, paid service,
generative pipeline or authentication subsystem was introduced.

| Component | Decision and reason |
|---|---|
| FastAPI | Keep: shared validated service boundary for Streamlit, Swagger, n8n and independent tests. |
| PostgreSQL | Keep: persisted reviews, transactional changes, row locks, concurrent claims and checkpoints justify a relational store. |
| SQLAlchemy / Alembic | Keep: transactions and non-destructive versioned schema; no audit migration required. |
| Streamlit | Keep: working Python interface, clear human controls and exports. Eager tab reruns still make several requests; library statuses are already batched. |
| n8n | Keep optional: actual scheduled processing/retry recovery is useful. Its large dependency surface and slow startup make it unsuitable as a mandatory dependency for manual use. |
| Native n8n durable timer | Disable with supported `N8N_SCHEDULER_ENABLED=false`: obsolete five-second polls need not be replayed. Business jobs/checkpoints remain durable in PostgreSQL. |
| PyMuPDF + pypdf | Retain: PyMuPDF extracts/renders; pypdf provides strict upload validation and is used by PDF tests. They do not run duplicate OCR. Parser resource isolation is still incomplete. |
| DummyClassifier | Retain only in offline evaluation as an explicit trivial baseline. It never classifies application uploads. |
| Verification scripts | Retain referenced historical reproducers. New audit reuses existing workflow verification with an injected *real* preservation checker. No fake worker is substituted. |

No essential feature or original document was deleted. No genuinely unused model
or safely removable runtime package was established. Removal was not used to
hide test failures. The added QA packages are optional in requirements/audit.txt;
they are not application runtime dependencies.

## Confirmed defects and corrections

1. **A scanned invoice with a digital footer silently skipped OCR.** The actual
   original extraction returned only `Page 1` with method `digital`. The old
   heuristic treated any digital letter/digit as a fully searchable page.
   A short digital layer (under 80 characters) alongside a raster occupying at
   least a quarter of the page now invokes full-page OCR. Digital captions OCR
   omits are retained. The result correctly reports `mixed`, one page and one
   OCR page. Pure short digital pages still avoid OCR. This is a bounded heuristic,
   not a complete hybrid-layout detector. Rich partial text layers remain a limit.
2. **Upload decompression preceded the configured pixel limit.** PNG/JPEG
   dimensions are now checked against MAX_IMAGE_PIXELS before decoding/storage.
   Oversized inputs return 422, create no files/rows and do not call pixel load.
   Exact-boundary images still upload. Pillow's own bomb guards remain enabled.
3. **Currency sentence punctuation caused a missing total.** On the deliberately
   degraded scan, OCR produced `Total: 2400.00 MAD.`. The strict money parser left
   it null. It now accepts the terminal period *after an explicit currency*,
   retaining raw evidence. Ambiguous `1.250 MAD.`, `2400.00.` and uncertain
   `240O.00 MAD.` remain null. Extractor version is **rules-1.0.1**. Cached old
   results/reviews stay intact until explicit reprocessing; no backfill occurred.
4. **Transparent image previews used a black background.** Thumbnails now flatten
   transparency onto white paper, consistent with OCR. Tests check white background,
   preserved black text and unchanged original bytes.
5. **Browser-origin/host protection was missing.** The local API now rejects
   foreign mutation Origins and untrusted Host headers. Swagger loopback Origins
   and native Streamlit/n8n clients remain supported. These controls reduce
   browser cross-site and DNS-rebinding exposure; they are not user authentication.
6. **The current Codex Node path was not recognized as temporary.** The warning
   now recognizes both historical cache paths and WindowsApps CodexPrimaryRuntime
   paths. No silent runtime search or system-wide installation was added.
7. **n8n HTTP readiness did not imply actual scheduling.** A real scheduled run
   timed out with three jobs still pending. Inspection found its durable scheduler
   materializing missed five-second intervals from weeks earlier; nextRunAt was
   still in the past. The supported in-memory timer option avoids that replay
   without changing/deleting workflow definitions, credentials or scheduler rows.
   The failed first run is retained as evidence and its queued documents were
   reused for the corrected run. No synthetic duplicate was needed for recovery.

The library also explicitly explains that named milestone/audit uploads are
fictional verification documents whose *processing results* are real and whose
rows contribute to dashboard totals. The optional root start_documind.cmd starts
the manual application without PowerShell policy changes or a Node dependency.

## Search for fake implementations

No application OCR text, category, confidence, field output or dashboard total was
found to be generated from hardcoded demonstrations. Source inspection and live
database comparisons confirm the following distinctions:

- Tesseract is an actual native subprocess; PyMuPDF performs actual PDF extraction.
- The trusted local sklearn artifact is loaded and predict_proba is executed.
- Confidence is the leading Logistic Regression probability, with threshold,
  margin and vocabulary-coverage abstention; it is uncalibrated.
- Field extraction is **deterministic bilingual rules**, not an LLM or a second
  trained field model. UI wording identifies that fact; no field probabilities
  are invented. Evidence offsets are checked against saved text.
- Dashboard values are database projections; fake delays/animations do not replace
  processing. Spinners represent pending calls.
- Isolated tests use mocks for errors/concurrency and are not claimed as real
  n8n/browser/OCR execution. Synthetic training/evaluation documents are labelled.
- Clearly named verification uploads remain visible rather than being passed off
  as customer documents. A duplicate upload creates a distinct UUID by design;
  automatic job deduplication is per document/source generation, not global file
  content deduplication.

## Actual AI and document-processing evidence

The unchanged model is **tfidf-lr-6bf19357851cc972**: TF-IDF unigrams/bigrams with
Logistic Regression, trained offline on 120 authored synthetic EN/FR examples,
24/category. Source-group-disjoint partitions are 80 training / 20 validation /
20 test. No model retraining or test-set threshold tuning occurred in this audit.
The artifact's hashes, manifest and sklearn/skops/numpy/scipy versions still match.

Re-evaluated raw held-out accuracy, macro precision, recall and F1 are **1.0 on
20 synthetic examples**. The confusion matrix in order invoice, contract,
certificate, form, other is diagonal **4/4/4/4/4**, all off-diagonals zero. The
application accepts **19/20** after abstention. This repeated small known
benchmark is not an independent real-world accuracy study.

The unchanged established field benchmark yields **81 TP, 0 FP, 8 FN, 23 TN**,
precision **100%**, recall **91.01%**, F1 **95.29%**, exact slot match **104/112 =
92.86%**. The rules patch does not inflate historical benchmark metrics.
Full measured predictions and per-category metrics: docs/audit-model-evaluation.json.

Fifteen new realistic but fictional audit cases were processed through *live
HTTP → actual engine/model/rules → native PostgreSQL*. None was read from a
precomputed result. Formats include PNG, JPEG, digital/scanned/mixed/multipage
PDFs, same-page scan plus footer, French text/image, contract, certificate,
administrative application form, receipt, unfamiliar geology and degraded JPEG.
The tool checks saved SQL values and every emitted evidence snippet/offset.

Twelve clean supported cases match their expected category and selected critical
fields. The receipt/geology inputs both abstain as unknown/needs_review; neither
has a fabricated specialized schema. The degraded invoice is classified correctly
and its invoice reference matches, but the original strict parser missed its
total. Explicit re-extraction with rules-1.0.1 recovers **2400.00**, preserving
`2400.00 MAD.` evidence. Its due date remains missing because OCR read `Date;`;
this is retained as **PARTIAL**, not silently repaired. The clean form has a small
OCR text error but its checked applicant field matches. French OCR used installed
English data; success on this sample does not establish French-language coverage.

docs/audit-runtime-results.json contains per-file CER, actual elapsed times,
page/method counts, labels/confidences, field matches and the degraded follow-up.
CER is measured against known source text with whitespace normalized; it is
not a layout score. Four invalid inputs (empty/corrupt PDF, corrupt PNG and text
format) are rejected with measured 400/415 responses. Existing tests additionally
cover oversized files, forged formats, encrypted/truncated PDFs, corrupt JPEG,
page/pixel/time limits, unsafe paths, empty text, missing engines/models and
transaction failures. No deliberately huge attack payload was used on user data.

## Actual browser and human-control verification

The in-app browser uploaded a new fictional invoice, UUID
**c2cbc43e-ba88-4097-95ec-cb1193b46d2f**. The actual buttons executed Tesseract OCR,
ML classification and field extraction. Confidence displayed **73.0%** with its
uncalibrated warning. The browser confirmed eight fields and explicitly corrected
one fictional total from machine **2400.00** to human **2450.00** with an audit note.
Save draft followed by explicit approval produced revision 2/generation 1 and
**12 audit events**. Only this newly uploaded review was changed.

Real browser JSON and CSV downloads were inspected; machine and approved human
values remain separate, and exact money/UTF-8/CSV prefix protection is preserved.
The browser displayed the actual audit rows, searched the footer-PDF filename
and selected its stored result. Native tabs/navigation worked. Waiting for each
operation to finish matters: changing tabs during an in-progress rerun can
interrupt a pending UI action; cached server results must be refreshed before
retrying. No AppTest interaction is labelled as manual browser testing.

Restart/preservation checks and final screenshots are recorded in
docs/audit-final-checks.json and docs/audit-screenshots/. The underlying original
machine values never change because of a human correction.

Actual dashboard after the final restart (all counters are saved database state):

![Verified dashboard](docs/audit-screenshots/dashboard.jpg)

Actual explicit approval, still present after restart:

![Preserved approved review](docs/audit-screenshots/approved-review.jpg)

## Dependency and deployment security

The initial pip-audit returned 11 advisory entries (including duplicates) across
pip 25.3 and opentelemetry-api 1.45.1. Only the project venv was patched: pip
**26.3**, opentelemetry-api **1.45.2**. The latter's regex denial-of-service patch
is pinned in backend requirements. The rescan returned **no known vulnerabilities**.
This is a registry advisory scan, not proof that all code is secure.

**n8n remains a security limitation.** npm audit reports **166 affected package
entries: 28 critical, 76 high, 59 moderate, 3 low**, including transitive aggregate
findings. These counts are not distinct exploitable vulnerabilities in the
DocuMind flow. Many belong to unused AWS/AI/archive nodes, but their presence
cannot be called secure. A separate package-lock-only trial of current stable
n8n **2.49.8** still reports **146 entries, including 30 critical**. It was not
installed into the working runtime. npm's automatic proposal also included an
inappropriate downgrade to 1.17.0; that was not applied.

No blanket npm audit fix, untrusted overrides, registry source patch or destructive
store reset was used to make the scan look clean. n8n remains optional, loopback
only, authenticated, with community packages disabled and no workflow Code nodes.
Before company deployment, resolve the applicable advisories through a tested,
maintained n8n distribution or use the functional manual mode while a replacement
worker/deployment is separately designed. Native npm deployment is deprecated;
Docker is still unavailable on this PC. Detail: docs/audit-dependency-results.json.

Other preserved controls: content validation, exclusive UUID storage, path
containment, parameterized SQL, bounded OCR, sanitized service errors, explicit
skops type trust and artifact hashes, row locks/revisions/source generations,
constant-time scoped automation authentication and CSV formula-prefix protection.

**Unresolved deployment controls:** full end-user authentication/RBAC, TLS/remote
access, malware scanning, OS process sandboxing, enforced retention, authenticated
reviewer identity, load/disaster-recovery certification and signed model delivery.
Local script clients can access unauthenticated document/review APIs by design;
the Origin guard is not a replacement. Synchronous parsers have bounded inputs
but not complete process-isolated CPU/memory/decompression deadlines. Keep real
personal documents and secrets out of public demonstrations. Backups were created,
but a restore drill into a separate instance is **NOT TESTED** in this audit.

## Feature verification matrix

PASS means the named behavior executed as specified, not general model accuracy.
PARTIAL records an actual limitation; NOT TESTED is used where evidence is absent.

| Feature | Original status | Problem discovered | Modification | Final status | Execution evidence |
|---|---|---|---|---|---|
| Application startup | PASS | Temporary Node path warning incomplete; manual startup unnecessarily depended on knowing the PS command | Recognize WindowsApps runtime; add manual CMD entry point | PASS | Launcher logs, current HTTP readiness, final checks |
| Upload / format validation | PARTIAL | Configured pixels checked only at OCR | Reject before decoding/persistence | PASS | PNG/JPEG boundary/no-load regressions, invalid live uploads |
| Digital PDF extraction | PASS | No defect in pure digital path | Preserve direct path | PASS | Live digital and French PDFs; short-text regressions |
| Scanned/mixed PDF OCR | PARTIAL | Digital footer hid the invoice image | Short-caption/large-raster OCR heuristic | PASS for verified layouts | Original Page 1-only result; corrected live footer PDF, OCR tests |
| Low-quality OCR | PARTIAL | Punctuation and date-separator errors | Conservative currency-period handling only | PARTIAL | Degraded JPEG CER and follow-up; due date remains null |
| ML classification | PARTIAL | Small synthetic training set, imperfect OOD detection | No retraining or unsupported accuracy claim | PARTIAL for general documents | Real inference, held-out JSON, receipt/geology abstentions |
| Field extraction | PARTIAL | Currency suffix period discarded known total | Versioned rules patch with raw evidence | PARTIAL for arbitrary layouts | Field benchmark, critical-field live checks, ambiguity tests |
| Evidence/structured validation | PASS | No fake values found | Preserve character offsets/null policy | PASS | Each live snippet compared with saved text; validation tests |
| PostgreSQL writes/reads | PASS | No observed corruption | Preserve schema/rows | PASS | Native SQL equality checks, integration cases, hashes |
| History/filter/pagination | PASS | Fictional verification rows needed clearer disclosure | Add explanatory caption | PASS | Real filename filter, backend/UI pagination tests |
| Image preview | PARTIAL | Transparent areas appeared black | Flatten onto white | PASS for PNG/JPEG | Transparent-pixel and source-byte tests |
| PDF visual preview | NOT TESTED / unavailable | Intentionally unimplemented | Keep honest text/evidence fallback | PARTIAL | Browser fallback and 415 preview tests |
| Human correction / approval | PASS | No authenticated reviewer identity | Keep explicit actions and separate values | PASS locally | Actual browser correction/approval, revisions, audit rows |
| JSON/CSV export | PASS | No fabricated downloads found | Preserve provenance/Decimal/injection behavior | PASS | Actual downloads and export regressions |
| Queue/retry/concurrency | PASS | No service-state defect found | Preserve row locks/leases/checkpoints | PASS | Automation/native concurrency tests and real workflow recovery |
| Real n8n scheduling | FAIL on fresh audit run | Replayed obsolete timer intervals; HTTP ready but no jobs executed | Supported in-memory polling timer; PostgreSQL queue remains durable | PASS for processing/recovery | Real executions 4112, 4116, 4117; original OCR timestamp retained |
| Dashboard | PASS | Test rows were included without a global explanatory caption | Clearly disclose fictional verification uploads | PASS | SQL summary, browser counters, empty/stale tests |
| Fake/mocked application output | PASS | None found; test mocks and synthetic datasets are clearly distinct | Clarify rules and verification data | PASS for audited paths | Source scan plus real engines/SQL/browser executions |
| Python dependency scan | FAIL | pip/tracing API advisories | Project-local patched versions | PASS for advisory rescan | Before/after pip-audit JSON, pip check |
| n8n dependency scan | FAIL | Critical/high transitive advisory entries remain | Isolate/keep optional; test safer candidate without replacing runtime | PARTIAL | Installed and candidate npm advisory reports |
| Browser origin / host | FAIL | No server-side origin/host guard | Local allowlist/reject foreign writes | PASS for tested attacks | Foreign Origin/Host rejection and local-client tests |
| Complete user auth / production security | NOT TESTED / absent | No verified user roles, TLS or sandbox | Document local boundary; no misleading production claim | PARTIAL | Route inspection; security section |
| Backup restoration | NOT TESTED | No separate restore drill | Actual source/files/PG/SQLite backups | NOT TESTED for restore | Private checkpoint files; no restore-over-production |

## Final checks and limitations

| Measured check | Result |
|---|---|
| Full final pytest suite | **421 passed, 89.35 s**, no failures/errors/skips |
| Native PostgreSQL integration cases within full suite | **14 passed**, isolated schemas in documind_test |
| Real Tesseract integration cases within full suite | **6 passed**; additional new documents exercised OCR through live HTTP |
| ML / field-rule / review / export tests | Original 36 ML, 61 rule, 38 review, 26 export cases retained and passed; additional audit regressions passed |
| Coverage scope | backend + frontend + ml in the pytest process; external application/n8n processes excluded |
| Statement coverage | **2,669/2,829 = 94.34%** |
| Branch coverage | **658/746 = 88.20%** |
| Combined coverage | **93.06%**; 160 unexecuted statements remain, so exhaustive path coverage is not claimed |
| Ruff lint / format | Passed; **140 Python files already formatted** |
| pip check / Python advisory rescan | No broken requirements / no known vulnerabilities |
| Alembic | **0006_automation_jobs (head)**; no new upgrade operations |
| Original-file/env/model/workflow checks | **41 files match; .env and original workflow/credential unchanged** |
| Startup | Real CMD manual startup and Ctrl+C cleanup passed; full automatic supervisor restart passed; API/UI/n8n HTTP 200 |
| Persistence | Exact saved OCR, ML, field, approved review and audit responses matched after full application restarts |
| Browser after restart | Dashboard displayed **52 documents**, 50 extracted, 29 waiting for field review, 6 current approvals; approved demo review remained revision 2 |

| Stored table | Before audit | Final | Changed original rows |
|---|---:|---:|---:|
| documents | 30 | 52 | 0 |
| document_reviews | 6 | 7 | 0 |
| review_events | 63 | 75 | 0 |
| automation_jobs | 8 | 12 | 0 |
| automation_events | 50 | 75 | 0 |

The 22 added fictional uploads are: the initial footer reproduction, 15 new
pipeline cases, one deliberate duplicate, one browser upload and four workflow
cases. The failed scheduler verification's three uploads were reused, not
duplicated. Only the new browser document received human decisions. Current
approval totals exclude one existing stale review; seven stored reviews do not
mean seven current approvals. The final full-stack startup also recorded actual
successful scheduled polls (for example execution 4151); empty successful polls
are not counted as document-processing evidence.

Created: AUDIT_REPORT.md, start_documind.cmd, requirements/audit.txt,
scripts/{audit_runtime,audit_preservation}.py, tests/test_audit_regressions.py,
docs/audit-{final-checks,runtime-results,model-evaluation,automation-results,
dependency-results}.json and three actual screenshots under docs/audit-screenshots/.
Modified: backend/app/main.py, services/{documents,file_validation,text_extraction,
previews,field_normalization,field_extraction}.py, frontend/app.py,
scripts/{local_stack,n8n_local,verify_automation}.py, requirements/backend.txt,
README.md and the architecture/operations/automation/verification documentation.
The exact checkpoint diff is retained privately in
data/audit-20261129/reviewed-source-diff.patch because Git cannot show ordinary
tracked-file diffs for the initially untracked project.

The final machine-readable checks provide the exact full-suite count/time,
coverage denominator, migration checks, original-data comparisons, startup and
restart results. Earlier intermediate counts (405 baseline and 420 before the
scheduler regression) are not substituted for the final run. Source/runtime
advisory output and test artifacts remain in ignored data/ unless deliberately
sanitized into the public audit reports. No original document content is exported
into this report.

The project can demonstrate real upload/OCR/ML/rules/review/export and optional
automation on prepared local services. It must be presented as a prototype with
fallible recognition/classification, English OCR data, heuristic layout handling
and unresolved production/n8n security controls. Perfect operation on arbitrary
company documents is not claimed.

## Windows startup

For the simplest local demonstration, double-click **start_documind.cmd** or run:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m scripts.local_stack --without-automation
```

This starts the preserved PostgreSQL cluster, applies Alembic, and starts the API
and Streamlit without Node/n8n. Keep the terminal open; Ctrl+C stops only owned
application children. The database stays running. Open http://127.0.0.1:8501.

For explicitly selected local automation:

```powershell
.\scripts\start_documind.ps1 -NodeExe (Get-Command node -ErrorAction Stop).Source
```

If Node is absent from the user's PATH, use a known durable Node 24 absolute path;
do not silently depend on Codex's temporary runtime. No system installation was
performed. Python CLI equivalents and independent fallback terminals remain in
docs/operations.md. API docs: http://127.0.0.1:8000/docs; optional authenticated
n8n editor: http://127.0.0.1:5678. Its editor login is not required for an already
active workflow. Allow startup warmup and verify actual jobs, not health alone.

Optional QA tools: `.\.venv\Scripts\python.exe -m pip install -r requirements/audit.txt`.
The new reproducible live audit `python -m scripts.audit_runtime` deliberately
adds named fictional uploads; it is not part of normal startup. Preserve the
backup directory privately and never copy .env.example over the current .env.
