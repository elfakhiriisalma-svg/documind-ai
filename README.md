> **Projet d'équipe – EMSI Marrakech 2026-2027.** Contribution de Salma Elfakhiri : interface React / TypeScript (traitement des documents, revue et approbation, tableaux de bord).

<div align="center">

# DocuMind AI

### From documents to decisions you can verify.

**A local document intelligence platform with OCR, machine learning, structured data and human approval.**

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/UI-React%20%2B%20TypeScript-149ECA?logo=react&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Storage-PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Local AI](https://img.shields.io/badge/AI-local%20inference-6D28D9)

[The experience](#the-experience) · [Architecture](#architecture) · [Run locally](#run-locally) · [Measured performance](#measured-performance) · [Documentation](#documentation)

</div>

![DocuMind product page](docs/saas-screenshots/landing.jpg)

## Why this project exists

A PDF is easy to read and difficult to reuse. Copying its names, dates and amounts
into another system takes time, and an incorrect automatic extraction can be just
as costly to correct.

DocuMind turns PDF and image documents into **saved text, a proposed category and
traceable structured fields**. A person reviews the output, corrects mistakes,
explicitly approves the saved result and exports JSON or CSV. Originals, machine
outputs and human decisions remain distinct.

Built as an AI & Data Science engineering portfolio project, it combines practical
NLP with the application engineering needed around a model: authentication,
transactions, migrations, job recovery, evaluation and an interface for uncertainty.

**No paid AI API, GPU or n8n subscription is required for the local workflow.**
This is an academic engineering prototype; real-world classification remains a
documented limitation.

## The experience

**Upload → Read → Classify → Extract → Review → Approve → Export**

| Capability | What it does |
|---|---|
| Document ingestion | Validates PDF, PNG and JPEG contents, up to 10 MiB; stores originals under UUID filenames |
| Text extraction | Reads digital PDFs with PyMuPDF; recognizes scans/images with real Tesseract; handles mixed PDFs page by page |
| Classification | Local five-class TF-IDF + Logistic Regression with an explicit abstention policy |
| Structured fields | Bilingual, explainable rules for names, references, dates, amounts and currencies |
| Human review | Separate decisions per field, revision conflict detection, explicit approval and audit history |
| Export | JSON/CSV with machine/human provenance and optional current-approval requirement |
| Private workspaces | Invitation-based accounts, owner-scoped document access, search, filters, pagination and archive/restore |
| Automation | Durable PostgreSQL jobs, retries, leases, checkpoints and an opt-in local-folder importer |

The current frontend includes Overview, Services, Process Document, My Documents,
Automation, Analytics, Activity History and Settings. Administrators additionally
get account management, system monitoring and security audit pages.

![Authenticated document workspace](docs/saas-screenshots/dashboard.jpg)

<details>
<summary><strong>See analysis, human review and the responsive interface</strong></summary>

### Document analysis
![Extracted text and machine results](docs/saas-screenshots/analysis.jpg)

### Human verification
![Separate human review and approval](docs/saas-screenshots/review.jpg)

### Responsive library
![Document library on mobile](docs/saas-screenshots/mobile-library.jpg)

</details>

Screenshots are recorded application views using fictional documents in an
isolated verification schema. Counts reflect that test state, not customer usage.

## Architecture

```mermaid
flowchart TD
    User[User] --> UI[React + TypeScript]
    UI --> API[FastAPI: session, CSRF, ownership]
    API --> DB[(PostgreSQL)]
    API --> Files[Validated original files]
    API --> Text[PyMuPDF / Tesseract]
    Text --> ML[TF-IDF + Logistic Regression]
    ML --> Fields[Bilingual field rules + evidence]
    Fields --> Review[Human corrections + explicit approval]
    Review --> Export[JSON / CSV with provenance]
    API --> Jobs[(Durable jobs + checkpoints)]
    Worker[Python HTTP worker] --> API
    Jobs --> Worker
    Inbox[Private local folder] --> Importer[Stable-file importer]
    Importer --> API
    Importer --- Receipts[(SQLite delivery receipts)]
```

The design is a **modular monolith with a separate orchestration worker**.
FastAPI serves both the compiled frontend and APIs on the same origin. Node is a
frontend build dependency; Python owns the processing services.

- PostgreSQL stores users, metadata, text, predictions, reviews and job state.
- Original PDF/images stay on disk; the database holds their relative paths.
- SQLite is only the folder importer's local delivery ledger.
- Classification reuses saved text. Field extraction reuses text and classification.
- Source fingerprints invalidate dependent results when inputs change.
- Failed reprocessing preserves the previous successful result.
- Training is an offline command, separate from upload and inference.

[Detailed architecture and trust boundaries](docs/SAAS_ARCHITECTURE.md)

## The AI, explained

| Stage | Method | Output |
|---|---|---|
| Read | PyMuPDF or pretrained Tesseract via pytesseract | Text, extraction method and page counts |
| Represent | Conservative normalization, word TF-IDF unigrams/bigrams | Sparse numerical features |
| Classify | Multiclass Logistic Regression | Category, estimated confidence and rejection reason |
| Structure | Category-specific English/French rules and conservative normalization | Typed fields, text evidence and review issues |

The published baseline is `tfidf-lr-6bf19357851cc972`: word TF-IDF with a
20,000-feature cap, sublinear term frequency, and Logistic Regression (`C=4`,
seed `42`). It uses five learned labels:

`invoice` · `contract` · `certificate` · `form` · `other`

**`unknown` is an abstention, not a sixth learned class.** The baseline rejects
insufficient text, unfamiliar vocabulary, a leading probability below its saved
threshold of `0.35`, or a margin below `0.10`. Probability estimates are
uncalibrated and do not guarantee correctness. A deployment can override the
confidence threshold in its private configuration.

The original dataset contains **120 synthetic texts**, balanced across the five
classes and English/French. Template families and translations remain together:
80 training / 20 validation / 20 historical test texts. Vocabulary and model
weights fit only the training partition; threshold selection uses validation.

There is no production LLM, generative chat, RAG or vector database. Human
corrections do not automatically retrain the classifier.

## Measured performance

These are **dated recorded evaluations**, not new measurements from publication.
Small synthetic results must not be presented as representative real-world accuracy.

| Evaluation scope | Recorded result | Interpretation |
|---|---|---|
| Original 20-text synthetic test | 20/20 raw predictions; 19 accepted and correct, one abstention | Proof of concept on a small synthetic corpus |
| Six external diagnostic documents | 4/6 raw predictions correct | Too small for a reliable five-class estimate; exposes generalization errors |
| Phase 2, 30 frozen synthetic OCR documents | CER **0.583% → 0.442%**; WER **2.448% → 1.418%** | Bilingual OCR improved this controlled challenge |
| Same challenge, OCR + actual classification + fields | Field F1 **0.7541 → 0.8021** | Includes upstream errors and abstentions |
| Phase 3, 106 real-source contracts/forms | Baseline **83.02%**, research candidate **100%** raw accuracy | Only two classes; source/language confounding and historical regressions blocked deployment |

The research candidate was **not promoted**. Real invoices, certificates and other
documents were absent from that final real-source set. A higher score on a narrow
test was insufficient evidence to replace the deployed baseline.

OCR improvements also had a cost: Phase 2 measured local pipeline p50 increased
from `0.2983 s` to `0.3828 s`. That scope excludes HTTP, PostgreSQL, UI, queue waiting,
cold model load and human review; it is not an end-to-end latency guarantee.

Read the protocols, confusion matrices and limitations:
[OCR/fields benchmark](BENCHMARK_REPORT.md) ·
[Generalization study](MODEL_EVALUATION_REPORT.md) · [Model card](MODEL_CARD.md).

## Run locally

### Prerequisites

- Windows / PowerShell is the verified local environment.
- Python **3.14** was used for the recorded environment; use versions compatible
  with the exact pins in `requirements/`.
- Node.js **24** and npm for building the React frontend.
- A running PostgreSQL instance and native Tesseract with English language data.
- A private `.env` and a locally trained model. These are intentionally excluded
  from Git, along with databases, uploads and generated runtime files.

### Existing configured checkout

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m scripts.local_stack --check-only
.\.venv\Scripts\python.exe -m scripts.local_stack
```

Open **http://127.0.0.1:8000**. `start_documind.cmd` runs the same launcher.
Keep the terminal open; Ctrl+C stops its owned API/worker children and retains
PostgreSQL. The native-cluster helper is specific to the preserved local cluster
at `127.0.0.1:55432`; it never recreates a missing cluster.

Preserve an existing `.env`, `data/postgres`, `uploads/` and `models/`. Do not use
fresh-install database initialization commands against existing project data.

<details>
<summary><strong>Fresh clone: dependencies, private configuration, model and startup</strong></summary>

#### 1. Clone and install

```powershell
git clone https://github.com/ilyassebattar/documind-ai.git
Set-Location documind-ai
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements/dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

#### 2. Configure native dependencies

Use an existing PostgreSQL installation or install PostgreSQL and create a
dedicated application database/user. On a genuinely new database server, an
administrator can run the following in `psql`; `\password` prompts privately:

```sql
CREATE ROLE documind LOGIN;
\password documind
CREATE DATABASE documind OWNER documind;
```

Edit `.env` with the actual PostgreSQL host, port, database, user and password.
A normal new PostgreSQL installation may use `5432`; the author's preserved
instance uses `55432`. Set `TESSERACT_CMD` to the real executable, for example
`C:/Program Files/Tesseract-OCR/tesseract.exe`, and use installed OCR languages.

Keep a strong random `AUTOMATION_TOKEN` of at least 32 characters in `.env` for
the worker. Do not reuse a sample token, paste secrets in commands, or commit them.
See [.env.example](.env.example) and [Windows operations](docs/SAAS_OPERATIONS.md).

#### 3. Build the frontend

```powershell
Set-Location web
npm ci --ignore-scripts
npm run build
Set-Location ..
```

#### 4. Train the local proof-of-concept model and migrate

```powershell
.\.venv\Scripts\python.exe -m scripts.train_classifier
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.init_admin
```

Training writes a new local artifact and updates `models/current.json`; it can
also refresh the evaluation report. It is needed on a fresh clone because model
weights are not shipped. Do not retrain an already configured working instance
just to start it. Never load arbitrary downloaded serialized model files.

The admin command asks for the account name/email and a hidden password. It
refuses if an administrator already exists. There are **no default credentials**.

#### 5. Launch against your configured database

First terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Second terminal, from the same project root:

```powershell
.\.venv\Scripts\python.exe -m scripts.automation_worker
```

Use the native database's normal service controls to start it. The Windows
`local_stack` helper can also be used if the configured database is already
reachable; automatic cluster startup is limited to its documented preserved
55432 installation.

</details>

### Sign in, process and review

1. Sign in with your account; administrators invite additional users.
2. In **Process Document**, upload a supported file and optionally queue processing.
3. Inspect text, category/confidence, fields and evidence under **Analysis**.
4. Open **Human Review**; confirm, correct, clear or leave a field unresolved.
5. **Save review draft**, then explicitly approve the saved, fully resolved review.
6. Export JSON/CSV, retaining **Require current approved review** when needed.

Opening a review or finishing an automation job never approves it. Password reset
and invitation links are delivered by the administrator; no SMTP delivery is
silently configured.

## Folder automation

Enable new requests in **Automation**, provision a user-bound integration key,
then run the importer with the corresponding private operator file:

```powershell
.\.venv\Scripts\python.exe -m scripts.folder_automation `
    --credential-file '.\data\private-integrations\YOUR_CURRENT_FILE.json'
```

Drop PDF/PNG/JPEG files into `data/automation-inbox/`. The importer waits for stable
files, sends idempotent requests and retains SQLite receipts. PostgreSQL owns the
processing queue; the existing worker performs the stages. Source files are not
deleted, and approval remains manual.

**n8n is optional legacy infrastructure and stays offline.** Historical dependency
advisories remain unresolved; included webhook/email/scheduled templates are not
evidence of verified live integrations. The working local route uses the Python
worker and needs no n8n or Docker.

[Folder setup and recovery](docs/FOLDER_AUTOMATION.md) ·
[Integration boundaries](docs/SAAS_AUTOMATION.md)

## Security and data model

Passwords use Argon2id. Opaque server-side sessions use HttpOnly/SameSite cookies,
CSRF protection and revocation; browser authentication is **not JWT-based**.
Owner-scoped backend queries protect document access. Administrator privileges do
not implicitly reveal another user's documents. Worker and ingress capabilities
are separate from user sessions and cannot approve reviews.

Core entities: `User`, `AuthSession`, `Document`, `DocumentReview`, `ReviewEvent`,
`AutomationJob`, `AutomationEvent`, `IngressReceipt` and `SecurityEvent`.
Alembic versions schema changes; SQLAlchemy coordinates transactions and locks.
Original files and the SQL database do not form one crash-atomic transaction.

Production configuration requires HTTPS, `APP_ENV=production`, `SESSION_SECURE=true`
and an HTTPS `PUBLIC_BASE_URL`. Host permissions, encrypted backups, restore drills,
parser isolation and independent security/load testing remain deployment work.
Docker configuration is provided but Docker execution was not verified on this PC.

## Tests and quality

**Recorded on 11 December 2026:** 502 Python tests passed, including 20 native
PostgreSQL cases; 9 frontend tests passed. Ruff, formatting, dependency consistency,
frontend build and Alembic checks passed in that recorded run.
[Evidence](docs/folder-automation-checks.json) · [Verification history](docs/verification.md).
Those numbers are historical, not a claim that publication reran the complete suite.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
Set-Location web
npm test
npm run format:check
npm run build
Set-Location ..
```

Native PostgreSQL tests require an explicitly configured **separate test database**
via `TEST_DATABASE_URL`. Real OCR tests require Tesseract and language data.
Never reset the application database to run tests. See [test setup](docs/verification.md).

## Project map

```text
backend/
  app/api/routes/     HTTP contracts and authentication boundaries
  app/core/          Environment-based settings
  app/db/            SQLAlchemy connections and sessions
  app/models/        Persistence entities
  app/schemas/       Pydantic request/response contracts
  app/services/      OCR, ML integration, fields, review, export and jobs
  migrations/        Alembic schema evolution
web/src/             Current React/TypeScript interface
frontend/            Retained historical Streamlit interface
ml/                  Preprocessing, dataset splitting, pipeline and trusted loading
models/              Model instructions; generated weights stay local
scripts/             Training, evaluation, launch, workers and verification
tests/               Backend, native integration and legacy UI regressions
datasets/            Synthetic examples, protocols and provenance metadata
benchmarks/          Reproducible OCR/classification/field measurements
experiments/         Isolated generalization research
docs/                Architecture, screenshots, operations and measured evidence
```

Private configuration, uploads, databases, research downloads and local model
artifacts are ignored. Generated study-guide bundles and publication intermediates
are also excluded from the source repository.

## Documentation

| Read this | For |
|---|---|
| [Architecture](docs/SAAS_ARCHITECTURE.md) | Components, ownership and trust boundaries |
| [Operations](docs/SAAS_OPERATIONS.md) | Windows setup, accounts, deployment and retained data |
| [Classification](docs/classification.md) | Training and inference design |
| [Structured extraction](docs/information-extraction.md) | Schemas, normalization and evidence |
| [Human review](docs/human-review.md) | Decisions, revisions, approval and exports |
| [Folder automation](docs/FOLDER_AUTOMATION.md) | Private inbox setup and recovery |
| [Benchmark report](BENCHMARK_REPORT.md) | OCR/field experiments and before/after results |
| [Model evaluation](MODEL_EVALUATION_REPORT.md) | Real-source research and rejected promotion |
| [Model card](MODEL_CARD.md) | Model identity, data provenance and scientific limitations |
| [Demo guide](docs/DEMO_GUIDE.md) | Recorded academic demonstration plan |
| [Git checklist](docs/GITHUB_WORKFLOW.md) | Repeatable commit/push instructions |

Some earlier milestone reports and the November model card describe historical
interfaces/security boundaries. Current identity behavior is implemented in
`backend/app/services/identity.py` and documented in the SaaS architecture.

## What comes next

- Independently annotated real documents for all five classes in both languages.
- Cross-source evaluation and better-calibrated unknown-document rejection.
- Controlled improvements for multiline fields and complex layouts.
- Backup/restore validation, supervision and realistic concurrency/load tests.

Dataset-specific licenses still apply to research inputs. Raw licensed research
data and candidate weights are not distributed here; see
[provenance and licensing](datasets/generalization_v1/README.md). No software
license has been selected for this repository; do not infer an open-source grant
from the use of free dependencies.

---

<div align="center">

**Local intelligence. Visible uncertainty. Human accountability.**

</div>
