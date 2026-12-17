"""Explainable bilingual field rules over unchanged saved text, without OCR or ML."""

import re
from dataclasses import dataclass

from backend.app.schemas.fields import FIELD_SCHEMAS, Evidence, FieldPayload, ReviewIssue
from backend.app.services.field_normalization import (
    clean,
    currency_candidates,
    parse_date,
    parse_money,
)

EXTRACTOR_VERSION = "rules-1.1.0"
MAX_TEXT_LENGTH = 1_000_000

# Specific bilingual labels select context; generic amounts/names are never guessed.
ALIASES = {
    "invoice": {
        "invoice_number": (
            "Invoice Number",
            "Invoice No.",
            "Invoice No",
            "Invoice #",
            "Facture N°",
            "N° facture",
            "Numéro de facture",
            "Numéro facture",
        ),
        "invoice_date": ("Invoice Date", "Date de facture", "Date facture", "Date"),
        "due_date": ("Due Date", "Payment Due", "Échéance", "Date échéance", "Date d'échéance"),
        "supplier_name": (
            "Supplier",
            "Supplier Name",
            "Seller",
            "Vendor",
            "Company",
            "Fournisseur",
            "Vendeur",
            "Société",
        ),
        "customer_name": ("Customer", "Customer Name", "Buyer", "Bill To", "Client", "Acheteur"),
        "subtotal": ("Subtotal", "Sub-total", "Sous-total", "Total HT", "Montant HT"),
        "tax_amount": ("Tax Amount", "Tax", "VAT", "TVA", "Montant TVA"),
        "total_amount": (
            "Grand Total",
            "Total Amount",
            "Amount Due",
            "Total TTC",
            "Net à payer",
            "Total",
        ),
        "currency": ("Currency", "Devise"),
    },
    "contract": {
        "contract_title": ("Contract Title", "Agreement Title", "Titre du contrat", "Titre"),
        "contract_reference": (
            "Contract Reference",
            "Contract Number",
            "Agreement Reference",
            "Référence contrat",
            "Référence du contrat",
            "Référence",
        ),
        "parties": (
            "Party",
            "Party 1",
            "Party 2",
            "Party 3",
            "Parties",
            "Employer",
            "Employee",
            "Landlord",
            "Tenant",
            "Partie",
            "Partie 1",
            "Partie 2",
            "Partie 3",
            "Employeur",
            "Salarié",
            "Bailleur",
            "Locataire",
        ),
        "signing_date": ("Signing Date", "Date Signed", "Date de signature", "Date signature"),
        "effective_date": ("Effective Date", "Start Date", "Date d'effet", "Date de début"),
        "expiration_date": (
            "Expiration Date",
            "Expiry Date",
            "End Date",
            "Date d'expiration",
            "Date de fin",
        ),
        "contract_amount": (
            "Contract Amount",
            "Contract Value",
            "Montant du contrat",
            "Montant contrat",
            "Valeur du contrat",
        ),
        "currency": ("Currency", "Devise"),
    },
    "certificate": {
        "certificate_type": ("Certificate Type", "Type de certificat", "Type d'attestation"),
        "certificate_number": (
            "Certificate Number",
            "Certificate No.",
            "Certificate #",
            "Numéro de certificat",
            "Numéro certificat",
            "Certificat N°",
        ),
        "issuer": ("Issuer", "Issued By", "Émetteur", "Émis par", "Délivré par", "Organisme"),
        "recipient_name": (
            "Recipient",
            "Recipient Name",
            "Awarded To",
            "Bénéficiaire",
            "Titulaire",
            "Nom du bénéficiaire",
        ),
        "issue_date": ("Issue Date", "Date Issued", "Date de délivrance", "Date d'émission"),
        "expiration_date": (
            "Expiration Date",
            "Expiry Date",
            "Valid Until",
            "Date d'expiration",
            "Valable jusqu'au",
        ),
    },
    "form": {
        "form_title": ("Form Title", "Titre du formulaire", "Titre"),
        "form_reference": (
            "Form Reference",
            "Form Number",
            "Référence formulaire",
            "Référence du formulaire",
        ),
        "applicant_name": (
            "Applicant Name",
            "Applicant",
            "Full Name",
            "Nom du demandeur",
            "Nom complet",
            "Nom candidat",
        ),
        "submission_date": (
            "Submission Date",
            "Date Submitted",
            "Date de soumission",
            "Date dépôt",
        ),
    },
}
DATE_FIELDS = {
    "invoice_date",
    "due_date",
    "signing_date",
    "effective_date",
    "expiration_date",
    "issue_date",
    "submission_date",
}
MONEY_FIELDS = {"subtotal", "tax_amount", "total_amount", "contract_amount"}
IMPORTANT = {
    "invoice": ("invoice_number", "total_amount"),
    "contract": ("contract_title", "parties"),
    "certificate": ("certificate_type", "recipient_name"),
    "form": ("form_title", "applicant_name"),
}
HEADINGS = {
    "invoice": r"\b(invoice|facture)\b",
    "contract": r"\b(contract|agreement|contrat|bail)\b",
    "certificate": r"\b(certificate|certificat|attestation|diplôme)\b",
    "form": r"\b(form|formulaire|questionnaire)\b",
}


