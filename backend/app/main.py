"""FastAPI entry point: python -m uvicorn backend.app.main:app --reload."""

import logging
import secrets
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.app.api.router import api_router
from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.services.identity import require_user


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.app_env == "production" and (
        not settings.session_secure or not settings.public_base_url.startswith("https://")
    ):
        raise RuntimeError("Production requires HTTPS PUBLIC_BASE_URL and SESSION_SECURE=true.")
    application = FastAPI(
        title=settings.app_name,
        description=(
            "Intelligent Document Processing Platform — "
            "OCR, ML classification, structured information and human review."
        ),
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    application.include_router(api_router)
    # Local deployment: reject DNS-rebinding hostnames. testserver is the
    # in-process test harness's non-public hostname.
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[
            "127.0.0.1",
            "localhost",
            "[::1]",
            "testserver",
            urlsplit(settings.public_base_url).hostname,
        ],
    )

    @application.middleware("http")
    async def browser_origin_guard(request: Request, call_next):
        length = request.headers.get("content-length", "0")
        if length.isdigit() and int(length) > 11 * 1024 * 1024:
            return JSONResponse(
                status_code=413, content={"detail": "Request exceeds the 11 MB transport limit."}
            )
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin is not None:
            if origin not in {
                "http://127.0.0.1:8000",
                "http://localhost:8000",
                "http://127.0.0.1:8501",
                "http://localhost:8501",
                settings.public_base_url.rstrip("/"),
            }:
                return JSONResponse(
                    status_code=403, content={"detail": "Untrusted browser origin."}
                )
        # Browser cross-site protection; not local-user authentication.
        # Native clients (Streamlit, n8n) normally send no Origin header.
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-DocuMind-Application"] = "1"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        else:
            response.headers.setdefault(
                "Content-Security-Policy",
                (
                    "default-src 'self'; script-src 'self'; "
                    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                    "font-src 'self'; connect-src 'self'; object-src 'none'; "
                    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
                ),
            )
        if settings.session_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @application.exception_handler(SQLAlchemyError)
    async def database_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        # Avoid returning SQL statements, connection strings, or credentials to the UI.
        logging.getLogger(__name__).error("Database operation failed (%s).", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Database unavailable or schema not initialized. "
                "Check PostgreSQL connectivity and apply Alembic migrations."
            },
        )

    @application.get("/openapi.json", include_in_schema=False, dependencies=[Depends(require_user)])
    def schema():
        return get_openapi(title=settings.app_name, version="1.0.0", routes=application.routes)

    @application.get("/docs", include_in_schema=False, dependencies=[Depends(require_user)])
    def docs():
        nonce = secrets.token_urlsafe(24)
        response = get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="DocuMind AI API",
            swagger_js_url="/vendor/swagger/swagger-ui-bundle.js",
            swagger_css_url="/vendor/swagger/swagger-ui.css",
            swagger_favicon_url="/vendor/swagger/favicon-32x32.png",
        )
        html = response.body.decode().replace("<script>", '<script nonce="' + nonce + '">')
        html = html.replace(
            "SwaggerUIBundle({",
            """SwaggerUIBundle({
          requestInterceptor: (request) => {
            const pair = document.cookie.split('; ').find(x => x.startsWith('documind_csrf='));
            if (pair) request.headers['X-CSRF-Token'] = decodeURIComponent(pair.split('=')[1]);
            return request;
          },""",
        )
        from fastapi.responses import HTMLResponse

        return HTMLResponse(
            html,
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": (
                    "default-src 'self'; script-src 'self' 'nonce-" + nonce + "'; "
                    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                    "connect-src 'self'; frame-ancestors 'none'"
                ),
            },
        )

    build = settings.frontend_build_dir
    build = build if build.is_absolute() else PROJECT_ROOT / build
    if (build / "assets").is_dir():
        application.mount("/assets", StaticFiles(directory=build / "assets"), name="web-assets")
    if (build / "vendor").is_dir():
        application.mount("/vendor", StaticFiles(directory=build / "vendor"), name="web-vendor")

    @application.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/") or path.startswith("assets/"):
            raise HTTPException(404, "Not found.")
        index = build / "index.html"
        if not index.is_file():
            return JSONResponse(
                status_code=503,
                content={
                    "detail": ("Frontend build missing. Run npm ci and npm run build in web/.")
                },
            )
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return application


app = create_app()
