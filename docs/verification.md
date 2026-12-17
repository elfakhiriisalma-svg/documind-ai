# Verification record



These sections are chronological. The final section records the current,

completed Milestone 6 verification; earlier missing-dependency results are historical.



## Milestone 1



Verified on **2026-10-28**, on Windows with **Python 3.14.3**, using this project's

`.venv`. These results describe checks actually executed during implementation.



| Check | Result |

| --- | --- |

| Install `requirements/dev.txt` | Passed; all pinned direct dependencies installed |

| `python -m pytest -q` | **5 passed in 0.14s**, no warnings |

| `python -m ruff check .` | Passed |

| `python -m ruff format --check .` | Passed; 17 Python files formatted |

| `python -m pip check` | Passed; no broken requirements |

| FastAPI process startup | Passed using Uvicorn on `127.0.0.1:8000` |

| Real HTTP `/health` | HTTP 200 with `{"status":"ok"}` |

| Real HTTP `/docs` and `/openapi.json` | Both HTTP 200 |

| Streamlit process startup and `/_stcore/health` | Passed on `127.0.0.1:8501`; HTTP 200 |

| Streamlit AppTest with real running API | Passed; title and connected status rendered without an app exception |

| Streamlit AppTest with simulated connection failure | Passed; unavailable status rendered without an app exception |

| Streamlit AppTest with invalid JSON shape (`[]`) | Passed; unavailable status rendered without an app exception |

| SQLAlchemy PostgreSQL engine construction | Passed without opening a connection |

| Parse `pyproject.toml` and `.streamlit/config.toml` | Passed using Python's `tomllib` |

| Git ignore rules | `.env`, `.venv/`, and `.streamlit/secrets.toml` are ignored |

| README credential setup | Tested in a temporary directory; generates two secrets and preserves existing values |



The AppTest smoke checks were executed interactively during implementation;

they are not additional committed pytest tests. Streamlit emitted its standard

bare-mode `ScriptRunContext` warning during AppTest setup; the app runs completed

without exceptions. No browser screenshot or manual browser interaction is

claimed.



## Unverified external services



Docker is not on PATH, and neither the standard system nor per-user Docker

Desktop CLI path exists on this machine. `psql` is also unavailable. Consequently:



- Docker Compose validation and container image pulls were **not run**.

- PostgreSQL startup, health check, and actual SQL connectivity were **not tested**.

- n8n startup, owner account setup, and persistence were **not tested**.



Follow the README to install/start Docker Desktop, generate private local

credentials, run `docker compose config --quiet`, and start the services.

The README includes `pg_isready` and `SELECT 1` commands for subsequent validation.

No database schema or n8n workflows are included in this milestone.



## Workspace preservation



The project folder was empty before implementation. Git resolves to the parent

Desktop repository, which already contains unrelated changes. No existing file

was overwritten, no repository was initialized inside this folder, and no files

were staged or committed. All source additions are confined to this project.

The local virtual environment and generated caches are ignored. No private

`.env` was created; the setup guide generates credentials locally when run.

The verification servers were stopped after the smoke checks; launch them using

the README commands when ready.



## Milestone 2



Verified on **2026-10-28**, with Python **3.14.3** on Windows and native PostgreSQL

**17.9**. The original health/configuration tests were retained.



| Check | Actual result |

| --- | --- |

| Full pytest suite with explicit PostgreSQL test URL | **59 passed in 11.08s** |

| Suite without a PostgreSQL test URL | **58 passed, 1 integration test skipped** |

| Ruff lint | Passed |

| Ruff format check | Passed; 37 Python files formatted |

| Install updated `requirements/dev.txt` | Passed |

| pip dependency check | Passed; no broken requirements |

| Alembic PostgreSQL offline SQL generation | Passed; native UUID and timezone-aware timestamp DDL |

| Alembic real PostgreSQL upgrade/current/check | Passed; revision `0001_create_documents`, no schema drift |

| SQLite unit-resource migration upgrade/downgrade/reapply | Passed; no `create_all()` used |

| PostgreSQL integration test | Passed with a unique schema in an isolated test database |

| Real HTTP PDF upload | HTTP 201; stored file bytes and database row verified independently |

| Streamlit real HTTP upload | Passed; PNG upload, success feedback, history, and details verified via AppTest |

| Actual FastAPI process stop/start | Both uploaded documents remained accessible |

| Actual isolated PostgreSQL process stop/start | Both records remained; API reconnected successfully |

| Real database outage | `/health` stayed HTTP 200; list/upload returned HTTP 503; failed-upload file removed |

| Git ignore rules | `.env`, default uploads, and local verification resources are ignored |

| Existing Compose configuration | File unchanged, including the n8n service |



The suite covers PDF/PNG/JPG/JPEG success, genuine content validation, forged and

mismatched formats, corrupted/truncated/empty files, encrypted/zero-page PDFs,

image decompression safeguards, oversized uploads and the exact size boundary,

pagination/order, metadata retrieval, missing IDs, malformed parameters,

transaction failures, failed rollback/cleanup, unsafe filenames, UUID collisions,

storage errors, migration parity, and frontend behavior. Streamlit tests include

selecting files and clicking the upload button against the API; they do not

insert fake success messages into the application.



### Native PostgreSQL and Docker distinction



Docker Desktop is still absent from PATH and the standard installation paths;

Docker Compose commands, image pulls, container volumes, and n8n startup were

**not verified**. The README gives Windows installation and launch steps.



Inspection found PostgreSQL binaries outside PATH under

`C:\Program Files\PostgreSQL\17\bin` and an existing `postgresql-x64-17` service

on port 5432. The Milestone 1 availability check did not discover those binaries.

This service was left running and unchanged. Real verification used separately

initialized, temporary PostgreSQL storage and credentials, bound only to

`127.0.0.1:55432`. The integration test and process smoke checks used isolated

test databases. No credentials for the existing service were guessed or changed.



The README recommends Docker host port 5433 on this machine to avoid the existing

5432 service. These native checks verify application behavior against PostgreSQL;

they do not establish that the Compose deployment works.



### Final state and remaining limits



No OCR, classification, extraction, download/delete endpoint, or n8n workflow was

implemented. No production/application database was seeded with demonstration

documents. Test documents were generated only in isolated test resources.

The filesystem and PostgreSQL are separate resources, so a sudden crash or

ambiguous commit response can still require later reconciliation; normal tested

database exceptions trigger cleanup.



The project folder was not renamed or moved. Source inspection found no unrelated

files inside `CV`; a source move appears safe if the Windows virtual environment

is rebuilt and parent Git membership is considered. No files were staged or

committed. No private project-root `.env` was created or modified.



The verification API/frontend processes and isolated PostgreSQL server were

stopped. Temporary plaintext credentials and the local smoke harness were

removed. Automatic approval review blocked recursive deletion of generated

test-database directories as "blocked by policy", so those stopped test resources

remain inside the Git-ignored `.venv`. The existing PostgreSQL service remains

running; no verification server remains on port 55432.



## Milestone 3



Verified on **2026-10-28**, on Windows with **Python 3.14.3**, **PyMuPDF 1.28.2**,

**pytesseract 0.3.13**, Pillow 13.0.0, and isolated native **PostgreSQL 17.9**.

All prior health, upload, history, and configuration tests remain in the suite.



| Check | Actual result |

| --- | --- |

| Full pytest suite with explicit PostgreSQL test URL | **120 passed, 1 skipped in 12.91s** |

| Default suite after stopping the isolated PostgreSQL server | **117 passed, 4 skipped in 11.59s** (3 opt-in PostgreSQL tests, 1 real OCR test) |

| Native OCR recognition test | **Skipped**: Tesseract executable is absent; real OCR is unverified |

| PostgreSQL extraction persistence test | Passed; text/method/date retained after application and pool recreation |

| PostgreSQL same-document concurrency test | Passed; second simultaneous request returned HTTP 409 |

| Existing PostgreSQL migration/upload test | Passed; ORM and migrated schema match |

| Legacy record migration test | Passed; Milestone 2 metadata preserved by the additive migration |

| Ruff lint and formatting | Passed; 48 Python files formatted |

| Install updated requirements and pip dependency check | Passed; no broken requirements |

| Real PostgreSQL CLI migration checks | `upgrade head`, `current`, and `check` passed at `0002_document_extraction` |

| Real HTTP multi-page digital extraction | Passed; correct page order/counts, cached response, original file unchanged |

| Independent SQL inspection | Passed; processed status, actual text, digital method, and aware timestamp persisted |

| Actual FastAPI process restart | Stored extraction remained available |

| Forced reprocessing failure through real HTTP | Prior successful fields remained unchanged; HTTP 422 indicated the failed attempt |

| Streamlit against running HTTP API/PostgreSQL | Upload, extraction button, actual text display, and download control passed via AppTest |

| Actual missing-Tesseract request | HTTP 503 with `ocr_unavailable`; failed status persisted and text remained null |

| README examples | All five Python snippets parsed; five labeled sample artifacts generated in temporary storage |

| Compose/n8n configuration | File unchanged; Docker remains unavailable and container execution is unverified |



### What was mocked and what was real



Digital PDF extraction uses real PyMuPDF in both unit and integration checks.

PNG/JPEG decoding, EXIF/grayscale/transparency preprocessing, PDF rendering,

multi-page ordering, mixed-page selection, resource limits, and transaction logic

are exercised with real libraries. Unit tests replace OCR recognition with

explicit mocks to verify the processing pipeline independently of native tools.

Timeout, language configuration, and missing-executable adapter errors are also

simulated in isolated tests.



No real OCR text recognition succeeded or is claimed. Tesseract was not found on

