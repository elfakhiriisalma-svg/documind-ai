"""DocuMind AI: native tabs compose the existing processing and review controls."""

import os
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from frontend.api import ApiError, request_json, upload_document
from frontend.automation import automation_request, queue_document, render_automation
from frontend.classification import render_classification
from frontend.extraction import render_extraction
from frontend.fields import render_fields
from frontend.identity import ensure_authenticated
from frontend.review import render_review
from frontend.workspace import render_dashboard, render_details, render_monitor

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
backend_url = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
PAGE_SIZE = 10


def format_date(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")


def reset_library():
    st.session_state.history_offset = 0
    st.session_state.pop("selected_document_id", None)


def remember_document():
    # Keep the opened document independent of a widget's lifecycle when native
    # tabs remount after programmatic navigation or options change after upload.
    st.session_state.selected_document_id = st.session_state.library_document_picker


def open_tab(label):
    st.session_state.pending_tab = label
    st.rerun()


st.set_page_config(page_title="DocuMind AI", page_icon=":material/description:", layout="wide")
ensure_authenticated(backend_url)
st.session_state.setdefault("history_offset", 0)
st.session_state.setdefault("upload_version", 0)
if target := st.session_state.pop("pending_tab", None):
    st.session_state.workspace_tabs = target
st.markdown(
    """<style>
.block-container {max-width:1480px;padding-top:2rem;padding-bottom:3rem;}
h1,h2,h3 {letter-spacing:-.025em;}
[data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;}
[data-testid="stSidebar"] {border-right:1px solid #e2e8f0;}
</style>""",
    unsafe_allow_html=True,
)
with st.sidebar:
    st.title("DocuMind AI")
    st.caption("Intelligent Document Processing Platform")
    st.divider()
    st.caption("Upload → analyze → verify → export")
    st.button("Refresh connection and history", width="stretch")
    try:
        reachable = request_json(backend_url, "GET", "/health", timeout=3).get("status") == "ok"
    except ApiError:
        reachable = False
    if reachable:
        st.success("Connected — FastAPI is reachable.")
    else:
        st.error("Backend unavailable — start FastAPI and refresh.")
    st.caption("API liveness does not verify PostgreSQL, OCR, the model or queue workers.")
    st.divider()
    st.caption("Local academic prototype · Synthetic evaluation · Human approval required")

st.title("DocuMind AI")
st.markdown(
    "Turn documents into traceable information. Extract locally, inspect evidence, "
    "and keep people in control of the final result."
)
if notice := st.session_state.pop("upload_notice", None):
    st.success(notice)
    st.caption(
        "Your uploaded document is selected. Open Document Analysis or Human Review to continue."
    )
labels = [
    "Dashboard",
    "Upload Documents",
    "Document Library",
    "Document Analysis",
    "Human Review",
    "Automation Monitor",
    "About / System",
]
overview, upload_tab, library_tab, analysis_tab, review_tab, monitor_tab, about_tab = st.tabs(
    labels, key="workspace_tabs", on_change="rerun"
)
with overview:
    render_dashboard(backend_url)

with upload_tab, st.container(border=True):
    st.subheader("Upload a document")
    st.caption("PDF, PNG, JPG, or JPEG · Maximum 10 MB per file")
    processing_mode = st.radio(
        "Processing mode",
        ["Manual", "Automatic Processing"],
        index=0,
        horizontal=True,
        help="The local Python worker processes queued jobs; approval and export remain manual.",
    )
    selected = st.file_uploader(
        "Choose a document",
        type=["pdf", "png", "jpg", "jpeg"],
        accept_multiple_files=False,
        key=f"upload_{st.session_state.upload_version}",
    )
    if selected:
        st.caption(f"Selected size: {selected.size / 1024:,.1f} KB")
    if st.button(
        "Upload document",
        type="primary",
        disabled=selected is None or not reachable,
        width="stretch",
    ):
        with st.spinner("Validating, storing the file, and saving metadata…"):
            try:
                document = upload_document(
                    backend_url, selected.name, selected.getvalue(), selected.type
                )
            except ApiError as exc:
                st.error(str(exc))
            else:
                st.session_state.upload_notice = (
                    "Document uploaded and metadata saved successfully."
                )
                st.session_state.history_offset = 0
                st.session_state.upload_version += 1
                st.session_state.selected_document_id = document["id"]
                for key, value in (
                    ("library_search", ""),
                    ("category_filter", "All"),
                    ("ocr_filter", "All"),
                    ("review_filter", "All"),
                ):
                    st.session_state[key] = value
                if processing_mode == "Automatic Processing":
                    try:
                        st.session_state[f"automation_job_{document['id']}"] = queue_document(
                            backend_url, document["id"]
                        )
                    except ApiError as exc:
                        st.session_state[f"automation_error_{document['id']}"] = (
                            f"Upload was saved, but automatic queueing was not confirmed. {exc}"
                        )
                st.rerun()
    st.caption("File contents are validated by the backend before storage.")

    if st.session_state.get("selected_document_id"):
        if st.button("Open document analysis"):
            open_tab("Document Analysis")

selected_id, details = None, None
with library_tab:
    st.header("Document Library")
    st.caption("Filters run on the backend. Each page contains at most 10 documents.")
    search, category_col, status_col, review_col = st.columns([2, 1, 1, 1])
    q = search.text_input(
        "Filename search", key="library_search", on_change=reset_library, max_chars=255
    )
    category = category_col.selectbox(
        "Category",
        ["All", "invoice", "contract", "certificate", "form", "other", "unknown", "unclassified"],
        key="category_filter",
        on_change=reset_library,
    )
    status = status_col.selectbox(
        "OCR status",
        ["All", "uploaded", "processing", "processed", "failed"],
        key="ocr_filter",
        on_change=reset_library,
    )
    review = review_col.selectbox(
        "Review status",
        ["All", "not_ready", "pending_review", "in_review", "needs_review", "approved", "stale"],
        key="review_filter",
        on_change=reset_library,
    )
    params = {"limit": PAGE_SIZE, "offset": st.session_state.history_offset}
    params.update(
        {
            key: value
            for key, value in (
                ("q", q),
                ("category", category),
                ("ocr_status", status),
                ("review_status", review),
            )
            if value and value != "All"
        }
    )
    try:
        page = request_json(backend_url, "GET", "/api/workspace/documents", params=params)
    except ApiError as exc:
        st.error(f"Document history could not be loaded. {exc}")
        page = None
    if page is not None:
        documents, total = page["items"], page["total"]
        st.caption(f"{total} matching document(s) · Newest first · Dates in UTC")
        if not documents:
            st.info("No documents match these filters. Clear filters or upload a document.")
        else:
            rows = []
            try:
                states = automation_request(
                    backend_url,
                    "GET",
                    "/document-statuses",
                    params={"document_ids": [item["id"] for item in documents]},
                )["statuses"]
            except ApiError:
                states = None
            for item in documents:
                # Scoped status metadata is fetched once per bounded library page.
                job_state = (
                    (states.get(item["id"]) or "Not queued")
                    if states is not None
                    else "Unavailable"
                )
                rows.append(
                    {
                        "Filename": item["original_filename"],
                        "Type": item["content_type"].split("/")[-1].upper(),
                        "Uploaded (UTC)": format_date(item["created_at"]),
                        "Classification": item.get("classification_category") or "Unclassified",
                        "OCR status": item["status"],
                        "Classification status": item.get("classification_status")
                        or "not_classified",
                        "Review": item["review_status"],
                        "Automation": job_state,
                    }
                )
            st.dataframe(rows, hide_index=True, width="stretch")
        previous, center, following = st.columns([1, 2, 1])
        if previous.button("Previous", disabled=st.session_state.history_offset == 0):
            st.session_state.history_offset = max(0, st.session_state.history_offset - PAGE_SIZE)
            st.session_state.pop("selected_document_id", None)
            st.rerun()
        center.caption(f"Page {st.session_state.history_offset // PAGE_SIZE + 1}")
        if following.button("Next", disabled=st.session_state.history_offset + PAGE_SIZE >= total):
            st.session_state.history_offset += PAGE_SIZE
            st.session_state.pop("selected_document_id", None)
            st.rerun()
        options = {
            item["id"]: f"{item['original_filename']} · {item['id'][:8]}" for item in documents
        }
        opened = st.session_state.get("selected_document_id")
        if opened and opened not in options:
            try:
                opened_details = request_json(backend_url, "GET", f"/api/documents/{opened}")
                options[opened] = f"Opened document: {opened_details['original_filename']}"
            except ApiError:
                st.session_state.pop("selected_document_id", None)
        if options:
            st.session_state.library_document_picker = st.session_state.get(
                "selected_document_id"
            ) or next(iter(options))
            selected_id = st.selectbox(
                "Select a document from this page",
                list(options),
                format_func=options.get,
                key="library_document_picker",
                on_change=remember_document,
            )
            st.session_state.selected_document_id = selected_id
            left, right = st.columns(2)
            if left.button("Analyze selected document"):
                open_tab("Document Analysis")
            if right.button("Review selected document"):
                open_tab("Human Review")
            try:
                details = request_json(backend_url, "GET", f"/api/documents/{selected_id}")
            except ApiError as exc:
                st.error(f"Document details could not be loaded. {exc}")

with analysis_tab:
    if selected_id and details:
        render_details(backend_url, selected_id, details)
        st.divider()
        render_extraction(backend_url, selected_id)
        st.divider()
        render_classification(backend_url, selected_id)
        st.divider()
        render_fields(backend_url, selected_id)
    else:
        st.info("Select a document in Document Library or upload a new document to begin analysis.")
with review_tab:
    if selected_id and details:
        st.caption(f"Selected document: {details['original_filename']}")
        render_review(backend_url, selected_id)
    else:
        st.info("Select a document first. Human review requires current structured results.")
with monitor_tab:
    render_monitor(backend_url)
    if selected_id:
        st.divider()
        st.subheader("Selected document controls")
        render_automation(backend_url, selected_id)
with about_tab:
    st.header("About DocuMind AI")
    st.markdown("**A local academic AI prototype for verifiable document processing.**")
    st.markdown(
        "FastAPI · Streamlit · PostgreSQL / SQLAlchemy · Tesseract / PyMuPDF · "
        "scikit-learn TF-IDF + Logistic Regression · explainable field rules · Python queue worker"
    )
    st.info(
        "Only trusted local use is verified. Full end-user authentication/authorization "
        "is not implemented. Automation uses a separate scoped token."
    )
    st.caption(
        "Documents stay local. No paid AI API or generative model is used. "
        "Model confidence is uncalibrated; synthetic evaluation is not real-world accuracy."
    )
    st.caption(
        "Automatic processing uses the existing PostgreSQL queue with a local Python worker. "
        "Legacy n8n data is retained offline; Node and Docker are not required."
    )
    st.caption(
        "Named audit, milestone and p2-worker uploads are fictional verification samples. "
        "Their saved processing results are real and included in dashboard totals."
    )
    st.markdown(
        "**Documentation:** README.md · docs/FINAL_PROJECT_REPORT.md · "
        "docs/DEMO_GUIDE.md · docs/automation.md"
    )
    st.caption("System credentials and internal filesystem configuration are never displayed here.")