class FieldExtractionError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 422):
        super().__init__(message)
        self.code, self.message, self.http_status = code, message, http_status


@dataclass(frozen=True)
class Candidate:
    field: str
    raw: str
    start: int
    end: int


def _label_key(label: str) -> str:
    return clean(label).casefold()


def _label_pattern(label: str) -> str:
    return re.escape(label).replace(r"\ ", r"[ \t]+")


def label_candidates(text: str, category: str, *, allow_semicolon: bool = False) -> list[Candidate]:
    lookup = {
        _label_key(alias): field
        for field, aliases in ALIASES[category].items()
        for alias in aliases
    }
    alternatives = "|".join(
        _label_pattern(alias) for alias in sorted(lookup, key=len, reverse=True)
    )
    separators = r"[:=;]" if allow_semicolon else r"[:=]"
    expression = re.compile(
        rf"(?<!\w)(?P<label>{alternatives})[ \t]*{separators}[ \t]*", re.IGNORECASE
    )
    matches = list(expression.finditer(text))
    if len(matches) > 1000:
        raise FieldExtractionError("field_limit", "Too many labeled fields. Split the document.")
    result = []
    for index, match in enumerate(matches):
        value_start = match.end()
        # Preserve exact snippets. A value is bounded by the next label, line, or semicolon.
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        boundary = re.search(r"[\r\n;]", text[value_start:end])
        if boundary:
            end = value_start + boundary.start()
        raw = text[value_start:end].strip()
        result.append(Candidate(lookup[_label_key(match["label"])], raw, match.start(), end))
    return result


def _empty(raw: str) -> bool:
    return (
        not raw
        or bool(re.fullmatch(r"[_\-.\s\[\]]+", raw))
        or raw.casefold()
        in {
            "n/a",
            "not provided",
            "non renseigné",
            "à compléter",
        }
    )


def _context_candidates(text: str, category: str, candidates: list[Candidate]) -> None:
    heading = next(re.finditer(r"[^\r\n]+", text), None)
    heading_fields = {
        "contract": "contract_title",
        "certificate": "certificate_type",
        "form": "form_title",
    }
    if (
        heading
        and category in heading_fields
        and len(heading[0]) <= 120
        and ":" not in heading[0]
        and not any(item.field == heading_fields[category] for item in candidates)
    ):
        if re.search(HEADINGS[category], heading[0], re.IGNORECASE):
            candidates.append(
                Candidate(heading_fields[category], heading[0].strip(), *heading.span())
            )
    if category == "invoice":
        for match in re.finditer(
            r"\b(?:Facture[ \t]+N[°º]|Invoice[ \t]+#)[ \t]+([\w/-]+)",
            text,
            re.IGNORECASE,
        ):
            candidates.append(Candidate("invoice_number", match[1], *match.span()))
    if category == "certificate" and not any(c.field == "recipient_name" for c in candidates):
        for match in re.finditer(
            r"\b(?:this certifies that|nous certifions que)[ \t]+"
            r"(?P<name>[^\r\n:;]{2,100}?)[ \t]+"
            r"(?:has completed|completed|successfully|a terminé|a réussi)\b",
            text,
            re.IGNORECASE,
        ):
            candidates.append(Candidate("recipient_name", match["name"], *match.span()))
    if category == "contract" and not any(c.field == "parties" for c in candidates):
        # Narrow, explicit party context only; no generic capitalized-name guessing.
        for match in re.finditer(
            r"\b(?:between|entre)[ \t]+([^\r\n:;]{2,100}?)[ \t]+(?:and|et)[ \t]+"
            r"([^\r\n:;.]{2,100})(?:[.;]|$)",
            text,
            re.IGNORECASE,
        ):
            for group in (1, 2):
                candidates.append(Candidate("parties", match[group], *match.span()))