PATH, in standard Program Files installation locations, in the checked per-user

program directory, or in registered installed applications. Python `pytesseract`

is installed, but it does not include the native engine. The separate unmocked

English-image recognition test remains available as

`python -m pytest -m ocr_integration -q` after native installation.



The full suite also covers short digital text (including one letter/digit),

Unicode heuristic cases, paragraph/page separation, scanned and mixed PDFs,

blank successful results, corrupted/encrypted PDFs, missing sources, safe storage

paths, pixel/page/text/time limits, cached/forced requests, failed-reprocess and

database rollback preservation, response schemas, and Streamlit success/error

behavior. No extracted document content is emitted by application logs.



### Environment preservation and remaining limits



Real PostgreSQL checks used a newly initialized temporary cluster on port 55432,

unique test schemas, and a separate smoke-test database. The existing native

PostgreSQL service on 5432 was neither reconfigured nor stopped. No credentials

for that service were assumed. A temporary API process used dedicated test

settings and was stopped after verification. The isolated cluster was also

stopped; test data/log directories remain inside Git-ignored `.venv`.

Temporary plaintext credentials and the process smoke harness were removed.



No user documents were deleted, replaced, or seeded with generated text. The

project folder was not moved or renamed. No files were staged or committed,

and no private project-root `.env` was created or changed.



Tesseract installation and English recognition accuracy remain unverified.

After installation, run the real OCR test and try the README image, scanned-PDF,

and mixed-PDF samples. Docker Compose/n8n runtime checks also remain unverified.

Processing is synchronous, with one active extraction per API process, bounded

pages/pixels/output, hard OCR subprocess timeouts, and a cooperative overall

deadline. Native PDF parsing/rendering is not an interruptible OS sandbox.

Complex layouts, poor/rotated scans, and pages combining digital text with image

regions remain documented limitations. No classification, structured extraction,

LLM integration, Celery, Redis, or workflow automation was added.



## Milestone 3 — real OCR verification completed



Verified on **2026-10-28**. This follow-up closes the native OCR verification gap

documented above. No classification or Milestone 4 feature was implemented.



### Installation and local configuration



Tesseract was absent from PATH, standard installation locations, and the checked

installation registry. WinGet was available as version `1.29.380`. Its package

metadata identified `UB-Mannheim.TesseractOCR` version `5.4.0.20240606`, the UB

Mannheim GitHub installer, and its checksum. The user explicitly approved this

system-level installation before it ran:



```powershell

winget install --id UB-Mannheim.TesseractOCR --exact --version 5.4.0.20240606 --source winget --silent --accept-package-agreements --disable-interactivity

```



WinGet verified the installer hash and reported success. The executable was then

run successfully; installation was not inferred from package-manager output alone:



- Executable: `C:\Program Files\Tesseract-OCR\tesseract.exe`.

- Actual engine version: **5.4.0.20240606**, Leptonica **1.84.1**.

- Available language data: **eng**, **osd**; OCR configured for **eng**.

- Python **3.14.3**, pytesseract **0.3.13**, Pillow **13.0.0**, PyMuPDF **1.28.2**.



There was no existing project-root `.env`. It was created from `.env.example`,

then configured with the verified executable path, English, and newly generated

private local credentials. No pre-existing credentials were overwritten, and no

secrets were printed or committed. Configuration is private and ignored by Git.



### Real OCR samples and measured accuracy



`scripts/verify_ocr.py` generates five labeled synthetic documents using a readable

Arial font, black text on white, and 150-DPI images. These contain known ground

truth including `INV-2026-001`, `Atlas Technologies`, `28/10/2026`, and `2500 MAD`.

The multi-page scan contains two image-only pages. The mixed PDF contains a

single directly extractable cover page followed by a scanned invoice page.



Every OCR page was recognized by the actual Tesseract process. No API or OCR

mock was used for the benchmark or the application flow below.



| File | Method | Pages / OCR pages | Normalized CER | Raw CER | Standalone duration | Persisted API processing duration |

| --- | --- | --- | --- | --- | --- | --- |

| `invoice.png` | ocr | 1 / 1 | 0% | 2.0619% | 0.889 s | 0.267 s |

| `invoice.jpg` | ocr | 1 / 1 | 0% | 2.0619% | 0.402 s | 0.371 s |

| `scanned-invoice.pdf` | ocr | 1 / 1 | 0% | 2.0619% | 0.521 s | 0.339 s |

| `multiple-scans.pdf` | ocr | 2 / 2 | 0% | 1.4778% | 0.938 s | 0.641 s |

| `mixed-invoice.pdf` | mixed | 2 / 1 | 0% | 1.4815% | 0.504 s | 0.329 s |



CER is Levenshtein substitutions + insertions + deletions divided by reference

characters. Normalization collapses whitespace only: letter case, punctuation,

dates, references, and numbers remain significant. Raw CER reflects Tesseract's

additional paragraph spacing. No expected invoice phrases were missing.



The mixed PDF's digital cover and actual OCR page were measured separately:

**both had 0% normalized CER**. Directly extracted text is not counted as an OCR

page, and its accuracy is not substituted for OCR accuracy. The raw reference,

recognized text, counts, and timings are in

[`ocr-verification-results.json`](ocr-verification-results.json).

Regenerable samples and individual `.expected.txt` / `.actual.txt` outputs are

retained under the Git-ignored `data/ocr-verification/` directory.



Durations vary between runs; standalone cold/warm processing and the later API

run are recorded separately. Zero normalized CER applies to these five clean

synthetic cases, not to arbitrary production documents or OCR layout fidelity.



### Complete application and database verification



The pre-existing native PostgreSQL Windows service on port 5432 remained running

and untouched. A dedicated local PostgreSQL **17.9** cluster was initialized at

`data/postgres`, bound to `127.0.0.1:55432`, with:



- `documind` for this application's persistent local records.

- `documind_test` for integration-test schemas.

- Password authentication and generated credentials stored only in private `.env`.



Alembic `upgrade head`, `current`, and `check` passed at

`0002_document_extraction`; no schema drift was detected.



All five sample files passed this actual flow:



1. Streamlit file selection and Upload button via AppTest.

2. Real HTTP multipart request to a running FastAPI process.

3. Existing file format/size validation and unchanged original-file storage.

4. PostgreSQL document metadata persistence.

5. Extract Text button and real Tesseract/PyMuPDF processing.

6. PostgreSQL text/method/page counts/status/UTC-date persistence.

7. Streamlit history and exact extracted-text display.



An independent psycopg SQL query checked every saved result. Cached requests

returned the same extraction date and indicated a cached result. The backend

process was stopped and replaced with a new process; every stored response

remained identical. A fresh Streamlit AppTest session displayed stored text

after that restart. Streamlit server health was also checked at port 8501.

These were automated UI interactions against live HTTP servers, not a claim of

manual browser testing.



The five clearly named `ocr-verification-*` uploads/results are retained in the

application database for inspection. They are genuine synthetic-document uploads,

not fabricated history entries. Originals were unchanged. The machine-readable

application results include their UUIDs and verification flags.



### Final checks and outcome



| Check | Actual result |

| --- | --- |

| Full pytest suite with PostgreSQL test URL configured | **132 passed in 14.80 s; no skips** |

| Separate real OCR integration selection | **6 passed** |

| Ruff lint | Passed |

| Ruff formatting | Passed; 51 Python files formatted |

| pip check | Passed; no broken requirements |

| CER/normalization metric tests | Passed; edits, case sensitivity, whitespace, and separate mixed-page metrics |

| Git privacy/staging checks | `.env`, data, and uploads ignored; nothing staged or committed |



No production OCR, PDF-handling, database, or frontend issue was reproduced, so

the existing processing services and architecture were preserved. Added source

is limited to the repeatable benchmark utility, expanded real OCR/metric tests,

and documentation/results.



The temporary API/frontend verification processes were stopped. The dedicated

native database remains running and retains the five samples; it can be started

after a reboot with the README's `pg_ctl` command. The native installer remains

installed. Docker/n8n execution is still unverified and is not required for this

configured native PostgreSQL/OCR application. Existing synchronous/resource and

real-world scan-quality limitations remain; no Milestone 4 work was started.



## Milestone 4 — trained local ML classification completed



Verified **2026-10-30**, Windows, Python **3.14.3**, native PostgreSQL **17.9** at

127.0.0.1:55432, Tesseract **5.4.0.20240606** with eng/osd. Docker was not used.

scikit-learn **1.9.1** and skops **0.16.0** were installed in the existing virtual

environment. The private `.env`, database credentials, original OCR verification

documents and existing PostgreSQL service on 5432 were not changed.



Inspection covered models, routers, extraction engine/coordinator, schemas,

migrations, configuration, Streamlit HTTP/UI components and existing tests. No

labeled dataset existed. A new explicitly synthetic bilingual corpus was authored

separately from uploads: 120 texts, 24 in each of five categories, 60 English/60

French. The group-aware split keeps bilingual template families together:

80 training, 20 validation and 20 test. Eight separate validation and eight final

unknown/ambiguous probes are not used in model fitting. The TF-IDF vocabulary is

fitted only on training text; no final-test tuning was performed.



### Actual training and evaluation



Pipeline: shared conservative normalization → TF-IDF (word 1–2 grams) → Logistic

Regression. Current local artifact **tfidf-lr-6bf19357851cc972**. The model and

decision-policy parameters were fixed before final evaluation. Validation chose

threshold **0.35** using documented known-acceptance/unknown-rejection utility.



| Measurement | Actual result |

| --- | --- |

| Final known test | 20 texts, four per category, ten independent template families |

| Raw accuracy | 1.000 |

