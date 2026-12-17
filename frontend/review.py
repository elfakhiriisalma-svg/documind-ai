"""Explicit saved drafts, source-safe approval and actual backend export bytes."""

import json

import streamlit as st

from backend.app.services.field_extraction import DATE_FIELDS, MONEY_FIELDS
from frontend.api import ApiError, download_export, request_json

DECISIONS = {
    "Leave unreviewed": None,
    "Confirm machine value": "confirm",
    "Correct value": "correct",
    "Clear value (reviewed absence)": "clear",
    "Unresolved": "unresolved",
}
STATE_DECISIONS = {
    "unreviewed": "Leave unreviewed",
    "confirmed": "Confirm machine value",
    "corrected": "Correct value",
    "cleared": "Clear value (reviewed absence)",
    "unresolved": "Unresolved",
}


def value_text(value) -> str:
    return (
        ""
        if value is None
        else json.dumps(value, ensure_ascii=False)
        if isinstance(value, (dict, list))
        else str(value)
    )


def audit_text(value):
    """Keep full machine snapshots in optional technical history, not table cells."""
    if value is None:
        return "—"
    if "state" in value:
        return f"{value['state']}: {value_text(value.get('value')) or 'Not found'}"
    if "status" in value:
        return value["status"]
    if "generation" in value:
        return f"Source generation {value['generation']} (snapshot retained)"
    return "Recorded details; see technical audit"


