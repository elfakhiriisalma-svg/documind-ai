# DocuMind AI - authenticated architecture

## Decision

Keep the existing backend, OCR, published classifier, extraction rules, PostgreSQL,
reviews and worker. Add React/TypeScript for a public product site, route-based
workspace, responsive navigation and session-aware UI. Compiled assets and APIs
share FastAPI's origin, so deployment needs no second Node service or cross-origin
credential policy. Node 24 is a build tool; the launcher has no hidden runtime path.

```mermaid
flowchart TD
    B[Browser: public landing / sign-in] --> UI[React + TypeScript / static assets]
    UI --> AUTH[FastAPI: invitation-only accounts / Argon2id]
    AUTH --> SES[(Hashed opaque sessions / CSRF / login limits)]
    UI --> API[Private API: authentication + user ownership]
    API --> DB[(PostgreSQL / SQLAlchemy / Alembic)]
    API --> FILES[Validated UUID originals]
    API --> OCR[PyMuPDF / Tesseract]
    OCR --> ML[Preserved TF-IDF + Logistic Regression]
    ML --> RULES[Evidence-based field rules]
    RULES --> REVIEW[Separate human corrections / explicit approval]
    REVIEW --> EXPORT[Provenance-aware JSON / CSV]
    API --> JOBS[(Durable jobs / leases / bounded retries)]
    WORKER[Authenticated Python worker] --> API
    JOBS --> WORKER
    EXT[Configured external source / n8n templates] -. user-bound ingress key .-> INGRESS[Validated idempotent upload / queue]
    INGRESS --> API
    INBOX[Opt-in private local folder importer] --> INGRESS
    INBOX --- RECEIPTS[(Local SQLite delivery receipts / no extracted text)]
    LEGACY[Legacy n8n: offline, advisories unresolved] -. preserved store .-> ARCHIVE[Private retained workflow / encrypted credentials]
```

The local-folder importer is a loopback HTTP client, using a user-bound integration
key from a private operator file. It only submits stable inputs and polls metadata.
Its receipts and OS lock survive/recover from process restarts, while PostgreSQL
continues to own processing jobs. [Operation and verified recovery](FOLDER_AUTOMATION.md).
It has no human-approval capability and requires no n8n or additional package.

## Ownership and migration

0007 adds users, hashed sessions, one-use invite/reset tokens, durable login
attempts, security events, workflow configuration, ingress receipts, nullable
document ownership and archive timestamp. No prior OCR, model decision, review or
event is rewritten. Legacy documents remain unassigned and invisible to web users
until the first-admin CLI explicitly assigns them. Later admins do not gain
implicit access to other users' documents. New uploads inherit the authenticated
principal; every document-dependent query is scoped, including aggregate counts,
reviews, exports and automation projections. Worker capability remains separate.

The server uses SQLAlchemy query criteria plus resource lookups. This is not
PostgreSQL RLS; direct DBA access and future code issuing raw SQL require separate
review. Tests check both SQLite and real PostgreSQL isolation.

## Sessions and trust boundaries

Argon2id uses 64 MiB, 3 iterations and 2 lanes. Opaque session values are random;
only SHA-256 verifiers are persisted. HttpOnly/SameSite=Strict cookies and a
session-bound CSRF verifier protect mutations. Login rotates the session; password
reset, password changes and disabling a user revoke access. Production startup
requires HTTPS configuration and Secure cookies; loopback HTTP is development.
Forgot-password responses are generic. Reset/invitation links are delivered
manually by an admin, expire and are single-use. No SMTP/email sending is claimed.

Integration keys never appear in frontend code or responses. Provisioning writes
an operator-only private file and stores only its hash in PostgreSQL. The operator
transfers the current key to an integration credential vault. Restrict Windows
folder ACLs; POSIX mode bits alone do not establish Windows access control.

## Retention and reliability

Deletion is reversible archive, with filename confirmation and a document lock.
Active jobs block archiving. Files, processing results and historical corrections
remain retained; Settings can restore them. Automatic physical purge is disabled.
Back up PostgreSQL, originals, private configuration and trusted models together.
No new disaster-recovery guarantee, encrypted-at-rest claim or compliance badge.

The archive and row locks do not make filesystem/database writes atomic across a
machine crash. Ingress serializes an idempotency key with a PostgreSQL transaction
and commits receipt/document/job together, with best-effort file rollback.
Worker retry/checkpoint behavior is reused; human approval is never automated.