| Macro precision / recall / F1 | 1.000 / 1.000 / 1.000 |

| Each class precision / recall / F1 | 1.000 / 1.000 / 1.000, support 4 |

| DummyClassifier most-frequent accuracy / macro F1 | 0.200 / 0.0667 |

| Confusion matrix | 5×5 diagonal with four in each diagonal cell; zero elsewhere |

| Selective known decisions | 19/20 accepted, 95% coverage, 19/19 correct; one unfamiliar-vocabulary review |

| Final unknown/ambiguous probes | 7/8 rejected; French tectonics passage accepted as other at 47.52% |



These results demonstrate a functional **synthetic-data prototype**, not real-world

accuracy. The tiny test set, translated pairs, obvious category terms, clean text

and authored writing style limit inference. Uncalibrated probabilities and weak

vocabulary/margin checks cannot reliably detect all unknowns. The full measured

confusion matrix, all held-out predictions, validation candidates, groups/IDs,

dependencies and dataset SHA-256 are in

[classification-evaluation.json](classification-evaluation.json). Metric meanings,

per-class examples, trust boundaries and commands are in

[classification.md](classification.md) and the [dataset card](../datasets/README.md).



### Native database and data preservation



The dedicated cluster was initially stopped with a stale prior PID file. Its

existing pg_ctl command restarted it and PostgreSQL completed automatic recovery

before reporting ready. No database was reinitialized, and credentials were not

overwritten. Five existing document rows, every existing column value and source

file SHA-256 were recorded before migration in ignored local data.



`alembic upgrade head`, `current` and `check` passed at

**0003_document_classification** with no schema drift. The migration only adds

nullable classification columns. After application testing, a direct SQL/file

audit confirmed **all five prior rows and files unchanged**, with exactly two new

synthetic verification uploads, for seven total records. No records were deleted.

The dedicated native database remains running; API/Streamlit verification children

were stopped. No Git staging or commits were performed.



### Real end-to-end verification



Executed `python -m scripts.verify_classification`. Streamlit **AppTest controls**

uploaded actual generated PNG bytes to the real HTTP Uvicorn process, clicked

Extract Text, then Classify Document. Real file validation, UUID storage, native

Tesseract OCR, trained sklearn prediction, SQLAlchemy/PostgreSQL persistence and

Streamlit result/history display all ran. No OCR, model, API, database or HTTP

mock was used in this verification. A separate actual Streamlit server health

check passed. This is automated UI verification, not a manual browser session.



| Real uploaded sample | OCR pages | OCR duration | Normalized CER | ML result | Confidence estimate |

| --- | ---: | ---: | ---: | --- | ---: |

| m4-verification-invoice.png | 1 | 0.3939 s | 0% | invoice / classified | 67.119% |

| m4-verification-certificate.png | 1 | 0.5015 s | 0% | certificate / classified | 65.995% |



The invoice is document `7d773fd1-7737-4ab3-b8e9-9ecac075d41f`; the certificate is

`d348e708-31e5-4ed1-bda2-c2503ecc5764`. Both are fictional English clean scans.

Original bytes and OCR text were unchanged after classification. Direct SQL

checks confirmed category, probability, UTC timestamp and extracted text. History

and confidence/model/date displays matched actual API responses. Uvicorn was

terminated and restarted with a different PID; both stored text and classification

responses were identical afterward. Cached POSTs and a fresh Streamlit session

also displayed the persisted result. Full measured results and restart PIDs are

in [classification-verification.json](classification-verification.json); generated

files/logs are under ignored `data/classification-verification`.



### Automated checks



| Check | Actual result |

| --- | --- |

| Full pytest with explicit native PostgreSQL test URL | **196 passed in 59.40 s; no skips** |

| Dedicated ML training/inference/artifact/preprocessing selection | **36 passed in 6.59 s** |

| PostgreSQL selection (`-m integration`) | **7 passed, 189 deselected in 11.64 s** |

| Real OCR selection (`-m ocr_integration`) | **8 passed, 188 deselected in 11.50 s** |

| Ruff lint | Passed |

| Ruff format check | Passed (69 files reported by Ruff) |

| pip check | No broken requirements found |

| Real native migration / schema parity | Passed |

| Ignored sensitive/runtime files and empty project staging area | Verified |



The selections overlap the full suite and are not additional unique tests. All

132 prior tests remain. New coverage includes bilingual preprocessing, dataset

validation/group leakage, deterministic real training and held-out inference for

all five classes, trusted skops loading/tampering/dependency mismatch, unknown and

insufficient text, endpoint contracts, caching, reclassification, model/DB

failures, rollback/preservation, changed-text invalidation, UI warnings/display,

migration upgrade/downgrade preservation, native SQL durability and concurrent

classification/extraction row locks. Two PostgreSQL tests use real Tesseract plus

trained ML on invoice/certificate images. Focused tests do not train runtime API

requests; their trusted temporary model is fitted by the offline trainer fixture.



An initial new UI assertion selected the first metric (the existing OCR method)

instead of the confidence metric. The test now selects it by label; no production

UI error was found. Streamlit AppTest emits a benign missing ScriptRunContext

bare-mode warning. Ruff formatting issues in new source were corrected. No

unresolved application/test errors remain. Docker/n8n remain unverified and are

not dependencies for this milestone's native verification. French native OCR

still requires separately installed fra data, and the synthetic ML model needs

real annotated data/calibration before practical accuracy claims.



### Reproduce the final checks in PowerShell



Use the README cluster-start commands first. No credentials are printed here:



```powershell

Set-Location 'C:\Users\ilyas\Desktop\CV'

$env:TEST_DATABASE_URL = @'

from backend.app.core.config import get_settings

print(get_settings().database_url.set(database="documind_test").render_as_string(hide_password=False))

'@ | .\.venv\Scripts\python.exe -

.\.venv\Scripts\python.exe -m pytest -q

.\.venv\Scripts\python.exe -m pytest tests/test_ml.py -q

.\.venv\Scripts\python.exe -m pytest -m integration -q

.\.venv\Scripts\python.exe -m pytest -m ocr_integration -q

.\.venv\Scripts\python.exe -m ruff check .

.\.venv\Scripts\python.exe -m ruff format --check .

.\.venv\Scripts\python.exe -m pip check

$env:TEST_DATABASE_URL = $null

```



The optional live verification command requires free ports 8000/8501 and

deliberately creates two more synthetic uploads each run:



```powershell

.\.venv\Scripts\python.exe -m scripts.verify_classification

```



### Source changes



Created: `ml/{__init__,preprocessing,dataset,model,artifacts}.py`;

`datasets/{README.md,synthetic_documents.jsonl,abstention_challenges.json}`;

`models/README.md`; `scripts/{train_classifier,verify_classification}.py`;

`backend/app/schemas/classification.py`; `backend/app/services/classifications.py`;

`backend/migrations/versions/0003_document_classification.py`;

`frontend/classification.py`; `tests/test_ml.py` and

`tests/test_classification_{api,frontend,postgres}.py`;

`docs/{classification.md,classification-evaluation.json,classification-verification.json}`.



Modified: `.env.example`, `.gitignore`, `requirements/backend.txt`, `README.md`,

`docs/architecture.md`, `docs/verification.md`, `backend/app/core/config.py`,

`backend/app/models/document.py`, `backend/app/schemas/document.py`,

`backend/app/api/routes/documents.py`, `backend/app/services/extractions.py`,

`backend/app/main.py`, `frontend/api.py`, `frontend/app.py`, `tests/conftest.py`,

`tests/test_migrations.py`. Existing OCR engine and verification documents were

not changed. Generated ignored model artifacts contain the local pipeline,

metadata, evaluation and current manifest. No Milestone 5 work was implemented.



## Milestone 5 — structured information extraction completed



Verified **2026-10-30**, Windows/Python 3.14.3, native PostgreSQL 17.9 at

127.0.0.1:55432, actual Tesseract 5.4.0.20240606 (eng/osd), and the existing

tfidf-lr-6bf19357851cc972 classifier. The [implementation plan](milestone5-plan.md)

was recorded before implementation. No new dependency, model download, NER/LLM

model, classifier retraining, correction persistence or n8n workflow was added.



Implemented optional invoice/contract/certificate/form fields, bilingual

label/context rules, conservative dates/Decimal money/currencies, genuine saved

text evidence and offsets, missing/ambiguity review, separate JSONB persistence,

cache/reprocessing, dependency invalidation, safe transactions/NOWAIT locks,

POST /extract-fields and GET /fields, Streamlit tables/warnings/version/date and

JSON download. Existing raw text and classification panels remain intact. This

field stage is rule-based; the existing classifier is the ML component.



### Actual synthetic evaluation



Created 12 development and 20 separate final documents, without modifying the

classification dataset or original verification uploads. Final distribution is

four each invoice/contract/certificate/form, two other and two unknown. Of the

16 specialized examples, four are French and twelve English. The final examples

were used to report results, not add rules for their missed prose/unfamiliar labels.



| Category | Documents | Precision | Recall | F1 | Exact field match |

| --- | ---: | ---: | ---: | ---: | ---: |

| invoice | 4 | 100% | 100% | 100% | 100% |

| contract | 4 | 100% | 88.46% | 93.88% | 90.63% |

| certificate | 4 | 100% | 83.33% | 90.91% | 87.50% |

| form | 4 | 100% | 88.89% | 94.12% | 90.00% |

| overall | 16 | 100% | 91.01% | 95.29% | 92.86% |



Counts: **81 TP, 0 FP, 8 FN, 23 TN**, 112 applicable schema slots. Null handling

