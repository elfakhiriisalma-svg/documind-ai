"""Explicit authentication for the retained Streamlit interface."""

import httpx
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx


def request_credentials():
    if get_script_run_ctx(suppress_warning=True) is None:
        return {}
    return dict(st.session_state.get("identity_request", {}))


def ensure_authenticated(backend_url):
    st.caption(
        "New SaaS workspace: " + backend_url + " | This is the retained Streamlit interface."
    )
    if st.session_state.get("identity_request"):
        if st.sidebar.button("Sign out of legacy interface"):
            try:
                httpx.post(backend_url + "/api/auth/logout", **request_credentials(), timeout=5)
            finally:
                st.session_state.pop("identity_request", None)
                st.rerun()
        return
    st.title("Sign in to DocuMind AI")
    st.caption("Use an invited account. First administrator: python -m scripts.init_admin")
    with st.form("legacy_signin"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submit = st.form_submit_button("Sign in")
    if submit:
        try:
            with httpx.Client(base_url=backend_url, timeout=10) as client:
                token = client.get("/api/auth/csrf").json()["csrf_token"]
                response = client.post(
                    "/api/auth/login",
                    json={"email": email, "password": password},
                    headers={"X-CSRF-Token": token},
                )
                if response.status_code != 200:
                    st.error(
                        "Sign in failed. Check credentials or retry after the rate-limit interval."
                    )
                else:
                    st.session_state.identity_request = {
                        "cookies": dict(client.cookies),
                        "headers": {"X-CSRF-Token": response.json()["csrf_token"]},
                    }
                    st.rerun()
        except httpx.HTTPError:
            st.error("Backend unavailable. Start the configured application.")
    st.stop()
