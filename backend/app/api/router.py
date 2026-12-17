"""Register feature routers here as the application grows."""

from fastapi import APIRouter, Depends

from backend.app.api.routes import (
    auth,
    automation,
    documents,
    health,
    ingress,
    platform,
    reviews,
    workspace,
)
from backend.app.services.identity import require_user

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(ingress.router)
api_router.include_router(platform.router)
api_router.include_router(documents.router, dependencies=[Depends(require_user)])
api_router.include_router(reviews.router, dependencies=[Depends(require_user)])
api_router.include_router(automation.router)
api_router.include_router(workspace.router, dependencies=[Depends(require_user)])