was **23/23**, exact match **104/112**. Nulls never count as extracted TP. Money

uses Decimal equivalence, dates ISO, other strings exact case/accents; lists and

dictionaries require strict whole-field matches. The four other/unknown probes

returned no specialized data; unknowns required review. The final pure-rule run

took **0.02236 seconds** across 20 documents, excluding OCR/HTTP/SQL. Development

matched all 84 annotated slots (60 TP, 24 TN).



Eight misses remain: prose contract signing date/amount/currency (3), prose

certificate issuer/recipient/date (3), unfamiliar form applicant/submission labels

(2). These results **do not demonstrate real-world accuracy** or combined OCR/ML

generalization. The benchmark uses annotated categories to isolate field rules.

All annotations, actual outputs, errors, hashes, metric definitions and timings

are in [the final report](field-extraction-test-evaluation.json),

[dataset card](../datasets/field_extraction/README.md), and

[information-extraction.md](information-extraction.md).



### Actual live end-to-end verification



Executed `python -m scripts.verify_fields`: Streamlit AppTest controls → live

HTTP FastAPI validation/file storage → PostgreSQL → real Tesseract → existing

trained ML → field rules → JSONB → Streamlit field/evidence display and JSON

download component. No mocked HTTP, OCR, classifier or database was used.

A separate real Streamlit server health check also passed. This is automated UI

verification, not manual browser interaction. Development samples are explicitly

functional checks, not independent accuracy evaluation.



| Uploaded sample | OCR method/pages | Normalized OCR CER | ML estimate | Fields status | Field duration |

| --- | --- | ---: | ---: | --- | ---: |

| dev-invoice-en.png | ocr / 1 | 0% | invoice 74.09% | extracted | 0.01010 s |

| dev-invoice-en.pdf (image-only) | ocr / 1 | 0% | invoice 74.09% | extracted | 0.00054 s |

| dev-certificate-en.png | ocr / 1 | 0% | certificate 63.13% | extracted | 0.00146 s |

| dev-contract-en.png | ocr / 1 | 0% | contract 47.84% | extracted | 0.00187 s |

| dev-form-en.png | ocr / 1 | 0% | form 42.14% | extracted | 0.00125 s |

| dev-form-blank.png | ocr / 1 | 11.45% | form 46.37% | needs_review | 0.00034 s |



Every case matched all annotated top-level fields, including nulls. OCR omitted

underscore placeholders in the blank form; fields stayed null and review warnings

were displayed. The scanned PDF actually used Tesseract, not direct extraction.

Checks confirmed exact evidence spans, SQL JSONB values/UTC timestamps, original

file bytes, unchanged OCR/classification responses, and UI field/JSON controls.

The frontend test also checked actual UTF-8 JSON bytes supplied to Streamlit's

real download component against the persisted API response.



Uvicorn was stopped/restarted with a different PID. All six stored fields,

upstream results and cached POSTs were unchanged afterward. A fresh Streamlit

session displayed saved data. [Live results](field-extraction-verification.json)

contain UUIDs, source OCR text, probabilities, structured JSON/evidence, ground

truth comparisons, timings and restart PIDs. Generated files/logs remain ignored

under data/field-verification.



### PostgreSQL and preservation



`alembic upgrade head`, `current` and `check` passed at

**0004_structured_fields**, with no schema drift. Native integration tests

confirmed the JSONB column, lossless date/Decimal strings, aware timestamps and

durability across pool/application restart. A concurrent field request blocks

other field/OCR/classification attempts with 409 through PostgreSQL NOWAIT locks.



All seven existing rows/column values and file SHA-256 were recorded privately

before migration. Final direct SQL/file comparison confirmed **all seven records

and files unchanged**. Six new named synthetic uploads make **13 application

records**. Hashes also confirmed unchanged private .env, classification dataset,

abstention probes, model manifest and OCR engine. See

[preservation audit](field-extraction-preservation.json). No credentials were

overwritten, records deleted, Git staging or commits performed. PostgreSQL remains

running; the verification API/Streamlit processes were stopped.



### Final checks



| Check | Actual result |

| --- | --- |

| Entire pytest suite with native TEST_DATABASE_URL | **284 passed in 77.94 s; no skips** |

| Native PostgreSQL selection | **9 passed, 275 deselected in 10.05 s** |

| Real OCR selection | **8 passed, 276 deselected in 5.85 s** |

| New rule/schema/normalization/evidence/metric tests | **61 passed** |

| New field API tests | **20 passed** |

| New Streamlit field tests | **4 passed** |

| Live HTTP/OCR/ML/SQL/UI field cases | **6 passed**, restart verified |

| Field evaluation | 20 final measured documents, report retained |

| Ruff lint / format | Passed |

| pip check | No broken requirements found |

| Alembic upgrade/current/check and schema parity | Passed |

| Existing regressions | All 196 preserved and passing |



Selections overlap the full suite. The 88 new pytest cases cover schemas,

English/French date/money normalization, evidence, missing/conflicting values,

all four strategies, unknown/other/conflicting headings, API/cache/reprocessing,

sanitized processing/DB failures and rollback, stale source dependencies,

PostgreSQL durability/concurrency, migration preservation, UI and actual JSON

download bytes. The full JUnit output is ignored data/milestone5-pytest.xml.



Ruff issues in new source were corrected. No production failure occurred in the

six live flows. AppTest emits the same benign bare-mode ScriptRunContext warning.

Remaining limitations include the eight missed final fields, small synthetic

data, incorrect classification propagation, multiline/layout extraction,

unsupported labels/currencies and OCR corruption. French text rules work, but

French scans need separately installed language data. Docker/n8n remain

unverified and were not needed. No Milestone 6 work was started.



### Files and commands



Created: backend/app/schemas/fields.py;

backend/app/services/{field_extraction,field_normalization,field_state,structured_fields}.py;

backend/migrations/versions/0004_structured_fields.py; frontend/fields.py;

scripts/{evaluate_fields,verify_fields}.py;

tests/{test_field_extraction,test_fields_api,test_fields_frontend,test_fields_postgres}.py;

datasets/field_extraction/{README.md,development.json,test.json};

docs/{milestone5-plan.md,information-extraction.md,field-extraction-examples.json,

field-extraction-development-evaluation.json,field-extraction-test-evaluation.json,

field-extraction-verification.json,field-extraction-preservation.json}.



Modified: backend/app/models/document.py, backend/app/services/classifications.py,

backend/app/services/extractions.py, backend/app/api/routes/documents.py,

backend/app/main.py, frontend/api.py, frontend/app.py, tests/test_migrations.py,

README.md, docs/architecture.md and docs/verification.md. Requirements, private

configuration and classifier parameters/artifacts were not changed.



The complete updated source tree is in README.md. Exact PowerShell commands for

setup/migrations, evaluation, full/native tests, live verification, application

launch and API use are in [information-extraction.md](information-extraction.md).



## Milestone 6 — human review, corrections and data export completed



Verified **2026-10-30**, Windows/Python 3.14.3, native PostgreSQL 17.9 at

127.0.0.1:55432, actual Tesseract 5.4 and the existing published classifier/rule

extractor. No dependency, published model retraining, n8n workflow or folder move

was introduced. The pre-implementation design is in milestone6-plan.md.



### Implementation and storage



Migration **0005_human_reviews** adds document_reviews and review_events.

Machine Document.fields_payload/OCR remain untouched. Review generations retain

immutable machine JSONB and separate human decisions/values, revision/status,

source hash and UTC dates. Events append previous/new field state, workflow

actions, notes and revision in the same transaction. No fake reviewer identity is

recorded; attribution remains unavailable without authentication.



GET is read-only; all fields initially unreviewed. PATCH explicitly saves drafts.

Confirm, correct, clear and unresolved are distinct. Approval requires explicit

resolution of all fields and currency for monetary values; genuinely absent

optional fields can be confirmed null. Approved reviews require reopening before

editing. Shared Document locks and expected revisions reject concurrent/stale

writes. First-save source fingerprints also protect revision 0 from changed

machine results. Stale generations/history persist, but their corrections never

replace current machine values. Failed upstream reprocessing retains valid reviews.



JSON/CSV exports are generated by the backend, explicitly labeling machine/draft/

approved values and provenance. approved=true rejects stale/unapproved reviews.

JSON preserves decimal strings/nulls/nested values; CSV uses UTF-8 BOM, fixed

columns, quoted cells, safe formula prefixes and text-prefixed monetary strings.

No original file bytes, filesystem paths or credentials are exported. Details,

limitations, API schema and exact commands are in [human-review.md](human-review.md).



### Real four-category application verification



Executed `python -m scripts.verify_review` with actual Streamlit AppTest forms,

live HTTP FastAPI, native Tesseract, the existing ML classifier, rule extraction,

SQL review/audit storage and backend export files. No OCR/ML/HTTP/DB result was

mocked. A real Streamlit server health check also passed. This is automated UI

verification, not manual browser/Excel testing.



| New fictional document | Human action | Result | Audit events |

| --- | --- | --- | ---: |

| Invoice PNG | Correct total 2400.00 → 2450.00 | explicitly approved, revision 2 | 12 |

| Certificate PNG | Correct recipient Omar Vale → Omar Valé | explicitly approved, revision 2 | 9 |

| Scanned contract PDF | Confirm absent optional expiration_date as null | explicitly approved, revision 2 | 11 |

| Blank form PNG | Mark applicant_name unresolved | needs_review, revision 1; approval rejected | 7 |



The scanned PDF actually used Tesseract. Each flow displayed machine values,

explicitly submitted a review form, attempted approval and displayed JSON/CSV

downloads backed by real HTTP bytes. Files were saved and parsed back from disk:

