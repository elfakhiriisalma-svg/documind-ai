"""Show actual stored predictions, abstentions, and explicit reclassification."""

from datetime import datetime

import streamlit as st

from frontend.api import ApiError, classify_document, request_json

CATEGORY_NAMES = {
    "invoice": "Invoice · Facture",
    "contract": "Contract · Contrat",
    "certificate": "Certificate · Attestation / Certificat",
    "form": "Form · Formulaire",
    "other": "Other documents",
    "unknown": "Unknown · Needs review",
}


def render_classification(backend_url: str, document_id: str) -> None:
    st.subheader("Document Classification")
    if notice := st.session_state.pop(f"classification_notice_{document_id}", None):
        st.success(notice)
    try:
        text = request_json(backend_url, "GET", f"/api/documents/{document_id}/text")
        result = request_json(backend_url, "GET", f"/api/documents/{document_id}/classification")
    except ApiError as exc:
        st.error(f"Classification data could not be loaded. {exc}")
        return
    extracted = text.get("status") == "processed" and isinstance(text.get("extracted_text"), str)
    has_result = result.get("status") in ("classified", "needs_review")
    force = st.checkbox(
        "Reclassify using the current model",
        disabled=not has_result,
        key=f"reclassify_{document_id}",
        help="A normal request uses the stored result. A failed reclassification preserves it.",
    )
    if st.button("Classify Document", disabled=not extracted, key=f"classify_{document_id}"):
        with st.spinner("Classifying saved text with the local ML model…"):
            try:
                result = classify_document(backend_url, document_id, reprocess=force)
            except ApiError as exc:
                st.error(str(exc))
            else:
                st.session_state[f"classification_notice_{document_id}"] = (
                    "Stored classification loaded."
                    if result.get("cached")
                    else "Classification saved."
                )
                st.rerun()
    if not extracted:
        st.info("Extract text first to enable classification.")
    status = result.get("status")
    if status == "failed":
        st.error(result.get("error") or "Classification failed. Correct the issue and retry.")
    elif has_result:
        category = CATEGORY_NAMES.get(result["category"], result["category"])
        if status == "needs_review":
            st.warning(f"{category}. The model abstained; human review is required.")
            st.caption(f"Reason: {result.get('reason', 'uncertain')}")
        else:
            st.success(f"Predicted category: {category}")
        if result.get("confidence") is not None:
            st.metric("Model confidence estimate", f"{result['confidence']:.1%}")
            st.caption(
                "Uncalibrated probability for the leading candidate; not guaranteed accuracy."
            )
        st.caption(f"Model version: {result['model_version']}")
        timestamp = datetime.fromisoformat(result["classified_at"].replace("Z", "+00:00"))
        st.caption(f"Classified (UTC): {timestamp:%Y-%m-%d %H:%M:%S}")
    else:
        st.info("This document has not been classified.")
    st.caption("Synthetic-data ML prototype. Predictions require verification on real documents.")
