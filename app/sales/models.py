from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DocumentVerification(BaseModel):
    is_valid_po_or_pi: bool = Field(
        ...,
        description="True if document is a valid Purchase Order (PO), Proforma Invoice (PI), or Sales Invoice."
    )
    document_type: str = Field(
        ...,
        description="e.g. PROFORMA_INVOICE, PURCHASE_ORDER, TAX_INVOICE, or UNKNOWN/IRRELEVANT"
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence score from 0.0 to 1.0 on readability and data integrity."
    )
    is_readable: bool = Field(
        ...,
        description="False if blurry, truncated, or illegible."
    )
    rejection_reason: Optional[str] = Field(
        None,
        description="Clear explanation if rejected or confidence is below threshold."
    )


class DynamicDocumentRequest(BaseModel):
    file_base64: str = Field(..., description="Base64 encoded PDF or image data.")
    mime_type: str = Field(default="application/pdf", description="MIME type (e.g. application/pdf, image/jpeg).")
    target_schema: Dict[str, Any] = Field(
        ...,
        description="Dynamic JSON Schema defining the exact structure the caller wants the document resolved into."
    )
    context_instructions: Optional[str] = Field(
        None,
        description="Optional prompt instructions for mapping rules, unit conversions, or calculations."
    )
    context_data: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Flexible key-value store for caller metadata (e.g., company_id, store_id, custom variables)."
    )
    confidence_threshold: float = Field(
        default=0.70,
        ge=0.0,
        le=1.0,
        description="Minimum confidence score required to accept document (default 0.70)."
    )


class DynamicDocumentResponse(BaseModel):
    status: str = Field(..., description="ACCEPTED or REJECTED")
    audit_id: str = Field(..., description="Audit tracking ID in ai_transaction_audits.")
    verification: DocumentVerification
    data: Optional[Dict[str, Any]] = Field(
        None,
        description="Data extracted from document, shaped exactly according to target_schema."
    )
    processing_time_ms: Optional[float] = None