corrected amount/name, UTF-8 accent, optional null and unresolved state matched

expectations. The form was intentionally **not** approved, and approved-only

export returned 409. Invoice/certificate/contract exported human_approved; form

exported review_draft, never verified data.



Direct SQL confirmed separate machine/human values, immutable machine snapshots,

aware timestamps, audit event counts and unchanged source files/OCR text. The API

was restarted with a different PID; reviews, machine data, history and effective

export values survived. A fresh Streamlit session loaded saved review state.



During implementation review, a first-draft race was identified: revision 0 could

otherwise refer to a changed extraction. An additional source fingerprint guard

was added and covered by regression tests. The first UI test's explicit AppTest

rerun discarded unsent form edits; the test now re-enters them before submission

while still verifying no implicit database save. No production correction was

needed for that test-harness behavior.



### Additional real first-save source-guard verification



Executed `python -m scripts.verify_review --source-guard-only` on a fifth new

invoice, again through real OCR/ML/fields/HTTP and Streamlit. It opened revision 0,

reprocessed fields, then submitted the old source fingerprint. The API returned

**409** and revision stayed **0**, with no saved review. A refreshed form saved

the correction, explicitly approved it, and produced JSON/CSV read back from disk.

Another API restart preserved approval. All four main results were rechecked on

the final backend, and the 17 prior documents plus 43 existing review/event rows

were unchanged during this extra scenario.



Full measured results, actual reviews/history/exports and guard assertions are in

[human-review-verification.json](human-review-verification.json). Representative

JSON/CSV bytes were copied unchanged to docs/examples/review-{category}.{json,csv}

for invoice, certificate, contract and form. Generated logs/files remain ignored

under data/review-verification.



### Native PostgreSQL and preservation



Native tests verified JSONB review snapshots, independent human values, audit

durability, aware timestamps, approved export after application/pool restart,

simultaneous requests and stale revision rejection. Old approved generations

remain stored after explicit source reset; the new generation is unreviewed.

Migration upgrade/current/check passed at **0005_human_reviews**, with no drift.



All **13** pre-existing document rows, every machine column value and original

file hash were recorded before migration and confirmed unchanged afterward.

Private .env, published model manifest/dataset, OCR engine and field engine hashes

also remain unchanged. Final application counts: **18 documents, 5 reviews,

51 audit events** (five new verification uploads). No historical corrections or

original records/files were deleted. See [preservation audit](human-review-preservation.json).

PostgreSQL remains running; verification API/Streamlit processes were stopped.

No Git staging or commits occurred.



### Final automated results



| Check | Actual result |

| --- | --- |

| Full pytest with native TEST_DATABASE_URL | **354 passed in 82.58 s; no skips** |

| Focused PostgreSQL integration selection | **12 passed, 342 deselected in 31.52 s** |

| Existing regression tests | All **284** retained and passing |

| New review/export/UI/native tests | **70** included in full suite |

| Real four-category workflow | 4 passed; 3 approved + 1 intentionally unresolved |

| Additional live first-save guard | Passed; 409 on old source, approval/export after refresh |

| Actual JSON/CSV files parsed back | Passed |

| Ruff lint / formatting | Passed |

| pip check | No broken requirements found |

| Alembic upgrade/current/check and parity | Passed |



The selections overlap the full suite. Tests cover read-only opening, all field

states, optional absence, notes, Unicode/dates/Decimal validation, strict keys,

arrays/dictionaries, explicit approval/reopen, history, rollback, concurrency,

revision/source conflicts, all upstream invalidation/failure paths, stale

generation preservation, JSON/CSV semantics, formula/control/full-width inputs,

UTF-8/large monetary precision, UI errors, no auto-save, and actual backend bytes

supplied to Streamlit downloads. Full JUnit is ignored data/milestone6-pytest.xml.



No unresolved application/test errors remain. AppTest's benign bare-mode

ScriptRunContext warning persists. Authentication, real identity attribution,

tamper-resistant DB audit permissions, bulk exports and production access controls

remain limitations. Approval records a human decision, not objective correctness.

CSV spreadsheet behavior can vary after saving/reopening; JSON is canonical.

No manual Excel formula execution was tested. Existing synthetic OCR/ML/rule

generalization limits remain. No Milestone 7 work was started.



### Files created and modified



Created: backend/app/models/review.py; schemas/{review,export}.py;

services/{reviews,review_validation,exports}.py; api/routes/reviews.py;

backend/migrations/versions/0005_human_reviews.py; frontend/review.py;

scripts/verify_review.py; tests/{test_reviews,test_exports,test_review_frontend,

test_review_postgres}.py; docs/{milestone6-plan.md,human-review.md,

human-review-verification.json,human-review-preservation.json}; and eight

docs/examples/review-{invoice,certificate,contract,form}.{json,csv} exports.



Modified: backend/app/models/__init__.py, backend/app/api/router.py,

backend/app/main.py, frontend/api.py, frontend/app.py, README.md,

docs/architecture.md, docs/verification.md and the stage-scope note in

docs/information-extraction.md. No machine model columns, OCR/field engine,

published classifier or dependencies were changed. The complete updated tree is

in README.md; exact setup/migration/test/API/launch commands are in human-review.md.



## Milestone 7 — recovery and real n8n verification (31 October 2026)



Resumed the saved implementation after an unexpected Windows shutdown. No reset,

checkout, staging, commit, cluster recreation or model retraining was performed.

Git's parent repository is Desktop; CV remains an untracked project directory,

and unrelated Desktop working-tree changes were left alone.



### Recovered state and preservation



Inspected the existing automation model/migration, auth/router/service, Streamlit

controls and 22 initial tests. The native PostgreSQL 17.9 cluster in data/postgres

was stopped. After confirming .env targets 127.0.0.1:55432/documind, pg_ctl started

that same cluster and PostgreSQL performed WAL crash recovery. Revision 0006 was

already applied; no database/data directory was deleted or recreated.



Queried counts before new uploads were **20 documents, 5 reviews, 51 events**.

Every original row matched the private pre-M7 snapshot, including all OCR text,

machine metadata, human corrections and audit values. All 20 original upload

SHA-256 hashes matched. The published model pointer, synthetic dataset, OCR

engine and field-extraction engine matched the saved M6 hashes. The existing

published classifier was used unchanged. pytest trains its existing isolated

temporary model fixtures; it does not publish over the application model.



After verification: **24 documents, 5 reviews, 51 events, 4 automation jobs**.

The four added files are clearly named m7-synthetic-* PNG test uploads. All

original rows/files/artifacts still match. No review or audit row was created,

changed, deleted or automatically approved by the worker. .env's existing values

were preserved; missing automation/runner secrets were generated privately.

Private-secret scanning found no actual configuration values in nonignored

source text. .env and both application/n8n runtime stores remain Git-ignored.



### n8n installation and actual workflow



Docker remains unavailable. Existing Node **24.22.1** is compatible with n8n

**2.45.7** (its package requires Node >=24). The interrupted npm installation was

partial: a version command alone worked but was insufficient evidence. Repairing

the same ignored data/n8n-runtime directory completed with local npm **12.2.1**.

No global installation, Windows service/PATH change or system-level dependency

installation was made.



Real startup revealed npm 12 had blocked sqlite3's lifecycle hook. Explicitly

approving only that dependency and rebuilding installed its native **SQLite

3.44.2** binding. isolated-vm loaded successfully without disabling sandboxing.

Setup now waits for /healthz/readiness, since /healthz responds during migrations.

The external task-runner broker uses its own generated secret and loopback bind;

this workflow needs no Code nodes or attached runner. Native npm deployment emits

an upstream deprecation warning and is an academic 2.x fallback, not a recommended

production deployment. Cold startup was slow; the final setup completed.



The real n8n owner/credential store is preserved under data/n8n-home/.n8n.

The import CLI stored encrypted Header Auth credentials; the secret-free JSON

was imported and published as DocuMindAutomaticM7. Real scheduled executions:



| Execution | Actual outcome |

|---|---|

| **1**, trigger, success | Polled, claimed and processed invoice, certificate and unknown |

| **7**, trigger, success | OCR checkpoint saved; deliberately missing model caused retry_pending |

| **15**, trigger, success | After API/n8n restart, attempt 2 classified, extracted fields and completed |



Node-level execution data confirms Extract text, Classify document and completion

for all three initial jobs. Extract fields executed only for invoice/certificate,

never unknown. API access logs and direct PostgreSQL queries independently

confirm the stage requests and persisted outputs. Empty scheduled polls are

also stored. Execution 14 was an in-flight metadata-only poll marked crashed by

the intentional worker shutdown; no job was lost. Do not confuse n8n's successful

orchestration status with the business state: execution 7 intentionally saved a

retry rather than falsely completing its job.



### Real application results



Streamlit AppTest used live HTTP without mocked requests to upload PNGs, choose

Automatic Processing, queue and refresh/display backend-confirmed statuses.

A separate live Streamlit server health endpoint was checked. Invoice and

certificate review forms remained explicit; unknown documents correctly have

no structured field-review schema. A verification assertion initially assumed

that schema existed for unknown documents; the script was corrected and reused

the existing three uploads instead of duplicating them. No processing engine

change was needed.



| Synthetic case | Real OCR seconds | Pages/OCR pages | ML result | Job outcome |

|---|---:|---|---|---|

| Invoice | 1.859 | 1/1 | invoice | ready_for_review, attempt 1 |

| Certificate | 0.484 | 1/1 | certificate | ready_for_review, attempt 1 |

| Unknown | 0.473 | 1/1 | unknown | needs_review; no fields |

