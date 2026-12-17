# Windows setup and operation

Preserve the existing .env, uploads, models and data/postgres. No default login is
created. No old credential is regenerated. Do not copy .env.example over .env.

## Existing checkout

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m pip install -r requirements/dev.txt
# Use a maintained Node 24 installation for this build step:
Set-Location web
npm ci --ignore-scripts
npm run build
Set-Location ..
# Starts/checks preserved PostgreSQL, migrates, serves React/API and runs worker:
.\.venv\Scripts\python.exe -m scripts.local_stack
```

The existing Node requirement is build-time only. A verified compiled build is
present in this workspace. A new clone needs the npm step. No executable inside
Codex is referenced by the shipped launcher. Runtime URL: http://127.0.0.1:8000.
The public landing needs no account. Private pages/APIs and Swagger require one.

In another terminal, initialize exactly the first administrator interactively:

```powershell
Set-Location 'C:\Users\ilyas\Desktop\CV'
.\.venv\Scripts\python.exe -m scripts.init_admin
```

Enter your email, display name and password twice. Password input is hidden and
must be 12-128 characters. No password is passed on a command line. This explicitly
assigns previously unowned documents to the first admin without altering their
saved OCR, reviews or predictions. If an admin already exists, the CLI refuses.
This step is deliberately not run with an invented production credential.

Sign in, open User Management, create an invitation, and deliver its link privately.
It expires after 48 hours and creates a standard user. Password reset links expire
after 30 minutes; an administrator generates/delivers them. Forgot Password records
the request with a generic response. No mail service is configured or silently used.
Password reset revokes all sessions. Password change retains a newly rotated
current session only. Settings lists/revokes your active sessions.

Ctrl+C stops only launcher-owned API/worker children. PostgreSQL remains running.
Check-only does not apply migrations or start services. --without-automation skips
the worker. The old Streamlit interface can be run separately at 8501 and requires
the same login; its server-side requests now use user sessions, not the global
worker token. It is retained for compatibility, not the default SaaS frontend.

## HTTPS deployment preparation

Set APP_ENV=production, SESSION_SECURE=true and PUBLIC_BASE_URL to your HTTPS origin.
Terminate TLS at a managed reverse proxy, restrict ingress to the configured host,
limit request bodies, and configure proxy trust deliberately. Never expose the
PostgreSQL port or worker token publicly. The API trusts the configured public host
plus loopback; the included local launcher remains loopback-only. CSP, no-referrer,
anti-framing and no-store API headers are enabled. Swagger is protected, serves pinned local assets without CDN requests, and uses
a nonce-protected bootstrap plus the session CSRF cookie for Try it out requests.

The Dockerfile is deployment preparation, not a verified Docker run on this PC.
Docker Desktop is unavailable. Do not point a fresh container volume at the Windows
native cluster or silently replace it. Supply the correct private DB environment,
trusted models and a writable uploads mount; configure a reverse proxy and backups.

## Security and retained-data limits

Archive requires the exact filename and retains original files/reviews. Restore in
Settings. No automatic retention purge or permanent-delete endpoint exists. Keep
backups access-controlled and test restoration into a separate location. Restrict
data/private-integrations with Windows ACLs before any multi-user host deployment.
Local ACL/encryption/MFA/antivirus parser isolation, independent penetration testing,
load testing and disaster recovery remain operational work, not certifications.
