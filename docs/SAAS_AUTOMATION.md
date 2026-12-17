# User-bound automation integrations

## Local-folder trigger (11 December 2026)

[FOLDER_AUTOMATION.md](FOLDER_AUTOMATION.md) documents the working opt-in local
folder importer. It reuses this ingress and the existing worker without n8n or
new dependencies. Real OCR, account isolation and API/importer restart recovery
were verified in a separate native PostgreSQL schema. Source files remain intact;
human approval stays manual. The normal launcher does not choose a user key or
start an inbox on the user's behalf.

## What runs now

The default Python worker polls the durable PostgreSQL queue and invokes existing
OCR, classification and field services. It uses a separate server capability,
leases, bounded retries and checkpoints. A user queues only their own document.
Pause disables new requests/ingress, not already queued jobs. Human approval stays
manual. The UI shows real saved executions and derives in-app notifications from
terminal job states; no external notification service is claimed.

## Fresh n8n assessment

The original 2.45.7 store/workflow/encrypted credentials are retained offline.
During this work the npm registry's 2.50.7 was assessed in a **new lockfile-only
directory**, without installing/replacing the original runtime. Audit reported
150 affected package entries: 2 low, 43 moderate, 75 high and 30 critical. These
include transitive/metavulnerability counts, not 150 independently exploitable
CVEs. It is not a clean deployment candidate. Do not blindly enable legacy n8n.

## Key provisioning - no browser secrets

In Automation choose Create integration key. The browser receives only status.
An operator retrieves the corresponding account's current generated JSON from
ignored data/private-integrations/<user-uuid>-<hash-prefix>.json and transfers the
value into n8n's HTTP Header Auth credential vault. Use header X-Integration-Key.
Do not publish that file or paste it into workflow JSON. Restrict Windows ACLs.
Older generated credential files are retained after rotation; only the current
DB verifier authenticates. Revoke disables the verifier. Changing a key does not
change the global worker token or original n8n credential store.

POST /api/integrations/documents accepts one multipart file and an Idempotency-Key
of 8-128 ASCII letters/digits/underscore/dot/colon/hyphen. The key belongs to that
user/source event, not merely a filename. Identical retries return the same
document; different content with the same key returns 409. PostgreSQL serializes
concurrent delivery and commits the receipt, document and queued job together.

GET /api/integrations/documents/{id} uses the same integration key and returns
machine results/status only for documents received through this user's ingress.
It cannot approve a review. finished=false requires another later status request.
The standard private document API still requires an authenticated user session.

## Importable templates - not executed here

New inactive exports, leaving documind-processing.json untouched:

- saas-webhook-ingress.json: authenticated webhook -> validate stable event key
  and binary data -> upload/queue -> wait -> retrieve machine status.
- saas-email-ingress.json: IMAP attachment event -> one binary document per item,
  stable message/attachment key -> upload/queue -> wait -> retrieve machine status.
- saas-scheduled-ingress.json: five-minute trigger -> configured source download
  -> stable X-Event-ID/ETag -> upload/queue -> wait -> retrieve machine status.

These JSON definitions were structurally tested only. A real n8n import/execution
of the new templates is **not verified**. No mailbox/source credential or external
email was supplied or used. No data was transmitted to an external business service.

## Setup after choosing and securing a maintained n8n runtime

1. Back up the existing n8n store/key and use an isolated new test instance.
2. Import a template with activation off. Set DOCUMIND_BASE_URL privately to the
   reachable backend origin. Never put tokens in URLs. Native loopback works only
   when n8n shares the host; container networking needs an explicitly secured route.
3. Assign the user ingress Header Auth credential to both HTTP result/upload nodes.
4. Webhook: configure a separate Header Auth credential on the trigger, require a
   stable Idempotency-Key and binary field data, and keep the endpoint private.
5. Email: configure IMAP credentials privately, a test mailbox/folder and attachment
   permissions. Stable message IDs are required; long/missing IDs fail visibly.
   Do not enable destructive mailbox postprocessing or pretend email is connected.
6. Scheduled: configure DOCUMIND_SOURCE_URL and a separate source credential. The
   source must return a stable X-Event-ID or ETag; never use an arbitrary user URL.
7. Send fictional data, inspect actual n8n execution records and API/database state.
   Retry the same event and verify one document/job. Test invalid authentication,
   worker downtime and restart. Status is sampled after 15 seconds; if unfinished,
   use bounded additional polling appropriate to the source before downstream work.
8. Human validation occurs inside DocuMind. Do not connect an automatic payment or
   approval node. Add external delivery/notifications only with explicit credentials,
   recipient authorization, tested failure handling and an approved-data policy.

Runtime vulnerabilities and absent external credentials remain blockers for live
n8n/email verification, not reasons to fabricate successful executions.