| Recovery invoice | 0.775 | 1/1 | invoice | ready_for_review, attempt 2 |



Times above are persisted OCR-stage durations, not complete queue/wall times.

All use actual Tesseract recognition, not direct digital extraction or mocks.

The recovery job remained pending through an API restart with n8n stopped; it

then saved OCR, hit model_missing, and resumed after API/n8n restart. Its exact

extracted_at timestamp was unchanged, confirming the saved OCR checkpoint was

reused. The normal review UI displayed results; the verification deliberately

did not click approval or write human corrections. Existing manual-review and

approval regression tests cover explicit human actions separately.



Sanitized measured evidence: [automation-verification.json](automation-verification.json).

Private runtime logs/full report: data/automation-verification/. No credentials,

lease tokens, full OCR text or human values appear in the public report.



An additional real n8n smoke check returned **HTTP 200 editor HTML** from the

loopback URL. With FastAPI intentionally offline, scheduled execution **20**

recorded **ECONNREFUSED** in Pending jobs and handled its error output. Every

automation job row remained unchanged. This is a handled poll failure, not a

claim that document processing succeeded without the API. Evidence:

[automation-editor-verification.json](automation-editor-verification.json).

The cold-start scheduler logged a late task; restart catch-up was safe for these

jobs but does not establish real-time or production reliability.



### Final checks



| Check | Measured result |

|---|---|

| Full pytest suite with native TEST_DATABASE_URL | **383 passed, no skips, 80.85 s** |

| New automation cases within full suite | **29 passed**: 24 service/auth, 2 UI, 2 PostgreSQL, 1 export validation |

| Native PostgreSQL cases within full suite | **14 passed** in isolated schemas of documind_test |

| Real n8n verification program | **Passed**, actual scheduled executions and checkpoint recovery |

| Ruff lint | **All checks passed** |

| Ruff format check | **102 files already formatted** |

| pip check | **No broken requirements found** |

| Alembic current/check | **0006_automation_jobs (head)**; no new upgrade operations |

| Original-row/file/artifact preservation | **Passed** |



The 29 cases exercise scoped auth on every automation route, invalid/unconfigured

tokens, explicit idempotent enqueueing, real digital extraction/ML/rules,

unknown/ambiguous outcomes, approved-review protection, cache/checkpoints, lease

expiry/stale workers, bounded failure retries, safe error reporting, DB rollback,

source changes, native concurrent writers and UI queue/status/history/error paths.

Fault injection is distinguished from real n8n: not every physical network/DB

outage was reproduced. Small synthetic examples do not establish production

reliability or real-world classification accuracy. General end-user auth and

Docker deployment remain outside this verified local setup.



### Files and commands



Created: automation/workflows/documind-processing.json; models/automation.py;

schemas/automation.py; services/{automation,automation_auth}.py;

api/routes/automation.py; migrations/versions/0006_automation_jobs.py;

frontend/automation.py; scripts/{configure_automation,build_automation_workflow,

install_n8n,n8n_local,verify_automation,check_automation_preservation}.py;

tests/test_automation{,_frontend,_postgres,_workflow}.py;

docs/{milestone7-plan.md,automation.md,automation-verification.json}.

Also created docs/automation-editor-verification.json for the real editor/API

outage smoke check.

Backend paths above are under backend/app except migrations under backend/.



Modified: core/config.py, models/__init__.py, api/router.py, main.py;

frontend/{app,api}.py; .env.example; compose.yaml; README.md;

docs/{architecture,verification}.md; and the optional readiness timeout in

scripts/verify_classification.py. Existing OCR/classifier/field/review algorithms

and Python dependencies were preserved. The complete source tree is in README.



Exact PowerShell install/import/start/test commands and workflow diagram/node

details are in [automation.md](automation.md). On an ordinary launch, start the

existing PostgreSQL cluster if stopped, apply Alembic head, run FastAPI on

127.0.0.1:8000, Streamlit on 127.0.0.1:8501 and scripts.n8n_local start on

127.0.0.1:5678. Setup/import need not be repeated. Verification stopped only its

own API/UI/n8n children; PostgreSQL remains running. Milestone 8 was not started.



## Milestone 8 — final delivery and resumed verification



Final checks completed on **1 November 2026**. The interrupted run's final JUnit

was recovered: 403 tests had passed after the status-batching optimization

(86.50 s). Its genuine n8n report also completed. Neither operation was assumed

successful from a partial terminal output. Their saved evidence was inspected

and the database/execution rows rechecked after the reboot.



### Implemented interface and backend changes



Seven native tabs now organize Dashboard, Upload Documents, Document Library,

Document Analysis, Human Review, Automation Monitor and About / System. Real

summary metrics/charts distinguish upload, OCR, classification, fields, current

review approval and jobs. Filename/category/OCR filters run in SQL; ordinary

pages use COUNT/LIMIT/OFFSET. Exact review filters and summary calculations

stream batches of 25 using existing source-fingerprint logic. This bounds memory

but still has linear scan cost. Library pages contain at most ten documents.



The final optimization makes **one authenticated batch status request per

nonempty rendered library page**, rather than one request per row. Its API

accepts at most 100 UUIDs and returns only latest status metadata. Monitor list,

summary and batch endpoints retain the dedicated automation-token dependency.

Unconfigured/invalid credentials produce safe errors, not a connected claim.

Other selected-document controls may make their own independent requests;

Streamlit reruns are separate renders, not a single request across all time.



Analysis shows saved stages, evidence, confidence limitations and timestamps.

Preview accepts only saved document UUIDs and returns a bounded re-encoded PNG

for supported images; paths/pixel limits/missing files are tested. PDFs receive

a text/evidence fallback. Review shows machine versus human values and evidence,

explicit decisions, separate approval/export provenance, readable event history

and optional technical details. Existing OCR/ML/rules/review/export/workflow

algorithms and all original 383 tests were preserved. No migration was needed.



### Actual browser journey and restart persistence



The actual in-app browser, not AppTest, uploaded m8-demo-invoice.png in Manual

mode, ran real Tesseract OCR, classified it as invoice and extracted its fields.

It opened the bounded preview, confirmed eight fields and made one clearly

fictional correction from machine total **2400.00** to human total **2450.00**.

Saving the draft and explicitly approving it produced revision 2 and 12 audit

events. The original machine value stayed unchanged. Both genuine browser JSON

and CSV downloads were inspected; the approved JSON preserves both values and

the CSV retains the existing TAB text/precision/injection protection.



The upload-to-analysis selection bug found during that browser journey was fixed

by separating the persistent selected UUID from the library widget lifecycle.

After an API restart, text/classification/fields/review/history GET responses

matched saved responses exactly. After this interruption and database recovery,

the browser again filtered to that one document and opened its approved review

without resaving or approving it. Actual automation statuses for invoice,

certificate, unknown and recovery cases were visible in the library. Desktop

1280-pixel and narrow 614-pixel layouts were checked; native columns stack and

the tab strip scrolls on the narrow view. No broader device certification is

claimed. Screenshots are genuine captures, not design mockups.



Evidence: [browser record](final-browser-verification.json),

[JSON export](examples/m8-reviewed-invoice.json),

[CSV export](examples/m8-reviewed-invoice.csv), and screenshots under screenshots/.



### Real n8n verification



The fresh run used native **n8n 2.45.7**, Node **24.22.1**, live HTTP, native

PostgreSQL and real OCR. Streamlit AppTest drove automatic uploads against the

live application; that part is automated UI testing, distinct from the browser

journey above. No mocked worker was substituted for n8n.



| Synthetic file | Saved job outcome | Category | Attempts |

|---|---|---|---:|

| m8-automatic-invoice.png | ready_for_review | invoice | 1 |

| m8-automatic-certificate.png | ready_for_review | certificate | 1 |

| m8-automatic-unknown.png | needs_review | unknown | 1 |

| m8-automatic-recovery.png | ready_for_review | invoice | 2 |



Real scheduled execution **21** processed the first three jobs. Execution **26**

saved OCR then encountered the deliberately unavailable model; the domain job

recorded model_missing/retry_pending even though the workflow handled that

failure and its execution record says success. Execution **33**, after API/n8n

restart and model restoration, completed the recovery job. Its OCR timestamp

was unchanged, proving checkpoint reuse. Jobs queued while n8n was stopped

survived the API restart. No automated review or approval was performed.



Those actual execution records and PostgreSQL outcomes were re-read after this

interruption and matched the report. No new workflow import, model training or

synthetic duplicate upload was needed to recover their evidence. Full sanitized

node/job evidence: [final-automation-verification.json](final-automation-verification.json).

The report's older nested preservation baseline is from M7; the stricter M8

24-document/all-row baseline is checked separately below.



### Evaluation of unchanged published artifacts



All figures below come from [final-evaluation.json](final-evaluation.json).

They reuse established small **synthetic** benchmarks without retraining the

published model or tuning against the final test. They do not establish general

real-world accuracy.



| OCR input | Method | Total/OCR pages | Seconds | Raw CER | Normalized CER |

|---|---|---:|---:|---:|---:|

| PNG invoice | Tesseract OCR | 1/1 | 1.483 | 2.062% | 0% |

| JPEG invoice | Tesseract OCR | 1/1 | 0.574 | 2.062% | 0% |

| Scanned PDF invoice | Tesseract OCR | 1/1 | 0.496 | 2.062% | 0% |

| Multi-page scanned PDF | Tesseract OCR | 2/2 | 0.783 | 1.478% | 0% |

| Mixed PDF | PyMuPDF + Tesseract | 2/1 | 0.339 | 1.481% | 0% |

| Digital invoice PDF | PyMuPDF direct | 1/0 | 0.015 | 0% | 0% |



