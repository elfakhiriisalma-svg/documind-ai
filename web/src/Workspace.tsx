import { useEffect, useState } from "react";
import {
  ArrowRight,
  Upload,
  FileText,
  RefreshCw,
  Pause,
  Play,
  KeyRound,
  Copy,
  ShieldCheck,
  ExternalLink,
} from "lucide-react";
import { api, send, formatDate, stateName, type User } from "./api";
import {
  PageTitle,
  Metric,
  Loading,
  ErrorBox,
  Empty,
  Link,
  Badge,
  Button,
  navigate,
} from "./ui";
import { services } from "./Landing";

export function useResource(path: string) {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    setData(null);
    api(path)
      .then((r) => {
        if (active) setData(r);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [path, revision]);
  return { data, error, reload: () => setRevision((r) => r + 1) };
}

export function Dashboard({ analytics = false }: { analytics?: boolean }) {
  const { data: d, error, reload } = useResource("/api/platform/analytics");
  return (
    <>
      <PageTitle
        eyebrow="Workspace"
        title={analytics ? "Analytics" : "Overview"}
        description={
          analytics
            ? "Operational measurements from your saved documents."
            : "A clear view of your documents, decisions and processing activity."
        }
        action={
          <Link to="/app/process" className="button primary">
            <Upload size={17} />
            Process document
          </Link>
        }
      />
      <ErrorBox error={error} />
      {!d ? (
        <Loading />
      ) : (
        <>
          <div className="metrics-grid">
            <Metric
              label="Documents"
              value={d.total_documents}
              hint="Your active library"
            />
            <Metric
              label="Text extracted"
              value={d.processed_documents}
              hint="OCR or direct extraction completed"
            />
            <Metric
              label="Awaiting review"
              value={d.waiting_for_review}
              hint="Field review, including stale reviews"
            />
            <Metric
              label="Failed jobs"
              value={d.jobs.failed || 0}
              hint="Saved automation failures"
            />
          </div>
          <div className="two-grid">
            <section className="card chart-card">
              <div className="card-title">
                <h3>Documents processed</h3>
                <button
                  className="icon-button"
                  onClick={reload}
                  aria-label="Refresh analytics"
                >
                  <RefreshCw size={16} />
                </button>
              </div>
              {d.processed_timeline.length ? (
                <>
                  <div
                    className="timeline"
                    role="img"
                    aria-label={d.processed_timeline
                      .map((x: any) => `${x.date}: ${x.count}`)
                      .join(", ")}
                  >
                    {d.processed_timeline.map((x: any) => (
                      <div className="timeline-column" key={x.date}>
                        <span>{x.count}</span>
                        <div
                          style={{
                            height: `${Math.max(8, (x.count / Math.max(...d.processed_timeline.map((y: any) => y.count))) * 140)}px`,
                          }}
                        />
                        <small>{x.date.slice(5)}</small>
                      </div>
                    ))}
                  </div>
                  <small>Upload date · Up to 30 recorded dates</small>
                </>
              ) : (
                <Empty title="Your activity starts here">
                  Upload a document to see your processing history.
                </Empty>
              )}
            </section>
            <section className="card chart-card">
              <h3>Document categories</h3>
              {Object.entries(d.categories).length ? (
                <div className="category-bars">
                  {Object.entries(d.categories).map(([k, v]) => (
                    <div key={k}>
                      <div>
                        <span>{stateName(k)}</span>
                        <strong>{Number(v)}</strong>
                      </div>
                      <div className="bar-track">
                        <div
                          style={{
                            width: `${(Number(v) / Math.max(d.total_documents, 1)) * 100}%`,
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty title="No categories yet">
                  Classification results will appear after processing.
                </Empty>
              )}
            </section>
          </div>
          <div className="metrics-grid compact">
            <Metric
              label="Approved reviews"
              value={d.approved_documents}
              hint="Current explicit human approvals"
            />
            <Metric
              label="Automation executions"
              value={d.executions}
              hint="Finished jobs; may include repeated documents"
            />
            <Metric
              label="Mean extraction duration"
              value={
                d.average_extraction_seconds === null
                  ? "—"
                  : `${d.average_extraction_seconds.toFixed(2)} s`
              }
              hint={`${d.duration_samples} saved extraction samples`}
            />
            <Metric
              label="Classification triage"
              value={d.classification_needs_review}
              hint="Model abstentions to inspect"
            />
          </div>
          <div className="alert">
            {d.metric_note} A successful extraction or automation job is not an
            approved document.
          </div>
          {analytics ? (
            <section className="card">
              <h3>Saved text extraction states</h3>
              <div className="status-summary">
                {Object.entries(d.ocr_statuses).map(([k, v]) => (
                  <span key={k}>
                    <Badge state={k} />
                    <strong>{Number(v)}</strong>
                  </span>
                ))}
              </div>
              <p className="muted">
                These are operational counts, not model precision or recall.
                Accuracy requires a separate labeled evaluation dataset.
              </p>
            </section>
          ) : (
            <>
              <div className="quick-actions">
                <Link to="/app/services" className="card">
                  Explore services
                  <ArrowRight size={18} />
                </Link>
                <Link to="/app/documents" className="card">
                  View document history
                  <ArrowRight size={18} />
                </Link>
                <Link to="/app/automation" className="card">
                  Manage automation
                  <ArrowRight size={18} />
                </Link>
              </div>
              <Activity short />
            </>
          )}
        </>
      )}
    </>
  );
}

export function Services() {
  return (
    <>
      <PageTitle
        eyebrow="Capabilities"
        title="Services"
        description="Choose a capability. All processing reuses the existing local pipeline."
      />
      <div className="feature-grid service-grid">
        {services.map((s) => (
          <article className="card feature" key={s.title}>
            <span className="feature-icon">
              <s.icon size={23} />
            </span>
            <h3>{s.title}</h3>
            <p>{s.text}</p>
            <p className="service-value">{s.value}</p>
            <span className="availability">
              <span className="dot" />
              {s.status}
            </span>
            <Link to={s.to} className="button secondary">
              Open service
              <ArrowRight size={15} />
            </Link>
          </article>
        ))}
      </div>
      <div className="alert">
        External n8n/email connectors require configuration and a separately
        assessed runtime. No payments, notifications to third parties or
        approval actions run automatically.
      </div>
    </>
  );
}

export function Process({ toast }: { toast: (m: string) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [auto, setAuto] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [drag, setDrag] = useState(false);
  const [preview, setPreview] = useState("");
  useEffect(() => {
    if (file?.type.startsWith("image/")) {
      const url = URL.createObjectURL(file);
      setPreview(url);
      return () => URL.revokeObjectURL(url);
    }
    setPreview("");
  }, [file]);
  function select(f: File | undefined) {
    setError("");
    if (!f) return;
    if (f.size > 10 * 1024 * 1024) {
      setError("Choose a file smaller than 10 MB.");
      return;
    }
    if (!/\.(pdf|png|jpe?g)$/i.test(f.name)) {
      setError("Supported formats are PDF, PNG and JPEG.");
      return;
    }
    setFile(f);
  }
  async function upload() {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      const doc = await api("/api/documents", { method: "POST", body: form });
      let message = "Document saved.";
      if (auto) {
        try {
          await api(`/api/platform/documents/${doc.id}/queue`, send("POST"));
          message = "Document saved and queued. Human approval remains manual.";
        } catch (e) {
          message =
            "Upload saved. Queueing was not confirmed; inspect automation status.";
        }
      }
      toast(message);
      navigate("/app/documents/" + doc.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageTitle
        eyebrow="New document"
        title="Process document"
        description="Upload one document, then inspect the text, category and extracted information."
      />
      <div className="process-layout">
        <section className="card upload-card">
          <h3>Choose your document</h3>
          <p className="muted">
            PDF, PNG, JPG or JPEG · Maximum 10 MB · One file at a time
          </p>
          <div
            className={"dropzone " + (drag ? "drag" : "")}
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDrag(false);
              select(e.dataTransfer.files[0]);
            }}
          >
            <Upload size={32} />
            <h3>{file ? file.name : "Drop a document here"}</h3>
            <p>or select a file from your computer</p>
            <label className="button secondary file-label">
              Choose file
              <input
                aria-label="Choose document file"
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                onChange={(e) => select(e.target.files?.[0])}
              />
            </label>
            {file && <small>{(file.size / 1024).toFixed(1)} KB selected</small>}
          </div>
          {preview && (
            <img
              className="upload-preview"
              src={preview}
              alt="Selected original image preview"
            />
          )}
          <div className="mode-choice">
            <label>
              <input
                type="checkbox"
                checked={auto}
                onChange={(e) => setAuto(e.target.checked)}
              />
              <span>
                <strong>Automatic processing</strong>
                <small>
                  Queue OCR, classification and fields using the local worker.
                </small>
              </span>
            </label>
          </div>
          <ErrorBox error={error} />
          <Button
            className="primary full"
            busy={busy}
            disabled={!file}
            onClick={upload}
          >
            {busy ? "Validating and saving…" : "Upload document"}
            <ArrowRight size={16} />
          </Button>
        </section>
        <aside className="card process-guide">
          <span className="feature-icon">
            <ShieldCheck />
          </span>
          <h3>What happens next?</h3>
          <ol>
            <li>Your file is validated and stored.</li>
            <li>Text is read directly or recognized with OCR.</li>
            <li>The local model predicts a category or abstains.</li>
            <li>Supported fields are extracted with evidence.</li>
            <li>You verify and explicitly approve the result.</li>
          </ol>
          <div className="alert">
            Files are private to your account. Unknown documents and unsupported
            schemas may require further investigation.
          </div>
          <p className="muted">
            PDF preview uses a download/text fallback. Multiple uploads are
            intentionally not enabled until batch behavior is verified.
          </p>
        </aside>
      </div>
    </>
  );
}

export function Activity({
  short = false,
  admin = false,
}: {
  short?: boolean;
  admin?: boolean;
}) {
  const { data, error } = useResource(
    admin ? "/api/platform/admin/audit" : "/api/platform/activity",
  );
  return (
    <section className={short ? "card" : ""}>
      {!short && (
        <PageTitle
          title={admin ? "Audit logs" : "Activity history"}
          description={
            admin
              ? "Recorded security and account actions. Document content and tokens are not included."
              : "Your recorded account and workspace actions."
          }
        />
      )}
      <div className="card-title">
        {short && <h3>Recent activity</h3>}
        {short && (
          <Link to="/app/activity" className="text-link">
            View all
            <ArrowRight size={14} />
          </Link>
        )}
      </div>
      <ErrorBox error={error} />
      {!data ? (
        <Loading />
      ) : !data.items.length ? (
        <Empty title="No actions recorded yet">
          Your saved actions will appear here.
        </Empty>
      ) : (
        <div className="activity-list">
          {data.items.slice(0, short ? 5 : 100).map((r: any) => (
            <div key={r.id}>
              <span className="activity-dot" />
              <div>
                <strong>{stateName(r.action)}</strong>
                {r.target && <small>{r.target}</small>}
                {admin && (
                  <small>Actor: {r.actor_id || "Anonymous attempt"}</small>
                )}
              </div>
              <time>{formatDate(r.created_at)}</time>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function Automation({ toast }: { toast: (m: string) => void }) {
  const w = useResource("/api/platform/workflow");
  const [filter, setFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const j = useResource(
    `/api/platform/jobs?limit=10&offset=${offset}${filter ? "&status=" + filter : ""}`,
  );
  const [error, setError] = useState("");
  const [secret, setSecret] = useState("");
  const [history, setHistory] = useState<any>(null);
  async function toggle() {
    try {
      await api(
        "/api/platform/workflow",
        send("PATCH", { enabled: !w.data.enabled }),
      );
      w.reload();
      toast("Workflow configuration saved. Existing jobs are retained.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function key() {
    try {
      const r = await api("/api/platform/workflow/ingress-key", send("POST"));
      setSecret(r.message);
      w.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <>
      <PageTitle
        title="Automation"
        description="Durable processing, visible execution history and explicit human approval."
        action={
          <button
            className="secondary"
            onClick={() => {
              j.reload();
              w.reload();
            }}
          >
            <RefreshCw size={16} />
            Refresh status
          </button>
        }
      />
      <ErrorBox error={error || w.error || j.error} />
      <div className="two-grid">
        <section className="card">
          <div className="card-title">
            <h3>Local document pipeline</h3>
            <Badge state={w.data?.enabled ? "available" : "paused"} />
          </div>
          <p>OCR → Classification → Fields → Human review</p>
          <p className="muted">
            Only explicitly queued documents run. Leases, checkpoints and
            bounded retries stay in PostgreSQL. Pausing stops new user
            queue/ingress requests; existing jobs are not cancelled.
          </p>
          {w.data && (
            <button className="secondary" onClick={toggle}>
              {w.data.enabled ? <Pause size={15} /> : <Play size={15} />}
              {w.data.enabled ? "Pause new requests" : "Enable new requests"}
            </button>
          )}
        </section>
        <section className="card">
          <h3>External integrations</h3>
          <div className="integration-row">
            <span>n8n / email</span>
            <Badge state="setup_required" />
          </div>
          <p className="muted">
            Legacy n8n is offline with unresolved advisories. Mailbox
            credentials are not configured. Importable templates use secure
            ingress; do not start an unassessed legacy runtime.
          </p>
          <p className="muted">
            The local worker already polls on a configured schedule. External
            retrieval schedules need a connected source.
          </p>
        </section>
      </div>
      <section className="card">
        <div className="card-title">
          <h3>Local folder automation</h3>
          <Badge state="setup_required" />
        </div>
        <p>
          Drop PDFs or images into a private folder on this PC. The local
          importer submits them to your account and the worker runs OCR,
          classification and field extraction. Review and approval stay manual.
        </p>
        <p className="muted">
          No paid API, n8n subscription or additional package is required. An
          operator must start the importer using your private integration file.
          Originals are retained; delivery receipts prevent duplicate imports
          after restarts. This card does not indicate that an importer is
          running.
        </p>
        <details>
          <summary>Operator setup</summary>
          <p className="muted">
            Create an integration key below, then use its private JSON file in
            PowerShell from the project folder. Keep the terminal open. Full
            setup and recovery instructions are in docs/FOLDER_AUTOMATION.md.
          </p>
          <pre className="code-block">
            {`.\\.venv\\Scripts\\python.exe -m scripts.folder_automation --credential-file "PRIVATE_FILE.json"`}
          </pre>
          <p className="muted">
            Default inbox: data/automation-inbox. PDF, PNG and JPEG, up to 10
            MB; direct files only. Failed processing is visible in Execution
            history.
          </p>
        </details>
      </section>
      <section className="card">
        <div className="card-title">
          <h3>Authenticated ingress</h3>
          <Badge
            state={w.data?.ingress_configured ? "configured" : "not_configured"}
          />
        </div>
        <p className="muted">
          A dedicated key binds incoming documents to your account. Only the
          server operator can retrieve it from private storage and transfer it
          into the integration vault.
        </p>
        <div className="button-row">
          <button className="secondary" onClick={key}>
            <KeyRound size={16} />
            {w.data?.ingress_configured
              ? "Rotate key"
              : "Create integration key"}
          </button>
          {w.data?.ingress_configured && (
            <button
              className="danger"
              onClick={async () => {
                try {
                  await api(
                    "/api/platform/workflow/ingress-key",
                    send("DELETE"),
                  );
                  setSecret("");
                  w.reload();
                  toast("Integration key revoked.");
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              Revoke key
            </button>
          )}
        </div>
        {secret && (
          <div className="secret-box">
            <strong>
              Server-side provisioning status. No credential is exposed here.
            </strong>
            <code>{secret}</code>
            <button className="secondary" onClick={() => setSecret("")}>
              Hide key
            </button>
          </div>
        )}
      </section>
      <section className="card">
        <div className="card-title">
          <h3>Execution history</h3>
          <select
            aria-label="Filter job status"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All statuses</option>
            {[
              "pending",
              "processing",
              "retry_pending",
              "failed",
              "ready_for_review",
              "needs_review",
            ].map((s) => (
              <option key={s} value={s}>
                {stateName(s)}
              </option>
            ))}
          </select>
        </div>
        {!j.data ? (
          <Loading />
        ) : !j.data.items.length ? (
          <Empty title="No matching jobs">
            Queue a document from its analysis page or upload in automatic mode.
          </Empty>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Step</th>
                  <th>Status</th>
                  <th>Attempts</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {j.data.items.map((r: any) => (
                  <tr key={r.id}>
                    <td>
                      <Link to={"/app/documents/" + r.document_id}>
                        {r.filename}
                      </Link>
                      {r.last_error && (
                        <small className="error-text">{r.last_error}</small>
                      )}
                    </td>
                    <td>{r.current_step}</td>
                    <td>
                      <Badge state={r.status} />
                    </td>
                    <td>
                      {r.attempts}/{r.max_attempts}
                    </td>
                    <td>
                      <button
                        className="quiet-button"
                        onClick={async () => {
                          try {
                            setHistory(
                              await api(`/api/platform/jobs/${r.id}/history`),
                            );
                          } catch (e) {
                            setError((e as Error).message);
                          }
                        }}
                      >
                        History
                      </button>
                      {r.retry_available && (
                        <button
                          className="quiet-button"
                          onClick={async () => {
                            try {
                              await api(
                                `/api/platform/jobs/${r.id}/retry`,
                                send("POST"),
                              );
                              j.reload();
                              toast("Retry saved.");
                            } catch (e) {
                              setError((e as Error).message);
                            }
                          }}
                        >
                          Retry
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="pagination">
          <button
            className="secondary"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - 10))}
          >
            Previous
          </button>
          <span>
            {j.data?.total || 0} jobs · Page {offset / 10 + 1}
          </span>
          <button
            className="secondary"
            disabled={!j.data || offset + 10 >= j.data.total}
            onClick={() => setOffset(offset + 10)}
          >
            Next
          </button>
        </div>
        {history && (
          <details open>
            <summary>Recorded job events</summary>
            <pre>{JSON.stringify(history, null, 2)}</pre>
          </details>
        )}
      </section>
    </>
  );
}

export function Settings({
  user,
  onUser,
  toast,
}: {
  user: User;
  onUser: (u: User) => void;
  toast: (m: string) => void;
}) {
  const [error, setError] = useState("");
  const sessions = useResource("/api/auth/sessions");
  const archive = useResource("/api/platform/archive");
  async function profile(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    try {
      const f = new FormData(e.currentTarget);
      const r = await api(
        "/api/auth/profile",
        send("PATCH", { name: f.get("name") }),
      );
      onUser(r.user);
      toast("Profile updated.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function password(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      const f = new FormData(form);
      await api(
        "/api/auth/password",
        send("POST", {
          current_password: f.get("current_password"),
          password: f.get("password"),
        }),
      );
      form.reset();
      sessions.reload();
      toast("Password updated. Other sessions were revoked.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <>
      <PageTitle
        title="Settings"
        description="Your profile, account security and retained documents."
      />
      <ErrorBox error={error} />
      <div className="two-grid">
        <section className="card">
          <h3>Profile</h3>
          <form onSubmit={profile}>
            <label>
              Display name
              <input
                name="name"
                defaultValue={user.name}
                required
                maxLength={100}
              />
            </label>
            <label>
              Email
              <input value={user.email} readOnly />
            </label>
            <label>
              Role
              <input value={user.role} readOnly />
            </label>
            <button className="primary">Save profile</button>
          </form>
        </section>
        <section className="card">
          <h3>Change password</h3>
          <form onSubmit={password}>
            <label>
              Current password
              <input
                name="current_password"
                type="password"
                autoComplete="current-password"
                required
              />
            </label>
            <label>
              New password
              <input
                name="password"
                type="password"
                minLength={12}
                maxLength={128}
                autoComplete="new-password"
                required
              />
            </label>
            <p className="muted">
              At least 12 characters. Changing it revokes other sessions.
            </p>
            <button className="secondary">Update password</button>
          </form>
        </section>
      </div>
      <section className="card">
        <h3>Active sessions</h3>
        <ErrorBox error={sessions.error} />
        {sessions.data?.items.map((s: any) => (
          <div className="session-row" key={s.id}>
            <div>
              <strong>{s.current ? "This session" : "Other session"}</strong>
              <small>
                Created {formatDate(s.created_at)} · Expires{" "}
                {formatDate(s.expires_at)}
              </small>
            </div>
            <button
              className="secondary"
              onClick={async () => {
                try {
                  await api("/api/auth/sessions/" + s.id, send("DELETE"));
                  if (s.current)
                    window.dispatchEvent(new Event("session-expired"));
                  else sessions.reload();
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              Revoke
            </button>
          </div>
        ))}
      </section>
      <section className="card">
        <h3>Archived documents</h3>
        <p className="muted">
          Archive is reversible. Original files, results and human reviews
          remain retained; no automatic physical deletion policy is enabled.
        </p>
        <ErrorBox error={archive.error} />
        {archive.data && !archive.data.items.length && (
          <p>No archived documents.</p>
        )}
        {archive.data?.items.map((d: any) => (
          <div className="session-row" key={d.id}>
            <span>{d.filename}</span>
            <button
              className="secondary"
              onClick={async () => {
                try {
                  await api(
                    "/api/platform/archive/" + d.id + "/restore",
                    send("POST"),
                  );
                  archive.reload();
                  toast("Document restored.");
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              Restore
            </button>
          </div>
        ))}
      </section>
    </>
  );
}

export function UserManagement({ toast }: { toast: (m: string) => void }) {
  const { data, error, reload } = useResource("/api/platform/admin/users");
  const [err, setErr] = useState("");
  const [url, setUrl] = useState("");
  return (
    <>
      <PageTitle
        title="User management"
        description="Invite people deliberately. New accounts always start as standard users."
      />
      <ErrorBox error={error || err} />
      <section className="card">
        <h3>Create invitation</h3>
        <form
          className="inline-form"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              const f = new FormData(e.currentTarget);
              const r = await api(
                "/api/platform/admin/invitations",
                send("POST", { email: f.get("email") }),
              );
              setUrl(r.url);
              toast(
                "Invitation created. Share it privately; no email was sent.",
              );
            } catch (e) {
              setErr((e as Error).message);
            }
          }}
        >
          <label>
            Recipient email
            <input type="email" name="email" required maxLength={254} />
          </label>
          <button className="primary">Create invitation</button>
        </form>
        {url && (
          <div className="secret-box">
            <strong>
              Private single-use link. Deliver to the intended recipient.
            </strong>
            <input
              aria-label="Private invitation or reset link"
              value={url}
              readOnly
            />
            <button className="secondary" onClick={() => setUrl("")}>
              Hide link
            </button>
          </div>
        )}
      </section>
      <section className="card">
        <h3>Workspace members</h3>
        {!data ? (
          <Loading />
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Access</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((u: any) => (
                  <tr key={u.id}>
                    <td>{u.name}</td>
                    <td>{u.email}</td>
                    <td>{u.role}</td>
                    <td>
                      <Badge state={u.active ? "active" : "disabled"} />
                    </td>
                    <td>
                      <button
                        className="quiet-button"
                        onClick={async () => {
                          try {
                            const r = await api(
                              "/api/platform/admin/users/" +
                                u.id +
                                "/reset-link",
                              send("POST"),
                            );
                            setUrl(r.url);
                          } catch (e) {
                            setErr((e as Error).message);
                          }
                        }}
                      >
                        Reset link
                      </button>
                      <button
                        className="quiet-button"
                        onClick={async () => {
                          try {
                            await api(
                              "/api/platform/admin/users/" + u.id,
                              send("PATCH", { active: !u.active }),
                            );
                            reload();
                            toast("Access updated.");
                          } catch (e) {
                            setErr((e as Error).message);
                          }
                        }}
                      >
                        {u.active ? "Disable" : "Enable"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

export function Monitoring() {
  const { data, error, reload } = useResource("/api/platform/admin/system");
  return (
    <>
      <PageTitle
        title="System monitoring"
        description="Backend-confirmed component configuration. Readiness is not a security certification."
        action={
          <button className="secondary" onClick={reload}>
            <RefreshCw size={16} />
            Refresh
          </button>
        }
      />
      <ErrorBox error={error} />
      {!data ? (
        <Loading />
      ) : (
        <section className="card">
          <table>
            <tbody>
              {Object.entries(data).map(([k, v]) => (
                <tr key={k}>
                  <th>{stateName(k)}</th>
                  <td>{String(v)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      <div className="alert">
        The published model and threshold remain unchanged. No inference
        accuracy percentage is inferred from operational status.
      </div>
    </>
  );
}