def extract_fields(
    text: str,
    category: str,
    classification_status: str = "classified",
    *,
    allow_semicolon: bool = True,
) -> FieldPayload:
    if not isinstance(text, str):
        raise FieldExtractionError("invalid_text", "Saved document text must be a string.")
    if len(text) > MAX_TEXT_LENGTH:
        raise FieldExtractionError(
            "text_limit", "Saved text exceeds the structured extraction limit."
        )
    if classification_status == "needs_review" or category == "unknown":
        return FieldPayload(
            review_required=True,
            review_issues=[
                ReviewIssue(
                    code="classification_review",
                    message="Classification requires review; no category was assumed.",
                )
            ],
        )
    if category not in FIELD_SCHEMAS:
        return FieldPayload(
            review_issues=[
                ReviewIssue(
                    code="unsupported_category",
                    message="No specialized extraction schema is available for this category.",
                )
            ]
        )
    values = dict.fromkeys(FIELD_SCHEMAS[category].model_fields)
    evidence, issues = [], []
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    categories = {key for key, pattern in HEADINGS.items() if re.search(pattern, first_line, re.I)}
    if categories and category not in categories:
        issues.append(
            ReviewIssue(
                code="category_conflict",
                message="The heading conflicts with the saved classification.",
            )
        )
        return FieldPayload(
            data=FIELD_SCHEMAS[category](),
            missing_fields=list(values),
            review_required=True,
            review_issues=issues,
        )
    candidates = label_candidates(text, category, allow_semicolon=allow_semicolon)
    _context_candidates(text, category, candidates)
    if category == "form":
        # Generic labels in forms are themselves useful structure, with blank values kept null.
        form_fields = {}
        ambiguous_labels = set()
        for match in re.finditer(r"(?m)^[ \t]*([^\r\n:;]{1,80})[ \t]*:[ \t]*([^\r\n;]*)", text):
            if len(form_fields) >= 100:
                raise FieldExtractionError(
                    "field_limit", "Too many form fields. Split the document."
                )
            label, raw = clean(match[1]), match[2].strip()
            if _label_key(label) in {
                _label_key(a) for aliases in ALIASES["form"].values() for a in aliases
            }:
                continue
            key = f"identified_fields.{label}"
            evidence.append(
                Evidence(
                    field=key, raw_value=raw, snippet=match[0], start=match.start(), end=match.end()
                )
            )
            value = None if _empty(raw) else clean(raw)
            if label in form_fields and form_fields[label] != value:
                ambiguous_labels.add(label)
            if label in ambiguous_labels:
                value = None
                issues.append(
                    ReviewIssue(
                        field=key,
                        code="ambiguous_value",
                        message="Conflicting form values require review.",
                    )
                )
            form_fields[label] = value
            if value is None:
                issues.append(
                    ReviewIssue(
                        field=key,
                        code="blank_field",
                        message="The form field is unfilled or ambiguous.",
                    )
                )
        values["identified_fields"] = form_fields or None
    currencies = []
    for field in values:
        if field == "identified_fields":
            continue
        found, uncertain = [], False
        for candidate in (item for item in candidates if item.field == field):
            raw = candidate.raw
            evidence.append(
                Evidence(
                    field=field,
                    raw_value=raw,
                    snippet=text[candidate.start : candidate.end],
                    start=candidate.start,
                    end=candidate.end,
                )
            )
            if _empty(raw):
                continue
            if len(raw) > 1000:
                normalized = None
            elif field in DATE_FIELDS:
                normalized = parse_date(raw)
            elif field in MONEY_FIELDS:
                normalized = parse_money(raw)
                currencies.extend((code, candidate) for code in currency_candidates(raw))
            elif field == "currency":
                codes = currency_candidates(raw)
                normalized = (
                    next(iter(codes)) if len(codes) == 1 and "ambiguous" not in codes else None
                )
                currencies.extend((code, candidate) for code in codes)
            else:
                normalized = clean(raw)
            if normalized is None:
                uncertain = True
            elif field == "parties":
                # Only explicitly separated lists; "and" within a company name is preserved.
                found.extend(part.strip() for part in re.split(r"[|;]", normalized) if part.strip())
            else:
                found.append(normalized)
        unique = list(dict.fromkeys(found))
        if field == "parties":
            values[field] = unique or None
        elif unique and len(unique) == 1 and not uncertain:
            values[field] = unique[0]
        if uncertain or (len(unique) > 1 and field != "parties"):
            values[field] = None
            issues.append(
                ReviewIssue(
                    field=field,
                    code="ambiguous_value",
                    message="Conflicting or uncertain values were left null. Inspect the evidence.",
                )
            )
    if "currency" in values:
        codes = {code for code, _ in currencies}
        values["currency"] = (
            next(iter(codes)) if len(codes) == 1 and "ambiguous" not in codes else None
        )
        for _, candidate in currencies:
            item = Evidence(
                field="currency",
                raw_value=candidate.raw,
                snippet=text[candidate.start : candidate.end],
                start=candidate.start,
                end=candidate.end,
            )
            if item not in evidence:
                evidence.append(item)
        if len(codes) > 1 or "ambiguous" in codes:
            issues.append(
                ReviewIssue(
                    field="currency",
                    code="ambiguous_currency",
                    message="Currency symbols or multiple currencies cannot be resolved safely.",
                )
            )
    missing = [field for field, value in values.items() if value is None]
    for field in IMPORTANT[category]:
        if values[field] is None:
            issues.append(
                ReviewIssue(
                    field=field,
                    code="missing_important_field",
                    message="An important field was not found; review the original text.",
                )
            )
    return FieldPayload(
        data=FIELD_SCHEMAS[category].model_validate(values),
        evidence=evidence,
        missing_fields=missing,
        review_issues=issues,
        review_required=bool(issues),
    )
