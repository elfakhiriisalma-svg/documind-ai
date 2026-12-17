"""Opt-in durable automation; the browser never waits for worker processing."""

import streamlit as st

from frontend.api import ApiError, request_json


def automation_request(backend_url: str, method: str, path: str, **kwargs) -> dict:
    result = request_json(backend_url, method, "/api/platform" + path, **kwargs)
    if path == "/jobs" and "items" in result:
        result["jobs"] = result["items"]
    return result


def queue_document(backend_url: str, document_id: str) -> dict:
    return automation_request(backend_url, "POST", f"/documents/{document_id}/queue")["job"]


def render_automation(backend_url: str, document_id: str) -> None:
    with st.expander("Automatic Processing"):
        state_key = f"automation_job_{document_id}"
        if message := st.session_state.pop(f"automation_error_{document_id}", None):
            st.error(message)
        st.caption(
            "Only explicitly queued documents are processed. "
            "Human approval and exports remain manual."
        )
        if st.button("Queue automatic processing", key=f"auto_queue_{document_id}"):
            try:
                st.session_state[state_key] = queue_document(backend_url, document_id)
            except ApiError as exc:
                st.error(f"Queue request was not confirmed. {exc}")
            else:
                st.success("Durable job saved. The local worker will process it when available.")
        if st.button("Refresh automatic processing status", key=f"auto_refresh_{document_id}"):
            try:
                jobs = automation_request(backend_url, "GET", f"/documents/{document_id}/jobs")[
                    "jobs"
                ]
                st.session_state[state_key] = jobs[0] if jobs else None
            except ApiError as exc:
                st.error(str(exc))
        job = st.session_state.get(state_key)
        if not job:
            st.info("No job loaded. Queue this document or refresh its status.")
            return
        st.write(f"Status: {job['status']} · Current step: {job['current_step']}")
        st.caption(
            f"Job: {job['id']} | File: {job['filename']} | "
            f"Attempts: {job['attempts']}/{job['max_attempts']}"
        )
        st.caption(
            f"Created: {job['created_at']} | "
            f"Completed: {job.get('completed_at') or 'Not completed'}"
        )
        if job["status"] == "ready_for_review":
            st.success("Automatic processing is ready for explicit human review below.")
        elif job["status"] == "needs_review":
            st.warning(
                "Human review required. Inspect the saved classification and field warnings below."
            )
        elif job["status"] == "processing":
            st.info("A worker is processing this job. Refresh to read backend-confirmed progress.")
        elif job["status"] in ("pending", "retry_pending"):
            st.info("Job is durably queued; it remains saved if the worker is stopped.")
        if job.get("last_error"):
            st.error(f"{job['error_code']}: {job['last_error']}")
        if job["retry_available"] and st.button(
            "Retry automatic job", key=f"auto_retry_{document_id}"
        ):
            try:
                st.session_state[state_key] = automation_request(
                    backend_url, "POST", f"/jobs/{job['id']}/retry"
                )
            except ApiError as exc:
                st.error(str(exc))
            else:
                st.rerun()
        if st.button("Show automation history", key=f"auto_history_{document_id}"):
            try:
                st.json(
                    automation_request(backend_url, "GET", f"/jobs/{job['id']}/history"),
                    expanded=False,
                )
            except ApiError as exc:
                st.error(str(exc))
