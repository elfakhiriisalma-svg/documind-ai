"""Small HTTP client with user-facing errors and no automatic upload retries."""

import httpx

from frontend.identity import request_credentials


class ApiError(Exception):
    """A backend or network failure that the dashboard can display safely."""


def download_preview(backend_url: str, document_id: str) -> bytes:
    try:
        response = httpx.request(
            "GET",
            f"{backend_url}/api/documents/{document_id}/preview",
            timeout=10,
            **request_credentials(),
        )
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise ApiError("Preview unavailable. Check the backend and retry.") from exc
    if response.status_code != 200:
        raise ApiError("The image preview is unavailable. Use its saved text and evidence.")
    if not response.headers.get("content-type", "").startswith("image/png"):
        raise ApiError("The preview response was not a safe image.")
    return response.content


def request_json(
    backend_url: str,
    method: str,
    path: str,
    *,
    expected_status: int = 200,
    timeout: float = 10.0,
    **kwargs,
) -> dict:
    identity = request_credentials()
    if identity:
        kwargs.setdefault("cookies", identity["cookies"])
        kwargs["headers"] = {**identity["headers"], **kwargs.get("headers", {})}
    try:
        response = httpx.request(method, f"{backend_url}{path}", timeout=timeout, **kwargs)
    except httpx.TimeoutException as exc:
        message = "The backend request timed out."
        if method in ("POST", "PATCH"):
            if path.startswith("/api/automation"):
                message += " Automation outcome is unknown; refresh job status before retrying."
            elif "/review" in path:
                message += " Review outcome is unknown; refresh the saved review before retrying."
            elif path.endswith("/extract"):
                message += (
                    " Extraction outcome is unknown; refresh the stored text before retrying."
                )
            elif path.endswith("/classify"):
                message += (
                    " Classification outcome is unknown; refresh the stored result before retrying."
                )
            elif path.endswith("/extract-fields"):
                message += " Field extraction outcome is unknown; refresh stored information first."
            else:
                message += " Upload outcome is unknown; refresh history before trying again."
        raise ApiError(message) from exc
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise ApiError("Cannot reach the backend. Start FastAPI and check BACKEND_URL.") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise ApiError(
            f"The backend returned an invalid response (HTTP {response.status_code})."
        ) from exc
    if response.status_code != expected_status:
        detail = (
            (payload.get("detail") or payload.get("error")) if isinstance(payload, dict) else None
        )
        message = (
            detail if isinstance(detail, str) else "The backend could not complete this request."
        )
        if isinstance(payload, dict) and payload.get("previous_result_available"):
            operation = (
                "classification"
                if path.endswith("/classify")
                else "structured extraction"
                if path.endswith("/extract-fields")
                else "extraction"
            )
            message += f" The previous successful {operation} is preserved."
        raise ApiError(f"HTTP {response.status_code}: {message}")
    if not isinstance(payload, dict):
        raise ApiError("The backend returned an unexpected response shape.")
    return payload


def upload_document(backend_url: str, filename: str, content: bytes, content_type: str) -> dict:
    document = request_json(
        backend_url,
        "POST",
        "/api/documents",
        expected_status=201,
        timeout=30.0,
        files={"file": (filename, content, content_type)},
    )
    if not document.get("id") or document.get("status") != "uploaded":
        raise ApiError("Upload confirmation was invalid. Refresh history before trying again.")
    return document


def extract_document(backend_url: str, document_id: str, *, reprocess: bool = False) -> dict:
    # Backend permits at most 600 seconds; the client leaves time for the final DB response.
    result = request_json(
        backend_url,
        "POST",
        f"/api/documents/{document_id}/extract",
        timeout=610.0,
        params={"reprocess": str(reprocess).lower()},
    )
    if result.get("status") != "processed" or not isinstance(result.get("extracted_text"), str):
        raise ApiError("The backend did not return a successful extraction result.")
    return result


def classify_document(backend_url: str, document_id: str, *, reprocess: bool = False) -> dict:
    result = request_json(
        backend_url,
        "POST",
        f"/api/documents/{document_id}/classify",
        timeout=30.0,
        params={"reprocess": str(reprocess).lower()},
    )
    if result.get("status") not in ("classified", "needs_review") or not result.get("category"):
        raise ApiError("The backend did not return a valid classification result.")
    return result


def extract_fields(backend_url: str, document_id: str, *, reprocess: bool = False) -> dict:
    result = request_json(
        backend_url,
        "POST",
        f"/api/documents/{document_id}/extract-fields",
        timeout=30.0,
        params={"reprocess": str(reprocess).lower()},
    )
    if result.get("status") not in ("extracted", "needs_review", "unsupported"):
        raise ApiError("The backend did not return a persisted structured extraction result.")
    return result


def download_export(
    backend_url: str, document_id: str, format_name: str, *, approved: bool = False
) -> bytes:
    if format_name not in ("json", "csv"):
        raise ValueError("Unsupported export format.")
    try:
        response = httpx.request(
            "GET",
            f"{backend_url}/api/documents/{document_id}/export/{format_name}",
            params={"approved": str(approved).lower()},
            timeout=30.0,
            **request_credentials(),
        )
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise ApiError("Export download failed. Check the backend and retry.") from exc
    if response.status_code != 200:
        try:
            detail = response.json().get("detail")
        except (ValueError, AttributeError):
            detail = None
        raise ApiError(f"HTTP {response.status_code}: {detail or 'The export is unavailable.'}")
    expected = "application/json" if format_name == "json" else "text/csv"
    if not response.headers.get("content-type", "").startswith(expected):
        raise ApiError("The backend returned an unexpected export format.")
    return response.content