def render_review(backend_url: str, document_id: str) -> None:
    st.subheader("Review & Correct Information")
    if message := st.session_state.pop(f"review_notice_{document_id}", None):
        st.success(message)
    base = f"/api/documents/{document_id}"
    try:
        review = request_json(backend_url, "GET", base + "/review")
    except ApiError as exc:
        if "HTTP 409" in str(exc) and "Current structured extraction" in str(exc):
            st.info("Extract information for a supported category before reviewing.")
        else:
            st.error(f"Review could not be loaded. {exc}")
        return
    revision = review["revision"]
    token = f"{document_id}_{revision}"
    st.caption(
        f"Review state: {review['status']} · Revision: {revision} · "
        f"Generation: {review['generation']}"
    )
    st.caption(
        "Opening this panel does not save or confirm anything. "
        "Reviewer attribution requires future authentication."
    )
    disabled = review["stale"] or review["status"] == "approved"
    if review["stale"]:
        st.warning(
            "This review belongs to an earlier extraction. "
            "Prior corrections are preserved and are not applied to current values."
        )
        if review["source_available"] and st.button(
            "Start review of current extraction", key=f"review_reset_{token}"
        ):
            _workflow(
                backend_url,
                base,
                document_id,
                "reopen",
                {"expected_revision": revision, "reset_for_current_source": True},
            )
    elif review["status"] == "approved":
        st.success("Explicitly approved human review. Reopen before making corrections.")
        if st.button("Reopen review", key=f"review_reopen_{token}"):
            _workflow(backend_url, base, document_id, "reopen", {"expected_revision": revision})
    else:
        st.info("Draft values are unapproved. Resolve every field explicitly before approval.")
    st.caption(
        "Machine generated values and exact evidence stay unchanged. "
        "Human corrected values are saved separately. Human approved requires explicit approval. "
        "Missing, unreviewed or unresolved values need a decision."
    )
    st.dataframe(
        [
            {
                "Field": field.replace("_", " ").title(),
                "Machine generated": value_text(item["machine_value"]) or "Not found",
                "Review value": value_text(item["value"]) or "Not found / cleared",
                "Review state": item["state"],
                "Source evidence": " | ".join(
                    e["snippet"]
                    for e in review["machine_snapshot"]["evidence"]
                    if e["field"] == field
                )[:400]
                or "No exact evidence",
            }
            for field, item in review["fields"].items()
        ],
        hide_index=True,
        width="stretch",
    )
    with st.form(f"review_form_{token}"):
        decisions = {}
        for field, item in review["fields"].items():
            kind = (
                "date"
                if field in DATE_FIELDS
                else "money (exact text)"
                if field in MONEY_FIELDS
                else "JSON"
                if field in ("parties", "identified_fields")
                else "text"
            )
            with st.expander(f"{field} · {item['state']}"):
                st.write(f"Machine value: {value_text(item['machine_value']) or 'Not found'}")
                st.caption(f"Field type: {kind} · State: {item['state']}")
                snippets = [
                    e["snippet"]
                    for e in review["machine_snapshot"]["evidence"]
                    if e["field"] == field or e["field"].startswith(field + ".")
                ]
                for snippet in snippets:
                    st.text(snippet)
                for issue in review["machine_snapshot"]["review_issues"]:
                    if issue.get("field") == field:
                        st.caption(issue["message"])
                decision = st.selectbox(
                    f"Decision: {field}",
                    list(DECISIONS),
                    index=list(DECISIONS).index(STATE_DECISIONS[item["state"]]),
                    key=f"review_action_{token}_{field}",
                    disabled=disabled,
                )
                value = st.text_area(
                    f"Review value: {field}",
                    value=value_text(item["value"]),
                    help="Used only with Correct value. Arrays and objects require JSON. "
                    "Dates should be unambiguous.",
                    key=f"review_value_{token}_{field}",
                    disabled=disabled,
                )
                note = st.text_input(
                    f"Explanation: {field}",
                    value=item.get("note") or "",
                    max_chars=1000,
                    key=f"review_note_{token}_{field}",
                    disabled=disabled,
                )
                decisions[field] = (decision, value, note)
        submitted = st.form_submit_button("Save review draft", disabled=disabled)
    if submitted:
        try:
            changes = {}
            for field, (decision, value, note) in decisions.items():
                action = DECISIONS[decision]
                if action is None:
                    continue
                change = {"action": action, "note": note or None}
                if action == "correct":
                    change["value"] = (
                        json.loads(value) if field in ("parties", "identified_fields") else value
                    )
                changes[field] = change
            request_json(
                backend_url,
                "PATCH",
                base + "/review",
                json={
                    "expected_revision": revision,
                    "expected_source_fingerprint": review["source_fingerprint"],
                    "changes": changes,
                },
            )
        except (ApiError, ValueError) as exc:
            st.error(f"Review save was not confirmed. {exc}")
        else:
            st.session_state[f"review_notice_{document_id}"] = (
                "Review draft saved. Machine values are unchanged."
            )
            st.rerun()
    if not disabled:
        st.caption(
            "Approval applies to the saved draft. "
            "Unsaved form inputs are not submitted by approval."
        )
        if st.button("Approve saved review", key=f"review_approve_{token}", disabled=revision == 0):
            _workflow(backend_url, base, document_id, "approve", {"expected_revision": revision})
    with st.expander("Review history"):
        if st.button("Load review history", key=f"review_history_{token}"):
            try:
                history = request_json(
                    backend_url, "GET", base + "/review/history", params={"limit": 100}
                )
                st.caption(f"{history['total']} saved audit event(s); latest 100 shown.")
                if history["items"]:
                    st.dataframe(
                        [
                            {
                                "Revision": e["revision"],
                                "Action": e["action"],
                                "Field": e["field"] or "Document",
                                "Previous": audit_text(e["previous"]),
                                "Saved": audit_text(e["new"]),
                                "Note": e["note"] or "—",
                                "Timestamp (UTC)": e["created_at"],
                            }
                            for e in history["items"]
                        ],
                        hide_index=True,
                        width="stretch",
                    )
                else:
                    st.info("No human decisions have been saved for this document.")
                with st.expander("Technical audit and retained source generations"):
                    st.json(history, expanded=False)
            except ApiError as exc:
                st.error(str(exc))
    if not review["source_available"]:
        return
    st.caption(
        "Exports label machine, draft and approved values. "
        "Stale corrections never replace current machine values."
    )
    approved = st.checkbox(
        "Require approved export",
        value=review["status"] == "approved",
        key=f"review_export_approved_{token}",
    )
    if approved:
        st.caption(
            "Approved-only export: the backend requires a current, explicitly approved review."
        )
    else:
        st.warning(
            "Unapproved export: machine/draft values retain their provenance. "
            "Stale corrections are excluded from the current effective values."
        )
    export_key = f"review_exports_{token}_{approved}"
    if st.button("Prepare JSON and CSV exports", key=f"review_exports_prepare_{token}"):
        st.session_state[export_key] = True
    if st.session_state.get(export_key):
        # Refresh backend bytes on each display so concurrent source/review changes
        # cannot leave an old approved download presented as the current result.
        try:
            prepared = (
                download_export(backend_url, document_id, "json", approved=approved),
                download_export(backend_url, document_id, "csv", approved=approved),
            )
        except ApiError as exc:
            st.error(str(exc))
        else:
            st.download_button(
                "Download reviewed JSON",
                data=prepared[0],
                file_name=f"{document_id}-review.json",
                mime="application/json",
                key=f"review_download_json_{token}",
            )
            st.download_button(
                "Download reviewed CSV",
                data=prepared[1],
                file_name=f"{document_id}-review.csv",
                mime="text/csv",
                key=f"review_download_csv_{token}",
            )


def _workflow(backend_url: str, base: str, document_id: str, action: str, payload: dict) -> None:
    try:
        request_json(backend_url, "POST", base + "/review/" + action, json=payload)
    except ApiError as exc:
        st.error(str(exc))
    else:
        st.session_state[f"review_notice_{document_id}"] = (
            "Review approved." if action == "approve" else "Review opened for explicit review."
        )
        st.rerun()