No expected phrases were missing. CER is reference-normalized Levenshtein edit

distance; whitespace normalization removes layout/newline differences, so raw

and normalized numbers are deliberately reported separately. Durations are for

that recorded run and vary with hardware, load and warmup. Only eng/osd Tesseract

data are installed; French NLP examples do not imply French OCR verification.



Classification: 120 examples, 24/category; source-group-disjoint 80/20/20

train/validation/test partitions. TF-IDF + Logistic Regression model

tfidf-lr-6bf19357851cc972 gives raw test accuracy/macro precision/recall/F1 **1.0**

on 20 test texts, versus DummyClassifier accuracy **0.2**. Confusion matrix in

label order invoice, contract, certificate, form, other is diagonal **4 each**,

all off-diagonal entries zero. The application's unchanged abstention policy

accepts **19/20 (95% coverage)** with 19 correct accepted predictions. **7/8**

fixed unknown challenges abstain; French geology is incorrectly accepted as

other. Uncalibrated probabilities cannot guarantee correctness or detect every

unfamiliar document. Actual held-out predictions are recorded in the JSON.



Fields: 20 established documents, 16 supported-schema documents, 112 slots;

**81 TP, 0 FP, 8 FN, 23 TN**. Precision **100%**, recall **91.01%**, F1 **95.29%**,

exact slot match **104/112 = 92.86%**. Misses: contract 3, certificate 3, form 2;

invoice has no misses on this fixture set. Missing/ambiguous values remain

reviewable rather than invented. See the report for per-category breakdowns.



### Preservation, startup and final checks



Before changes M8 captured all rows of five application tables, all 24 original

upload SHA-256 values, 15 published artifact/data/engine/workflow hashes and n8n

workflow/credential hashes. Both before and after this resumed verification,

**zero original rows or hashed files changed**.



| Table | M8 baseline | Final | Changed original rows |

|---|---:|---:|---:|

| documents | 24 | 29 | 0 |

| document_reviews | 5 | 6 | 0 |

| review_events | 51 | 63 | 0 |

| automation_jobs | 4 | 8 | 0 |

| automation_events | 25 | 50 | 0 |



The additions are the one manual browser sample and four automatic samples;

only the manual sample received explicit human decisions. All original approved

reviews, corrections, OCR text and predictions are preserved. PostgreSQL 17.9

recovered its existing cluster after the machine interruption; no database or

directory was recreated. Migration remains **0006_automation_jobs**. Integration

tests use isolated schemas in documind_test, never production tables.



The PowerShell helper's original full automatic smoke test passed after allowing

420 seconds for n8n cold startup (the first 240-second attempt timed out and

cleaned only its own services). Resumed verification additionally reproduced a

Windows inherited-output-pipe wait when starting stopped PostgreSQL. Redirecting

pg_ctl output to DEVNULL, retaining postgres.log and a bounded controller timeout

fixed it; the preserved stopped cluster then started successfully through the

helper. The resumed **full automatic smoke test passed**, including API,

Streamlit and n8n readiness and cleanup of only its own application children.

PostgreSQL stayed available. The result is recorded in final-verification.json.

The helper never initializes a cluster, overwrites .env or silently selects the

temporary Codex Node runtime. Use operations.md's explicit runtime commands.



| Final check | Actual result |

|---|---|

| Full pytest, native database URL configured | **405 passed, 122.39 s, no skips/failures** |

| Native PostgreSQL cases within that full run | **14 passed** |

| Real Tesseract integration cases within that full run | **6 passed** |

| ML cases within that full run | **36 passed** |

| Field-rule cases within that full run | **61 passed**, plus field API/UI/PostgreSQL cases |

| Review/export | **38 review + 26 export + 3 UI + 3 PostgreSQL cases passed** |

| Existing automation cases | **24 service/auth + 2 UI + 2 PostgreSQL + 1 workflow passed** |

| New M8 regressions within full run | **22 passed**: 9 workspace, 7 preview, 6 UI/startup |

| Ruff lint / format | **Passed; 136 files already formatted** |

| pip check | **No broken requirements found** |

| Alembic current / check | **0006_automation_jobs (head); no new upgrade operations** |

| Private-value scan | **0 matches in 192 source/report/runtime-log text files** |



The added final batching regression checks actual authenticated request counts,

pending/processing/not-queued display, the second page and reset-on-filter;

existing tests cover selection persistence, backend filters and rejected tokens.

The startup regression asserts the controller does not capture inherited pipes.

The original 383 test cases remain present. Known injected failures return safe

messages and preserve valid prior results. This is not load testing or proof of

all possible network, disk, parser or distributed failure conditions.



Machine-readable final checks and preservation:

[final-verification.json](final-verification.json),

[final-preservation.json](final-preservation.json).



### Delivery files and assessment



Created for M8: backend/app/schemas/workspace.py;

backend/app/services/{workspace,previews}.py; backend/app/api/routes/workspace.py;

frontend/workspace.py; scripts/{local_stack,evaluate_final,check_final_preservation}.py;

scripts/start_documind.ps1; tests/test_{workspace,previews,final_workspace_ui}.py;

docs/{milestone8-plan,operations,FINAL_PROJECT_REPORT,PRESENTATION_OUTLINE,DEMO_GUIDE}.md;

docs/final-{evaluation,browser-verification,automation-verification,preservation,verification}.json;

docs/screenshots/{dashboard,analysis,review}.jpg;

docs/examples/m8-reviewed-invoice.{json,csv}.



Modified: backend/app/main.py, api/router.py, api/routes/{documents,automation}.py,

schemas/automation.py; frontend/{app,api,fields,review}.py; .streamlit/config.toml;

scripts/{n8n_local,verify_automation}.py; .env.example; README.md;

docs/{architecture,automation,verification}.md. The complete current source tree

is in README. Ignored runtime evidence stays under data/; private .env is unchanged.



The 20-section project report, 12-slide outline/speaker notes and timed 5–7 minute

guide are complete. With prepared local services, the application is ready for

an **academic demonstration**. It is **not production-ready**: full user auth/

authorization, real-data evaluation, maintained deployment, calibrated OOD

handling, multilingual/complex-layout OCR, large-library performance, tested

backup restoration and retention policies remain future work. Docker remains

unavailable and the current Node executable is an explicitly selected temporary

Codex runtime. Native npm n8n deployment is deprecated; cold startup is slow.

No dependencies were installed system-wide. No files were staged or committed.

Milestone 8 stops here; no later milestone was implemented.





## Independent functional/security audit — 29 November 2026



See [AUDIT_REPORT.md](../AUDIT_REPORT.md) for the feature matrix, architecture

assessment, measured defects/fixes, advisory limitations and startup commands.

The unchanged baseline passed 405 tests in 104.60 s. The final suite passed

**421 tests in 89.35 s, no skips/failures**, including 14 native PostgreSQL and

6 real OCR integration cases. Measured combined coverage is 93.06% (statement

94.34%, branch 88.20%) for backend/frontend/ml in the pytest process. Ruff lint,

format (140 files), pip check and Alembic head/schema checks passed.



The initial real n8n verification failed: its durable timer replayed obsolete

five-second intervals after weeks offline. The supported in-memory timer setting

fixed actual execution, while PostgreSQL keeps jobs/checkpoints durable. Real

executions **4112, 4116, 4117** verified invoice, certificate, unknown review and

missing-model restart recovery; attempt two reused the original OCR timestamp.

The three queued documents from the failed run were reused. No workflow reset

or automatic human approval occurred. npm dependency alerts remain unresolved;

automation is optional and local only. The Python advisory rescan is clean.



The actual browser uploaded a new invoice, ran OCR/ML/rules, corrected fictional

total 2400.00 to 2450.00, explicitly approved revision 2 and downloaded JSON/CSV.

All 12 audit events were displayed. After complete service restarts, OCR,

classification, fields, review and audit responses matched exactly, and the

browser again displayed the approval and actual dashboard/library state.

Fifteen further fictional pipeline cases and invalid/duplicate inputs were run

through live HTTP/native SQL. The degraded invoice remains PARTIAL: its total

was recovered conservatively by rules-1.0.1, but its OCR-damaged due date is null.



Data preservation: **30→52 documents, 6→7 reviews, 63→75 review events,

8→12 jobs, 50→75 automation events; zero original rows changed**. All 41 original

upload/model/dataset hashes, .env and original n8n workflow/credential match.

Code/files/PG/SQLite backups exist privately in data/audit-20261129/. Old milestone

engine-hash preservation scripts intentionally describe their original source;

use scripts.audit_preservation for current row/file invariants after these

explicitly authorized OCR/rule upgrades. Original datasets/models were not retrained.



Evidence: [final checks](audit-final-checks.json),

[live document results](audit-runtime-results.json),

[model/field evaluation](audit-model-evaluation.json),

[actual n8n executions](audit-automation-results.json),

[dependency advisory scans](audit-dependency-results.json), and genuine screenshots

under audit-screenshots/. The root CMD launcher and full optional stack both

passed actual startup/cleanup/restart checks. Services were left running on

loopback for the user. No files were staged or committed. Full user auth,

production security and backup restoration remain unverified/deferred; no general

real-world accuracy or perfect OCR/layout coverage is claimed.



## Phase 2 — AI performance and professional quality (29 November 2026)

Current evidence is in [BENCHMARK_REPORT.md](../BENCHMARK_REPORT.md) and
[phase2-checks.json](phase2-checks.json). A new frozen synthetic corpus has 20
development and 30 final texts, with 4/6 per label respectively. No independent,
representative human-annotated real dataset was available. Three native official
PDF first pages and three explicitly identified web excerpts form a separate,
small external diagnostic, not an OCR/field-ground-truth dataset.

