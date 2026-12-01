import base64
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.service import get_ai_service
from app.core.database import get_db_optional
from app.sales.models import DynamicDocumentRequest, DynamicDocumentResponse
from app.sales.service import DynamicDocumentProcessor

router = APIRouter()
processor = DynamicDocumentProcessor()


@router.post(
    "/resolve-document",
    response_model=DynamicDocumentResponse,
    summary="Parse Scanned Document dynamically into caller's target schema and context",
)
async def resolve_document(
    request: DynamicDocumentRequest,
    db: AsyncSession | None = Depends(get_db_optional),
) -> DynamicDocumentResponse:
    """
    Universal, system-agnostic document resolver:
    1. Audits scanned copy, checks readability, verifies document type, and assigns confidence score.
    2. Rejects invalid/blurry documents automatically if confidence is below threshold.
    3. Resolves and extracts document data directly conforming to the caller's `target_schema` and `context_data`.
    4. Records the full execution and result in `ai_transaction_audits` for verification and auditing.
    """
    try:
        file_bytes = base64.b64decode(request.file_base64)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid base64 payload: {str(e)}",
        )

    req_id = f"doc-{uuid.uuid4().hex[:12]}"

    try:
        process_result = await processor.process_document_dynamic(
            file_bytes=file_bytes,
            target_schema=request.target_schema,
            context_instructions=request.context_instructions,
            context_data=request.context_data,
            mime_type=request.mime_type,
            confidence_threshold=request.confidence_threshold,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document resolution failed: {str(e)}",
        )

    # Persist audit record in ai_transaction_audits
    ai_service = get_ai_service()
    raw_output_str = json.dumps(process_result)
    await ai_service.log_audit(
        db=db,
        request_id=req_id,
        provider="gemini",
        model_used=processor.settings.gemini_model or "gemini-3.5-flash-lite",
        status=process_result["status"].lower(),
        input_payload=request.model_dump_json(),
        additional_data=json.dumps(request.context_data or {}),
        prompt="Dynamic document resolution with target schema",
        raw_output=raw_output_str,
        processed_output=raw_output_str,
        latency_ms=process_result.get("processing_time_ms"),
        error_message=process_result["verification"].get("rejection_reason")
        if process_result["status"] == "REJECTED"
        else None,
    )

    return DynamicDocumentResponse(
        status=process_result["status"],
        audit_id=req_id,
        verification=process_result["verification"],
        data=process_result["data"],
        processing_time_ms=process_result.get("processing_time_ms"),
    )
