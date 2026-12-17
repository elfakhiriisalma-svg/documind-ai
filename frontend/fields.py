"""Readable persisted field results, provenance and JSON export without editing."""

import json

import streamlit as st

from frontend.api import ApiError, extract_fields, request_json


def render_fields(backend_url: str, document_id: str) -> None:
    st.subheader("Extract Information")
    if notice := st.session_state.pop(f"fields_notice_{document_id}", None):
        st.success(notice)
    try:
        result = request_json(backend_url, "GET", f"/api/documents/{document_id}/fields")
        classification = request_json(
            backend_url, "GET", f"/api/documents/{document_id}/classification"
        )
    except ApiError as exc:
        st.error(f"Structured information could not be loaded. {exc}")
        return
    ready = classification.get("status") in ("classified", "needs_review")
    st.caption(f"Saved document category: {classification.get('category') or 'Not classified'}")
    force = st.checkbox(
        "Re-extract information",
        key=f"fields_reprocess_{document_id}",
        disabled=result.get("status") not in ("extracted", "needs_review", "unsupported"),
        help="Cached results are reused. A failed re-extraction preserves the prior valid result.",
    )
    if st.button("Extract Information", disabled=not ready, key=f"fields_extract_{document_id}"):
        with st.spinner("Extracting information from saved text…"):
            try:
                result = extract_fields(backend_url, document_id, reprocess=force)
            except ApiError as exc:
                st.error(str(exc))
            else:
                st.session_state[f"fields_notice_{document_id}"] = (
                    "Stored information loaded."
                    if result.get("cached")
                    else "Structured information saved."
                )
                st.rerun()
    status = result.get("status")
    if status == "not_extracted":
        st.info("Complete text extraction and classification, then extract information.")
        return
    if status == "failed":
        st.error(result.get("error") or "Structured information extraction failed.")
        return
    if status == "unsupported":
        st.info("No specialized extraction schema is currently available for this category.")
    if result.get("review_required"):
        st.warning("Review required. Ambiguous or missing important values have not been guessed.")
    if result.get("data") is not None:
        rows = []
        for field, value in result["data"].items():
            display = (
                "Not found"
                if value is None
                else json.dumps(value, ensure_ascii=False)
                if isinstance(value, (dict, list))
                else str(value)
            )
            rows.append({"Field": field, "Value": display})
        st.dataframe(rows, hide_index=True, width="stretch")
    if result.get("review_issues"):
        for issue in result["review_issues"]:
            st.caption(f"{issue.get('field') or 'Document'}: {issue['message']}")
    if result.get("evidence"):
        with st.expander("Field evidence from saved text"):
            st.dataframe(
                [
                    {
                        "Field": item["field"],
                        "Raw value": item["raw_value"],
                        "Evidence": item["snippet"],
                        "Start": item["start"],
                        "End": item["end"],
                    }
                    for item in result["evidence"]
                ],
                hide_index=True,
                width="stretch",
            )
    st.caption(
        "Compare with the OCR text above. Offsets refer to saved text; page mapping is unavailable."
    )
    st.caption(
        f"Extractor: {result.get('extractor_version')} · "
        f"Extracted (UTC): {result.get('extracted_at')} · "
        f"Duration: {result.get('processing_time_seconds', 0):.4f} s"
    )
    st.caption(
        "Machine generated fields use explainable rules; no field confidence probabilities "
        "are claimed. This download is not a human-approved review export."
    )
    st.download_button(
        "Download extracted information (.json)",
        data=json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name=f"{document_id}-fields.json",
        mime="application/json",
        key=f"fields_download_{document_id}",
    )
