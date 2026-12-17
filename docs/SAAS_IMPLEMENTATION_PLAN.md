# SaaS evolution - implementation record

## Audit and decisions

Existing: FastAPI, Streamlit, PostgreSQL, six Alembic migrations, durable worker,
Tesseract/PyMuPDF, trusted TF-IDF/LR and separate rule extraction/human review.
The latest recorded baseline is 450 passing cases. The parent Git repository is
Desktop; CV is untracked and unrelated sibling changes must remain untouched.
Current exposure: no user authentication, no ownership, no end-user audit identity.
Preserve original model, datasets, credentials, files, reviews and events.

1. Snapshot source, rows and original file hashes before migration.
2. Add React/TypeScript with a shared design system; serve compiled files from
   FastAPI on one origin. Node is a build dependency only, no second server in
   deployment. Keep the legacy Streamlit modules as an authenticated alternative.
3. Add Argon2id passwords, opaque hashed server sessions, CSRF, durable login
   throttling, one-use invitation/reset tokens and first-admin CLI. Migration adds
   nullable ownership; first-admin initialization explicitly claims legacy data.
4. Add user-scoped application navigation, real projections, processing/review
   controls and secure download. Enforce isolation in server query criteria and
   direct resource authorization, not UI filtering.
5. Use reversible archive with confirmation for document deletion: historical
   reviews/files are retained. Physical purge is not automatic.
6. Preserve the authenticated Python worker. n8n stays offline by default because
   the existing installation has unresolved advisories. Provide authenticated
   ingress/idempotency and importable workflows; unavailable mail credentials
   are configuration work, never fabricated executions or messages.
7. Add profile/session revocation, actual notifications/activity, admin user and
   monitoring pages, audit events, workflow controls and honest system status.
8. Test unauthorized/CSRF/isolation/reset/concurrency, run existing regression,
   build/typecheck and audit dependencies, verify PostgreSQL migration and original
   data preservation, then inspect the real interface and document setup.

## Boundaries

No retraining/promotion or changed AI policy. No external email/payment actions
without available credentials and explicit authorization. No invented accuracy,
usage totals, reviewers, integrations, certifications or production-security claims.
TLS/secure cookies are required in production; loopback HTTP is a documented dev
exception. No stage/commit. Authentication retrofit changes unauthenticated API
contracts intentionally; legacy tests receive explicit test dependency principals.
