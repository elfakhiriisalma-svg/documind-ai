"""Render extraction controls and actual persisted text for the selected document."""

import streamlit as st

from frontend.api import ApiError, extract_document, request_json


def render_extraction(backend_url: str, document_id: str) -> None:
    st.subheader("OCR and Text Extraction")
    if notice := st.session_state.pop(f"extraction_notice_{document_id}", None):
        st.success(notice)
    try:
        result = request_json(backend_url, "GET", f"/api/documents/{document_id}/text")
    except ApiError as exc:
        st.error(f"Stored text could not be loaded. {exc}")
        result = None

    has_result = result is not None and result.get("status") == "processed"
    force = st.checkbox(
        "Reprocess the stored result",
        value=False,
        disabled=not has_result,
        key=f"reprocess_{document_id}",
        help="A normal request uses cached text. Reprocessing replaces it only on success.",
    )
    if st.button("Extract Text", type="primary", key=f"extract_{document_id}"):
        with st.spinner("Extracting digital text and recognizing scanned pages…"):
            try:
                result = extract_document(backend_url, document_id, reprocess=force)
            except ApiError as exc:
                st.error(str(exc))
            else:
                st.session_state[f"extraction_notice_{document_id}"] = (
                    "Stored result loaded." if result.get("cached") else "Text extraction saved."
                )
                # Reload history/details and enable reprocessing using committed backend state.
                st.rerun()

    if result is None:
        return
    if result["status"] == "failed":
        st.error(
            result.get("error") or "Extraction failed. Retry after correcting the reported issue."
        )
        return
    if result["status"] != "processed":
        st.info("Text has not been extracted yet. Click Extract Text to begin.")
        return

    method, pages, ocr_pages = st.columns(3)
    method.metric("Method", result["method"].upper())
    pages.metric("Pages", result["page_count"])
    ocr_pages.metric("OCR pages", result["ocr_page_count"])
    st.caption(
        f"Processing time: {result['processing_time_seconds']:.2f} s · "
        f"Extracted: {result['extracted_at']}"
    )
    text = result["extracted_text"]
    if not text.strip():
        st.info("Extraction completed successfully, but no readable text was found.")
    else:
        st.caption("Use the copy icon in the text block to copy the extracted text.")
        with st.container(height=320, border=True):
            st.code(text, language=None, wrap_lines=True)
    st.download_button(
        "Download text (.txt)",
        data=text.encode("utf-8"),
        file_name=f"{document_id}.txt",
        mime="text/plain; charset=utf-8",
        key=f"text_download_{document_id}",
        width="stretch",
    )