Development selected project-local French OCR data and semicolon field labels;
a character classifier tied the published model and was not deployed. Final
conditions use identical input hashes, English data, model and threshold. Three
repetitions provide 90 timing observations per condition but only 30 quality
examples. CER 0.583%→0.442%, WER 2.448%→1.418%; known-category OCR field F1
0.9124→0.9596; actual-pipeline field F1 0.7541→0.8021. Processing p50 increases
0.2983s→0.3828s. API/database/UI/queue latency is excluded. Full-pipeline
classification remains 70% with abstentions counted as errors; synthetic raw
text classification is 30/30. External raw classification is 4/6 and the policy
accepts 2/6 with one wrong, exposing a French-form/certificate confusion.
No tuning followed the final/external failures. Full matrices, denominators,
errors, provenance, dependency versions and per-document timings are recorded.

The default automation runtime is now a Python HTTP worker over unchanged
business services/queue/leases/retries. Native n8n 2.45.7 still has 166 affected npm
package entries on the fresh audit; a separate 2.49.8 candidate remained affected.
No incompatible force downgrade was applied. Legacy packages/store/workflow/
credentials remain intact and offline; default startup needs no Node or Docker.
No patched/clean-n8n claim is made. Python pip-audit found zero known advisories.

Actual new child worker + HTTP + native OCR + published ML + PostgreSQL +
Streamlit AppTest verified invoice/certificate/unknown, pending jobs surviving
API restart, missing-model retry and worker restart with cached OCR timestamp.
[Worker report](phase2-worker-verification.json) records job IDs and actual states.
A real browser reviewed all seven tabs, search/pagination/selection, OCR/model/
fields, unreviewed approval controls and saved recovered job metadata. Screenshots
and browser record are in phase2-screenshots/. No human save/approval was clicked.
The narrow default viewport truncates some metric labels and scrolls tabs.

All 52 original document rows, 7 reviews, 75 review events, 12 original jobs and 75
original automation events are unchanged. 63 original files, published model,
old datasets and legacy workflow/encrypted credentials were hash-verified.
Four new fictional worker samples/jobs and 25 job events were retained; totals
56 documents, 7 reviews, 75 review events, 16 jobs, 100 automation events. All original
.env values remain unchanged; only two nonsecret OCR option keys were appended.

Full regression passed 436 tests (14 native PostgreSQL cases; six real OCR format
cases plus OCR→ML→PostgreSQL integration included), with no skipped tests. Ruff
lint/format, pip check and Alembic current/check passed (head 0006_automation_jobs,
no schema drift). The first run exposed three test fixture environment leaks
from optional local French configuration; isolation was corrected and the full
suite rerun. No assertions were weakened. The updated default startup helper
passed an authenticated-worker smoke test and left PostgreSQL intact. No fresh
Docker/container execution is claimed. Nothing was staged or committed.


## Phase 3 — licensed real-source generalization (29 November 2026)

[MODEL_EVALUATION_REPORT.md](../MODEL_EVALUATION_REPORT.md) and
[MODEL_CARD.md](../MODEL_CARD.md) record the completed comparison. 707 unique
real-source CUAD/French XFUND documents were grouped before four-way splitting.
Expert clause/entity annotations support source-purpose mappings, not independent
five-way human document labels. The 106 real final cases cover only contracts
and French forms; source, language and category are confounded.

Four prespecified research approaches were trained with separate calibration and
validation. Character TF-IDF was selected before final scoring. Raw accuracy
83.02%→100% on the partial final corpus did not justify promotion: the selected
model regressed from 20/20→17/20 on the historical synthetic test and from 7/8→4/8
on historical synthetic unknown probes. Those probes are not real OOD estimates.
The original production model and its stricter loader remain unchanged.

Median warm inference: baseline 10.598ms, word LR 11.469ms, character LR 16.228ms,
word SVM 11.717ms, frozen quantized multilingual MiniLM 528.960ms. Timing uses the
same 30 predetermined documents, three repetitions, fresh children and no cached
embeddings. Quality uses all 106 unique final documents. RSS and p95 are in the
report; no OCR/HTTP/database/UI latency or production SLA is inferred.

450 pytest tests passed in 91.28s with zero failures/skips, including 14 native
PostgreSQL cases and 14 research cases. Ruff lint/format (168 Python files), pip
check, zero-known-advisory Python scan and Alembic current/check passed. Head is
0006_automation_jobs with no schema drift. Real model inference, native OCR and
PostgreSQL integration were executed, not replaced by mock results.

A live Streamlit AppTest upload/queue → FastAPI/Python worker → Tesseract/published
ML/rules → PostgreSQL check added two fictional runtime samples and displayed
persisted results. No human save/approval occurred. This is AppTest/live HTTP
verification, not a new manual-browser test. All 56 original documents, 7 reviews,
75 review events, 16 jobs, 100 automation events and 76 original files were preserved.
New totals: 58 documents, 7 reviews,75 review events, 18 jobs, 112 job events. Private
.env bytes, published model/datasets and archived n8n workflow/credentials match
the Phase 3 checkpoint. An explicit original-model rollback copy is retained.

Data rights were reviewed before acquisition, hashes and split/selection decisions
are frozen, and an isolated data-only reproduction matched the prepared hash.
No raw dataset, candidate weights or private credentials were staged/published.
No paid service, generative model, production promotion, database reset, staging
or commit occurred. Current evidence: [checks](generalization/checks.json),
[runtime](generalization/runtime-verification.json), [preservation](generalization/preservation.json),
[promotion decision](generalization/promotion-decision.json),
[data protocol](../datasets/generalization_v1/README.md).


---

## Authenticated SaaS evolution - 4 December 2026

React/TypeScript replaces the default Streamlit entry point on port 8000.
Migration 0007 adds identity and ownership without rewriting original results.
Full regression: **480 passed, 0 failed/errors/skipped**, with 19 native PostgreSQL
cases; 8 React/client tests passed. Ruff, Prettier, TypeScript/Vite build, pip check
and native Alembic schema checks passed. Real browser tests used a separate
PostgreSQL schema with fictional invoices/certificates, real Tesseract and the
unchanged published classifier. Confirmations, explicit approvals and downloaded
JSON/CSV were verified; no original human review was changed.

[Implementation report](SAAS_IMPLEMENTATION_REPORT.md), [checks](saas-checks.json),
[browser evidence](saas-browser-verification.json), [preservation](saas-preservation.json)
and [file inventory](saas-changes.json) contain scope and evidence.

All 60 original documents, 7 reviews, 75 review events, 20 jobs and 123 automation
events retain every original column; 90 original file hashes and private .env match.
No first production admin/password was invented; the owner runs the interactive
bootstrap. The source/model/OCR/rule core remains byte-identical. Candidate n8n
2.50.7 lockfile audit remains affected (150 package entries, 30 critical); its
runtime was not installed/promoted. Three new inactive templates have no real n8n
execution evidence. SMTP/source credentials and Docker execution remain unverified.

The first suite attempt had 11 native setup errors while PostgreSQL was stopped;
after safely restarting the retained cluster, full runs passed. The final complete
run took 176.52 seconds. This is software/functional evidence, not new independent
real-world AI accuracy, WCAG certification or a production security certification.
# Local-folder automation — 11 December 2026

This is a new functional verification, separate from the historical n8n/SaaS
evidence below. [Setup and recovery](FOLDER_AUTOMATION.md),
[actual live run](folder-automation-verification.json) and
[checks/preservation](folder-automation-checks.json).

- **502 pytest tests passed**, zero failures/errors/skips, 162.31 seconds. This
  includes 20 native PostgreSQL cases, 21 new folder-delivery cases and one new
  native lost-reply recovery case. Targeted folder/native run: 27 passed.
- **9 React/client tests passed**; the new automation case exercises pause/enable
  controls and does not claim a folder daemon is running from static UI text.
- Ruff lint/format (191 Python files), pip check, Prettier, TypeScript and the
  production build passed. Two existing upstream Lucide directive warnings remain.
- Alembic is `0007_identity_ownership` at head; no new upgrade operations detected.
  No new dependency, migration, trained model or paid service was introduced.
- A unique retained schema in the existing native `documind_test` database ran
  real folder importer processes, HTTP, worker processes, Tesseract and the
  unchanged classifier/rules. Invoice: 9 fields, ready_for_review; certificate:
  6 fields, ready_for_review; unfamiliar short scan: unknown, needs_review.
- Stopping/restarting the isolated API with no worker retained three pending
  jobs. Restarting the importer did not duplicate them. The native automated test
  also discarded a reply after the real database commit and recovered one job
  using the same server idempotency key. That particular lost reply is deliberately
  simulated, not a claim of inducing a physical network outage.
- No test document was approved automatically. Test-schema review/event counts
  remained zero; another authenticated user saw none of the imported records.
- All original production columns match the new pre-change snapshot: 60
  documents, 7 reviews, 75 review events, 20 jobs, 123 automation events and one
  existing user. All 65 original upload/model files and private `.env` match.
- After isolated verification, the sole active production admin's previously
  unconfigured ingress received a new dedicated private key and audit event.
  Authentication against the already running API was verified; a local importer
  now watches `data/automation-inbox`. No existing key/password was rotated, no
  production document was uploaded/approved, and the existing API/worker were not
  restarted. Test children were stopped; the activated importer intentionally runs.
- No n8n or mailbox was started, installed or tested in this work. There is no
  claim of new real-world AI accuracy, automatic Windows startup, remote-share
  support or a new n8n security assessment. Processing approval remains manual.

---

