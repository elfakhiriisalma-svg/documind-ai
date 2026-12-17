"""Optional domain fields and independently persisted structured-processing results."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DomainFields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class InvoiceFields(DomainFields):
    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    total_amount: Decimal | None = None
    currency: str | None = None


class ContractFields(DomainFields):
    contract_title: str | None = None
    contract_reference: str | None = None
    parties: list[str] | None = None
    signing_date: date | None = None
    effective_date: date | None = None
    expiration_date: date | None = None
    contract_amount: Decimal | None = None
    currency: str | None = None


class CertificateFields(DomainFields):
    certificate_type: str | None = None
    certificate_number: str | None = None
    issuer: str | None = None
    recipient_name: str | None = None
    issue_date: date | None = None
    expiration_date: date | None = None


class FormFields(DomainFields):
    form_title: str | None = None
    form_reference: str | None = None
    applicant_name: str | None = None
    submission_date: date | None = None
    identified_fields: dict[str, str | None] | None = None


FIELD_SCHEMAS = {
    "invoice": InvoiceFields,
    "contract": ContractFields,
    "certificate": CertificateFields,
    "form": FormFields,
}


class Evidence(BaseModel):
    field: str
    raw_value: str
    snippet: str
    start: int = Field(ge=0, description="Character offset into the unchanged saved text")
    end: int = Field(ge=0)
    # No page claim: existing extraction stores joined text, not page offsets.


class ReviewIssue(BaseModel):
    field: str | None = None
    code: str
    message: str


class FieldPayload(BaseModel):
    data: InvoiceFields | ContractFields | CertificateFields | FormFields | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    review_issues: list[ReviewIssue] = Field(default_factory=list)
    review_required: bool = False


class FieldsRead(FieldPayload):
    document_id: UUID
    status: Literal["not_extracted", "extracted", "needs_review", "unsupported", "failed"]
    category: str | None = None
    extractor_version: str | None = None
    extracted_at: datetime | None = None
    processing_time_seconds: float | None = None
    error: str | None = None
    error_code: str | None = None
    cached: bool = False
    previous_result_available: bool = False

    @field_validator("extracted_at")
    @classmethod
    def as_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).astimezone(
            timezone.utc
        )
