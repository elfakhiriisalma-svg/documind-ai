import { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Download,
  FileText,
  RefreshCw,
  Search,
  Upload,
  Check,
  Eye,
  Play,
} from "lucide-react";
import { api, send, formatDate, stateName, documentState } from "./api";
import {
  Badge,
  Button,
  Empty,
  ErrorBox,
  Link,
  Loading,
  PageTitle,
  navigate,
} from "./ui";
import { useResource } from "./Workspace";

export function Documents() {
  const [q, setQ] = useState(
    () => new URLSearchParams(location.search).get("q") || "",
  );
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [overall, setOverall] = useState("");
  const [sort, setSort] = useState("newest");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [offset, setOffset] = useState(0);
  const params = new URLSearchParams({
    q,
    sort,
    limit: "10",
    offset: String(offset),
  });
  if (category) params.set("category", category);
  if (overall) params.set("state", overall);
  if (status) params.set("status", status);
  if (from) params.set("date_from", from + "T00:00:00Z");
  if (to) params.set("date_to", to + "T23:59:59Z");
  const { data, error, reload } = useResource(
    "/api/platform/documents?" + params,
  );
  return (
    <>
      <PageTitle
        title="My documents"
        description="Your original files and saved processing results, in one private library."
        action={
          <Link className="button primary" to="/app/process">
            <Upload size={17} />
            Process document
          </Link>
        }
      />
      <section className="card">
        <div className="filters">
          <label className="search-input">
            <Search size={17} />
            <input
              aria-label="Search filenames"
              value={q}
              placeholder="Search filenames…"
              onChange={(e) => {
                setQ(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          <select
            aria-label="Category filter"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All categories</option>
            {[
              "invoice",
              "contract",
              "certificate",
              "form",
              "other",
              "unknown",
              "unclassified",
            ].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <select
            aria-label="Text extraction status filter"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All OCR states</option>
            {["uploaded", "processing", "processed", "failed"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <select
            aria-label="Processing state filter"
            value={overall}
            onChange={(e) => {
              setOverall(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All processing states</option>
            {[
              "pending",
              "processing",
              "completed",
              "needs_review",
              "failed",
            ].map((x) => (
              <option key={x} value={x}>
                {stateName(x)}
              </option>
            ))}
          </select>
          <select
            aria-label="Sort documents"
            value={sort}
            onChange={(e) => {
              setSort(e.target.value);
              setOffset(0);
            }}
          >
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="name">Filename A–Z</option>
          </select>
          <button
            className="icon-button"
            aria-label="Refresh documents"
            onClick={reload}
          >
            <RefreshCw size={17} />
          </button>
        </div>
        <div className="date-filters">
          <label>
            From
            <input
              type="date"
              value={from}
              onChange={(e) => {
                setFrom(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          <label>
            To
            <input
              type="date"
              value={to}
              onChange={(e) => {
                setTo(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          <span className="muted">Dates filter upload timestamps in UTC.</span>
        </div>
        <ErrorBox error={error} />
        {!data ? (
          <Loading />
        ) : !data.items.length ? (
          <Empty
            title="No matching documents"
            action={
              <Link to="/app/process" className="button primary">
                Upload a document
              </Link>
            }
          >
            Clear your filters or add your first file.
          </Empty>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Category</th>
                  <th>State</th>
                  <th>Text / Review</th>
                  <th>Uploaded</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.items.map((d: any) => (
                  <tr key={d.id}>
                    <td>
                      <Link
                        className="document-name"
                        to={"/app/documents/" + d.id}
                      >
                        <span className="file-icon">
                          <FileText size={19} />
                        </span>
                        {d.original_filename}
                      </Link>
                      <small>
                        {(d.file_size / 1024).toFixed(1)} KB ·{" "}
                        {d.content_type.split("/")[1]}
                      </small>
                    </td>
                    <td>
                      <Badge
                        state={d.classification_category || "unclassified"}
                      />
                    </td>
                    <td>
                      <Badge state={documentState(d)} />
                    </td>
                    <td>
                      <small>
                        {stateName(d.status)}
                        <br />
                        {stateName(d.review_status)}
                      </small>
                    </td>
                    <td>{formatDate(d.created_at)}</td>
                    <td>
                      <Link
                        to={"/app/documents/" + d.id}
                        aria-label={"Open " + d.original_filename}
                      >
                        <ArrowRight size={17} />
                      </Link>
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
            disabled={!offset}
            onClick={() => setOffset(Math.max(0, offset - 10))}
          >
            Previous
          </button>
          <span>
            {data?.total || 0} documents · Page {offset / 10 + 1}
          </span>
          <button
            className="secondary"
            disabled={!data || offset + 10 >= data.total}
            onClick={() => setOffset(offset + 10)}
          >
            Next
          </button>
        </div>
      </section>
      <p className="muted">
        Completed means a current approved human review. Original OCR and
        classification states remain visible separately.
      </p>
    </>
  );
}

export function DocumentDetails({
  id,
  toast,
}: {
  id: string;
  toast: (m: string) => void;
}) {
  const doc = useResource("/api/documents/" + id);
  const text = useResource(`/api/documents/${id}/text`);
  const classification = useResource(`/api/documents/${id}/classification`);
  const fields = useResource(`/api/documents/${id}/fields`);
  const savedState = useResource(`/api/platform/documents/${id}/state`);
  const [active, setActive] = useState("analysis");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [force, setForce] = useState(false);
  const [preview, setPreview] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [filename, setFilename] = useState("");
  function reload() {
    doc.reload();
    text.reload();
    classification.reload();
    fields.reload();
    savedState.reload();
  }
  async function run(stage: string) {
    setBusy(stage);
    setError("");
    try {
      await api(
        `/api/documents/${id}/${stage}${force ? "?reprocess=true" : ""}`,
        send("POST"),
      );
      reload();
      toast("Saved results refreshed.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  if (doc.error)
    return (
      <>
        <ErrorBox error={doc.error} />
        <Link to="/app/documents">Return to documents</Link>
      </>
    );
  if (!doc.data) return <Loading />;
  const d = doc.data,
    t = text.data,
    c = classification.data,
    f = fields.data;
  const approved = savedState.data?.review_status === "approved";
  const done = [
    true,
    t?.status === "processed",
    c?.status === "classified",
    !!f?.data,
    approved,
  ];
  return (
    <>
      <Link className="text-link" to="/app/documents">
        <ArrowLeft size={15} />
        My documents
      </Link>
      <PageTitle
        eyebrow="Document workspace"
        title={d.original_filename}
        description={`${(d.file_size / 1024).toFixed(1)} KB · Uploaded ${formatDate(d.created_at)}`}
        action={
          <button className="secondary" onClick={reload}>
            <RefreshCw size={16} />
            Refresh saved state
          </button>
        }
      />
      <div className="pipeline" aria-label="Document pipeline">
        {[
          "Uploaded",
          "Text",
          "Classification",
          "Fields",
          approved ? "Completed" : "Human validation",
        ].map((s, i) => (
          <span className={done[i] ? "done" : ""} key={s}>
            {done[i] ? (
              <Check size={15} />
            ) : (
              <span className="step-number">{i + 1}</span>
            )}
            {s}
            {i < 4 && <ArrowRight size={13} />}
          </span>
        ))}
      </div>
      <nav className="document-tabs" aria-label="Document sections">
        {["analysis", "human review", "original & metadata"].map((s) => (
          <button
            className={active === s ? "selected" : ""}
            key={s}
            onClick={() => setActive(s)}
          >
            {s}
          </button>
        ))}
      </nav>
      <ErrorBox
        error={error || text.error || classification.error || fields.error}
      />
      {active === "analysis" && (
        <>
          <div className="analysis-toolbar">
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={force}
                onChange={(e) => setForce(e.target.checked)}
              />
              Explicitly reprocess existing results
            </label>
            <button
              className="secondary"
              onClick={async () => {
                try {
                  await api(
                    `/api/platform/documents/${id}/queue`,
                    send("POST"),
                  );
                  toast("Job saved. Follow progress in Automation.");
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              <Play size={15} />
              Queue automatic processing
            </button>
          </div>
          <section className="card">
            <div className="card-title">
              <div>
                <span className="eyebrow">Stage 01</span>
                <h3>OCR & text extraction</h3>
              </div>
              <Button
                className="primary"
                busy={busy === "extract"}
                disabled={!!busy}
                onClick={() => run("extract")}
              >
                {t?.status === "processed"
                  ? "Load / reprocess text"
                  : "Extract text"}
              </Button>
            </div>
            {t?.status === "processed" ? (
              <>
                <div className="inline-metrics">
                  <span>
                    <strong>{t.method.toUpperCase()}</strong>Method
                  </span>
                  <span>
                    <strong>{t.page_count}</strong>Pages
                  </span>
                  <span>
                    <strong>{t.ocr_page_count}</strong>OCR pages
                  </span>
                  <span>
                    <strong>{t.processing_time_seconds.toFixed(2)} s</strong>
                    Extraction duration
                  </span>
                </div>
                <pre className="extracted-text">
                  {t.extracted_text || "No readable text found."}
                </pre>
                <button
                  className="secondary"
                  onClick={() => downloadText(t.extracted_text, id + ".txt")}
                >
                  <Download size={15} />
                  Download text
                </button>
                <small>Saved {formatDate(t.extracted_at)}</small>
              </>
            ) : (
              <Empty
                title={
                  t?.status === "failed"
                    ? "Extraction failed"
                    : "Ready to read your document"
                }
              >
                {t?.error || "Run extraction or queue the automatic pipeline."}
              </Empty>
            )}
          </section>
          <section className="card">
            <div className="card-title">
              <div>
                <span className="eyebrow">Stage 02</span>
                <h3>Document classification</h3>
              </div>
              <Button
                className="secondary"
                busy={busy === "classify"}
                disabled={t?.status !== "processed" || !!busy}
                onClick={() => run("classify")}
              >
                Classify document
              </Button>
            </div>
            {c?.category ? (
              <>
                <div className="classification-result">
                  <Badge state={c.category} />
                  {c.confidence !== null && (
                    <strong>
                      {(c.confidence * 100).toFixed(1)}%
                      <small>Model confidence estimate</small>
                    </strong>
                  )}
                </div>
                {c.status === "needs_review" && (
                  <div className="alert">
                    The model abstained: {stateName(c.reason)}. It has not
                    identified a supported category with sufficient evidence.
                  </div>
                )}
                <p className="muted">
                  Uncalibrated leading-candidate probability, not guaranteed
                  correctness. Other is a learned category; unknown is
                  abstention.
                </p>
                <small>
                  Model {c.model_version} · {formatDate(c.classified_at)}
                </small>
              </>
            ) : (
              <p className="muted">
                {c?.error ||
                  "Extract text before classifying with the preserved local model."}
              </p>
            )}
          </section>
          <section className="card">
            <div className="card-title">
              <div>
                <span className="eyebrow">Stage 03</span>
                <h3>Structured information</h3>
              </div>
              <Button
                className="secondary"
                busy={busy === "extract-fields"}
                disabled={
                  !["classified", "needs_review"].includes(c?.status) || !!busy
                }
                onClick={() => run("extract-fields")}
              >
                Extract information
              </Button>
            </div>
            {f?.review_required && (
              <div className="alert">
                Review required. Missing or ambiguous values were not guessed.
              </div>
            )}
            {f?.data ? (
              <table>
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Machine value</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(f.data).map(([k, v]) => (
                    <tr key={k}>
                      <td>{stateName(k)}</td>
                      <td>{value(v) || "Not found"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="muted">
                {f?.status === "unsupported"
                  ? "No specialized schema is available for this category."
                  : f?.error ||
                    "Complete classification, then extract supported fields."}
              </p>
            )}
            {f?.review_issues?.map((r: any, i: number) => (
              <p className="issue" key={i}>
                {r.field ? stateName(r.field) + ": " : ""}
                {r.message}
              </p>
            ))}
            {f?.evidence?.length > 0 && (
              <details>
                <summary>Exact evidence from saved text</summary>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Field</th>
                        <th>Evidence</th>
                        <th>Text offsets</th>
                      </tr>
                    </thead>
                    <tbody>
                      {f.evidence.map((e: any, i: number) => (
                        <tr key={i}>
                          <td>{e.field}</td>
                          <td>{e.snippet}</td>
                          <td>
                            {e.start}–{e.end}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            )}
            {f?.extractor_version && (
              <small>
                Rules {f.extractor_version} · {formatDate(f.extracted_at)} ·{" "}
                {(f.processing_time_seconds || 0).toFixed(4)} s. Offsets are
                characters, not page numbers.
              </small>
            )}
            {f?.data && (
              <div className="button-row">
                <button
                  className="primary"
                  onClick={() => setActive("human review")}
                >
                  <Eye size={15} />
                  Review and correct
                </button>
                <button
                  className="secondary"
                  onClick={() =>
                    downloadText(
                      JSON.stringify(f, null, 2),
                      id + "-machine.json",
                    )
                  }
                >
                  <Download size={15} />
                  Machine JSON
                </button>
              </div>
            )}
          </section>
        </>
      )}
      {active === "human review" && (
        <Review key={id} id={id} toast={toast} onChanged={savedState.reload} />
      )}
      {active === "original & metadata" && (
        <>
          <section className="card">
            <h3>Original document</h3>
            {d.content_type === "application/pdf" ? (
              <p className="muted">
                Inline PDF preview is not enabled. Download the preserved
                original and compare it with extracted text and evidence.
              </p>
            ) : (
              <>
                <button
                  className="secondary"
                  onClick={() => setPreview(!preview)}
                >
                  {" "}
                  {preview ? "Hide" : "Show"} original image preview
                </button>
                {preview && (
                  <img
                    className="document-preview"
                    src={`/api/documents/${id}/preview`}
                    alt="Re-encoded original image thumbnail"
                  />
                )}
              </>
            )}
            <a
              className="button secondary"
              href={`/api/platform/documents/${id}/original`}
            >
              <Download size={16} />
              Download original
            </a>
          </section>
          <section className="card">
            <details>
              <summary>Technical metadata</summary>
              <pre>{JSON.stringify(d, null, 2)}</pre>
            </details>
            <p className="muted">Document ID: {id}</p>
          </section>
          <section className="card">
            <h3>Archive document</h3>
            <p>
              Remove it from the active library while retaining the original,
              results, reviews and history. Restore it from Settings. No
              physical deletion occurs.
            </p>
            <button className="danger" onClick={() => setConfirm(!confirm)}>
              Archive document…
            </button>
            {confirm && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await api(
                      `/api/platform/documents/${id}`,
                      send("DELETE", { filename }),
                    );
                    toast("Document archived. Files and reviews retained.");
                    navigate("/app/documents");
                  } catch (e) {
                    setError((e as Error).message);
                  }
                }}
              >
                <label>
                  Type the exact filename to confirm
                  <input
                    value={filename}
                    onChange={(e) => setFilename(e.target.value)}
                    required
                  />
                </label>
                <button
                  className="danger"
                  disabled={filename !== d.original_filename}
                >
                  Confirm archive
                </button>
              </form>
            )}
          </section>
        </>
      )}
    </>
  );
}

export function value(v: unknown) {
  return v === null || v === undefined
    ? ""
    : typeof v === "object"
      ? JSON.stringify(v)
      : String(v);
}
function downloadText(content: string, name: string) {
  const url = URL.createObjectURL(
    new Blob([content], {
      type: name.endsWith(".json")
        ? "application/json;charset=utf-8"
        : "text/plain;charset=utf-8",
    }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Review({
  id,
  toast,
  onChanged,
}: {
  id: string;
  toast: (m: string) => void;
  onChanged: () => void;
}) {
  const { data: r, error, reload } = useResource(`/api/documents/${id}/review`);
  const [localError, setLocalError] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<any>(null);
  const [approved, setApproved] = useState(true);
  const [prepared, setPrepared] = useState(false);
  const base = `/api/documents/${id}`;
  async function action(kind: string, body: any) {
    setBusy(true);
    setLocalError("");
    setPrepared(false);
    try {
      await api(
        base + "/review" + (kind ? "/" + kind : ""),
        send(kind ? "POST" : "PATCH", body),
      );
      reload();
      onChanged();
      toast(
        kind === "approve"
          ? "Review explicitly approved."
          : "Review saved. Original machine values are unchanged.",
      );
    } catch (e) {
      setLocalError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function download(format: string) {
    try {
      const response = await fetch(
        base + `/export/${format}?approved=${approved}`,
        { credentials: "same-origin" },
      );
      if (!response.ok) {
        const body = await response.json();
        throw new Error(
          body.detail || "Export unavailable. Refresh the review.",
        );
      }
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = id + "-review." + format;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setLocalError((e as Error).message);
    }
  }
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!r) return;
    const form = new FormData(e.currentTarget);
    const changes: any = {};
    try {
      for (const field of Object.keys(r.fields)) {
        const action = String(form.get(field + "-decision"));
        if (action === "unreviewed") continue;
        const entry: any = { action, note: form.get(field + "-note") || null };
        if (action === "correct") {
          const raw = String(form.get(field + "-value") || "");
          entry.value = ["parties", "identified_fields"].includes(field)
            ? JSON.parse(raw)
            : raw;
        }
        changes[field] = entry;
      }
      await action("", {
        expected_revision: r.revision,
        expected_source_fingerprint: r.source_fingerprint,
        changes,
      });
    } catch (e) {
      setLocalError(
        "Check correction values. Arrays and objects require valid JSON.",
      );
    }
  }
  if (error)
    return (
      <section className="card">
        <h3>Human review is not ready</h3>
        <p>
          Current structured extraction for a supported category is required.
        </p>
        <ErrorBox error={error} />
      </section>
    );
  if (!r) return <Loading />;
  const disabled = r.stale || r.status === "approved";
  return (
    <>
      <section className="card">
        <div className="card-title">
          <div>
            <h3>Human verification</h3>
            <small>
              Revision {r.revision} · Source generation {r.generation}
            </small>
          </div>
          <Badge state={r.stale ? "stale" : r.status} />
        </div>
        <ErrorBox error={localError} />
        <p className="muted">
          Opening this page does not save, confirm or approve anything. Human
          decisions remain separate from the original machine text and values.
        </p>
        {r.stale ? (
          <div className="alert">
            This review belongs to an earlier extraction. Prior corrections are
            retained, not silently applied.
            <p>
              <Button
                className="secondary"
                busy={busy}
                disabled={!r.source_available}
                onClick={() =>
                  action("reopen", {
                    expected_revision: r.revision,
                    reset_for_current_source: true,
                  })
                }
              >
                Start review of current extraction
              </Button>
            </p>
          </div>
        ) : r.status === "approved" ? (
          <div className="alert success">
            Current review explicitly approved.
            <p>
              <Button
                className="secondary"
                busy={busy}
                onClick={() =>
                  action("reopen", { expected_revision: r.revision })
                }
              >
                Reopen review
              </Button>
            </p>
          </div>
        ) : (
          <div className="alert">
            Resolve every field, save the draft, then approve. Unsaved form
            edits are not submitted by the approval button.
          </div>
        )}
        <form onSubmit={save} key={r.revision}>
          {Object.entries(r.fields).map(([name, item]: [string, any]) => (
            <details className="review-field" key={name}>
              <summary>
                <span>{stateName(name)}</span>
                <span>
                  {value(item.value) || "Not found"}
                  <Badge state={item.state} />
                </span>
              </summary>
              <div className="review-editor">
                <div className="machine-evidence">
                  <small>Original machine value</small>
                  <strong>{value(item.machine_value) || "Not found"}</strong>
                  {r.machine_snapshot.evidence
                    ?.filter(
                      (e: any) =>
                        e.field === name || e.field.startsWith(name + "."),
                    )
                    .map((e: any, i: number) => (
                      <blockquote key={i}>{e.snippet}</blockquote>
                    ))}
                </div>
                <label>
                  Decision
                  <select
                    name={name + "-decision"}
                    defaultValue={
                      {
                        unreviewed: "unreviewed",
                        confirmed: "confirm",
                        corrected: "correct",
                        cleared: "clear",
                        unresolved: "unresolved",
                      }[item.state as string] || "unreviewed"
                    }
                    disabled={disabled}
                  >
                    <option value="unreviewed">Leave unreviewed</option>
                    <option value="confirm">Confirm machine value</option>
                    <option value="correct">Correct value</option>
                    <option value="clear">
                      Clear value (reviewed absence)
                    </option>
                    <option value="unresolved">Unresolved</option>
                  </select>
                </label>
                <label>
                  Correction value
                  <textarea
                    name={name + "-value"}
                    defaultValue={value(item.value)}
                    disabled={disabled}
                    rows={2}
                  />
                  <small>
                    Used only with Correct value. Dates should be unambiguous.
                    Lists/objects require JSON.
                  </small>
                </label>
                <label>
                  Explanation
                  <input
                    name={name + "-note"}
                    defaultValue={item.note || ""}
                    disabled={disabled}
                    maxLength={1000}
                  />
                </label>
              </div>
            </details>
          ))}
          <Button
            className="primary"
            busy={busy}
            disabled={disabled}
            type="submit"
          >
            Save review draft
          </Button>
        </form>
        {!disabled && (
          <div className="approval-row">
            <p>
              Approval applies only to the saved draft. All fields must be
              resolved; monetary values require an explicit currency.
            </p>
            <Button
              className="secondary"
              busy={busy}
              disabled={r.revision === 0}
              onClick={() =>
                action("approve", { expected_revision: r.revision })
              }
            >
              <Check size={16} />
              Approve saved review
            </Button>
          </div>
        )}
      </section>
      <section className="card">
        <h3>Review history</h3>
        <button
          className="secondary"
          onClick={async () => {
            try {
              setHistory(await api(base + "/review/history?limit=100"));
            } catch (e) {
              setLocalError((e as Error).message);
            }
          }}
        >
          Load review history
        </button>
        {history && (
          <>
            <p>{history.total} saved events · Latest 100 shown</p>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Revision</th>
                    <th>Action</th>
                    <th>Field</th>
                    <th>Note</th>
                    <th>Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {history.items.map((e: any) => (
                    <tr key={e.id}>
                      <td>{e.revision}</td>
                      <td>{e.action}</td>
                      <td>{e.field || "Document"}</td>
                      <td>{e.note || "—"}</td>
                      <td>{formatDate(e.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary>Full retained audit and source generations</summary>
              <pre>{JSON.stringify(history, null, 2)}</pre>
            </details>
          </>
        )}
      </section>
      {r.source_available && (
        <section className="card">
          <h3>Export reviewed information</h3>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={approved}
              onChange={(e) => {
                setApproved(e.target.checked);
                setPrepared(false);
              }}
            />
            Require current approved review
          </label>
          <p className="muted">
            {approved
              ? "The backend checks current approval on every download."
              : "Unapproved export retains machine/draft provenance. Stale corrections do not replace current values."}
          </p>
          <button
            className="secondary"
            disabled={approved && (r.status !== "approved" || r.stale)}
            onClick={() => setPrepared(true)}
          >
            Prepare JSON and CSV exports
          </button>
          {prepared && (
            <div className="button-row">
              <button className="primary" onClick={() => download("json")}>
                <Download size={15} />
                Reviewed JSON
              </button>
              <button className="secondary" onClick={() => download("csv")}>
                <Download size={15} />
                Reviewed CSV
              </button>
            </div>
          )}
        </section>
      )}
    </>
  );
}
