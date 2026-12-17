"""Upload and browse document metadata."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.document import Document
from backend.app.schemas.classification import ClassificationRead
from backend.app.schemas.document import DocumentPage, DocumentRead
from backend.app.schemas.extraction import ExtractionRead
from backend.app.schemas.fields import FieldsRead
from backend.app.services.classifications import classify_document, stored_classification
from backend.app.services.documents import save_document
from backend.app.services.extractions import process_document, stored_result
from backend.app.services.previews import thumbnail
from backend.app.services.structured_fields import process_fields, stored_fields

router = APIRouter(prefix="/api/documents", tags=["Documents"])
Database = Annotated[Session, Depends(get_db)]


@router.post("", response_model=DocumentRead, status_code=201)
def upload_document(
    file: Annotated[UploadFile, File(description="One PDF, PNG, or JPEG, up to 10 MB")],
    response: Response,
    db: Database,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentRead:
    document = save_document(file, db, settings)
    response.headers["Location"] = f"/api/documents/{document.id}"
    return document


@router.get("", response_model=DocumentPage)
def list_documents(
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentPage:
    total = db.scalar(select(func.count()).select_from(Document)) or 0
    documents = db.scalars(
        select(Document)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return DocumentPage(
        items=[DocumentRead.model_validate(document) for document in documents],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(document_id: UUID, db: Database) -> DocumentRead:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return DocumentRead.model_validate(document)


@router.get("/{document_id}/preview", responses={200: {"content": {"image/png": {}}}})
def preview_document(
    document_id: UUID,
    db: Database,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return Response(
        thumbnail(document, settings),
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
        },
    )


@router.post(
    "/{document_id}/extract",
    response_model=ExtractionRead,
    responses={
        422: {"model": ExtractionRead},
        503: {"model": ExtractionRead},
        504: {"model": ExtractionRead},
    },
)
def extract_document(
    document_id: UUID,
    response: Response,
    db: Database,
    settings: Annotated[Settings, Depends(get_settings)],
    reprocess: bool = False,
) -> ExtractionRead:
    result, response.status_code = process_document(document_id, db, settings, reprocess=reprocess)
    return result


@router.get("/{document_id}/text", response_model=ExtractionRead)
def get_document_text(document_id: UUID, db: Database) -> ExtractionRead:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return stored_result(document)


@router.post(
    "/{document_id}/classify",
    response_model=ClassificationRead,
    responses={503: {"model": ClassificationRead}},
)
def classify_saved_text(
    document_id: UUID,
    response: Response,
    db: Database,
    settings: Annotated[Settings, Depends(get_settings)],
    reprocess: bool = False,
) -> ClassificationRead:
    """Run local ML on persisted text. Cached results remain until explicit reclassification."""
    result, response.status_code = classify_document(document_id, db, settings, reprocess=reprocess)
    return result


@router.get("/{document_id}/classification", response_model=ClassificationRead)
def get_classification(document_id: UUID, db: Database) -> ClassificationRead:
    """Retrieve the stored result without loading a model or repeating prediction."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return stored_classification(document)


@router.post(
    "/{document_id}/extract-fields",
    response_model=FieldsRead,
    responses={422: {"model": FieldsRead}, 503: {"model": FieldsRead}},
)
def extract_structured_information(
    document_id: UUID,
    response: Response,
    db: Database,
    reprocess: bool = False,
) -> FieldsRead:
    """Use saved text and classification; no OCR or ML execution is repeated."""
    result, response.status_code = process_fields(document_id, db, reprocess=reprocess)
    return result


@router.get("/{document_id}/fields", response_model=FieldsRead)
def get_structured_information(document_id: UUID, db: Database) -> FieldsRead:
    """Read persisted structured information without running extraction."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return stored_fields(document)
