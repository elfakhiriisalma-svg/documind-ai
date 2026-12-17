"""Read-only presentation helpers for the final local document workspace."""

import streamlit as st

from frontend.api import ApiError, request_json
from frontend.automation import automation_request


def render_dashboard(backend_url):
    st.header("Workspace overview")
    st.caption(
        "Saved database state. Extraction, classification, review and jobs are separate stages."
    )
    try:
        data = request_json(backend_url, "GET", "/api/workspace/summary")
    except ApiError as exc:
        st.error(f"Overview unavailable. {exc}")
        return
    for column, (label, value) in zip(
        st.columns(4),
        [
            ("Uploaded documents", data["total_documents"]),
            ("Text extracted", data["processed_documents"]),
            ("Waiting for field review", data["waiting_for_review"]),
            ("Current approved reviews", data["approved_documents"]),
        ],
        strict=True,
    ):
        with column, st.container(border=True):
            st.metric(label, value)
    st.caption(
        f"Classification triage: {data['classification_needs_review']} document(s). "
        "Stale approvals are excluded from current approved reviews."
    )
    if not data["total_documents"]:
        st.info(
            "Your workspace is empty. Start in Upload Documents; processing defaults to Manual."
        )
        return
    for column, title, values in zip(
        st.columns(2),
        ["Document categories", "Text extraction states"],
        [data["categories"], data["ocr_statuses"]],
        strict=True,
    ):
        with column, st.container(border=True):
            st.subheader(title)
            st.bar_chart(
                [{"State": k.replace("_", " "), "Documents": v} for k, v in values.items()],
                x="State",
                y="Documents",
                color="#0f766e",
                height=250,
            )
    try:
        jobs = automation_request(backend_url, "GET", "/summary")
    except ApiError:
        st.caption(
            "Automation totals unavailable. See Automation Monitor for configuration/status."
        )
    else:
        counts = jobs["statuses"]
        st.info(
            f"Automation: {jobs['total']} stored jobs · "
            f"{counts.get('failed', 0)} failed · {counts.get('retry_pending', 0)} retry pending. "
            "Job totals include history and do not represent document approval."
        )


def render_details(backend_url, document_id, details):
    st.header(details["original_filename"])
    st.caption(f"Document ID: {document_id} · Uploaded (UTC): {details['created_at']}")
    st.caption(f"{details['content_type']} · {details['file_size'] / 1024:,.1f} KB")
    try:
        text = request_json(backend_url, "GET", f"/api/documents/{document_id}/text")
        classification = request_json(
            backend_url, "GET", f"/api/documents/{document_id}/classification"
        )
        fields = request_json(backend_url, "GET", f"/api/documents/{document_id}/fields")
        stages = [
            ("Uploaded", True),
            ("Text extracted", text["status"] == "processed"),
            ("Classified", classification["status"] == "classified"),
            (
                "Fields extracted",
                fields["status"] in ("extracted", "needs_review")
                and fields.get("data") is not None,
            ),
            ("Ready for field review", fields.get("data") is not None),
        ]
        st.caption(
            " → ".join(label + (" ✓" if done else " · pending / review") for label, done in stages)
        )
        if classification.get("category") in ("other", "unknown"):
            st.info(
                "Other is a learned catch-all category; unknown means the model abstained. "
                "CVs and unfamiliar documents have no dedicated field schema. "
                "Inspect the saved text; missing fields are never invented."
            )
    except ApiError as exc:
        st.error(f"Pipeline state could not be refreshed. {exc}")
    with st.expander("Original document preview"):
        if details["content_type"] == "application/pdf":
            st.info(
                "PDF preview is not enabled. Use extracted text and exact field evidence below. "
                "The original PDF remains preserved in local storage."
            )
        else:
            if st.button("Preview original image", key=f"preview_{document_id}"):
                from frontend.api import download_preview

                try:
                    st.session_state[f"preview_bytes_{document_id}"] = download_preview(
                        backend_url, document_id
                    )
                except ApiError as exc:
                    st.error(str(exc))
            if image := st.session_state.get(f"preview_bytes_{document_id}"):
                st.image(
                    image, caption="Re-encoded thumbnail of the original image", width="stretch"
                )
    with st.expander("Technical metadata (optional)"):
        st.json(details, expanded=False)


def render_monitor(backend_url):
    st.header("Automation Monitor")
    st.caption(
        "Saved PostgreSQL jobs. Refresh for confirmed progress; "
        "API health does not prove worker activity."
    )
    st.button("Refresh automation monitor")
    status = st.selectbox(
        "Job status",
        [
            "All",
            "pending",
            "processing",
            "retry_pending",
            "failed",
            "ready_for_review",
            "needs_review",
        ],
        key="monitor_filter",
        on_change=_reset_monitor,
    )
    offset = st.session_state.setdefault("monitor_offset", 0)
    try:
        page = automation_request(
            backend_url,
            "GET",
            "/jobs",
            params={
                "limit": 10,
                "offset": offset,
                **({"status": status} if status != "All" else {}),
            },
        )
    except ApiError as exc:
        st.info(f"Automation monitor unavailable. {exc}")
        return
    st.caption(f"{page['total']} matching job(s) · Page {offset // 10 + 1}")
    if page["jobs"]:
        st.dataframe(
            [
                {
                    "Job ID": j["id"],
                    "Document": j["filename"],
                    "Document ID": j["document_id"],
                    "Step": j["current_step"],
                    "Status": j["status"],
                    "Attempts": f"{j['attempts']}/{j['max_attempts']}",
                    "Last error": j["last_error"] or "—",
                    "Created (UTC)": j["created_at"],
                    "Completed (UTC)": j["completed_at"] or "—",
                }
                for j in page["jobs"]
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.info("No matching automation jobs. Queue a document explicitly to begin.")
    left, right = st.columns(2)
    if left.button("Previous jobs", disabled=offset == 0):
        st.session_state.monitor_offset = max(0, offset - 10)
        st.rerun()
    if right.button("Next jobs", disabled=offset + 10 >= page["total"]):
        st.session_state.monitor_offset = offset + 10
        st.rerun()


def _reset_monitor():
    st.session_state.monitor_offset = 0
