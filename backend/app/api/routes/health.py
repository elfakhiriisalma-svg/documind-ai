"""Application liveness endpoint; this does not check database readiness."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


@router.get("/health", response_model=HealthResponse, summary="Check API liveness")
def health_check() -> HealthResponse:
    return HealthResponse()
