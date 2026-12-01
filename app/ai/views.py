import json
from typing import Any, Dict

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models import AITransactionAudit
from app.ai.service import get_ai_service
from app.ai.tasks import _run_ai_job, process_generic_ai_task
from app.core.database import get_db_optional

router = APIRouter()


class GenericAIRequest(BaseModel):
    request_id: str = Field(..., description="Unique identifier for tracing and audit logs.")
    specialization: str = Field(..., description="The persona or rules for the AI (system instruction).")
    prompt: str = Field(..., description="The core task instruction or user query.")
    context: Dict[str, Any] = Field(default_factory=dict, description="Flexible key-value store for additional context.")
    output_format: Dict[str, Any] | str = Field(
        ...,
        description="Registry key (e.g., 'IsGoodForMeType') or raw JSON schema."
    )
    async_mode: bool = Field(
        default=False,
        description="If True, dispatches job asynchronously and returns immediately with estimated duration."
    )


class AsyncJobAcceptedResponse(BaseModel):
    request_id: str
    status: str
    estimated_duration_seconds: float
    poll_interval_seconds: float
    check_url: str
    message: str


@router.post("/process")
async def process_generic_ai(
    request: GenericAIRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession | None = Depends(get_db_optional),
):
    """
    Unified endpoint for arbitrary AI requests with structured outputs.
    Supports synchronous execution and asynchronous Celery/background execution.
    """
    full_prompt = f"Using the following context:\n{request.context}\n\nTask:\n{request.prompt}"
    input_payload = request.model_dump_json()

    # Asynchronous Execution Path
    if request.async_mode:
        if db is not None:
            # Create or update initial PENDING record immediately
            stmt = select(AITransactionAudit).where(AITransactionAudit.request_id == request.request_id)
            existing = (await db.execute(stmt)).scalar_one_or_none()
            if not existing:
                pending_audit = AITransactionAudit(
                    request_id=request.request_id,
                    provider="gemini",
                    model_used="pending",
                    status="PENDING",
                    input_payload=input_payload,
                    prompt=full_prompt,
                )
                db.add(pending_audit)
            else:
                existing.status = "PENDING"
            await db.commit()

        # Dispatch via Celery or fallback to BackgroundTasks
        dispatched_celery = False
        try:
            process_generic_ai_task.delay(
                request_id=request.request_id,
                specialization=request.specialization,
                prompt=request.prompt,
                context=request.context,
                output_format=request.output_format,
                input_payload=input_payload,
            )
            dispatched_celery = True
            logger.info(f"Dispatched Celery task for request_id={request.request_id}")
        except Exception as celery_err:
            logger.warning(
                f"Celery broker unavailable ({celery_err}). Falling back to FastAPI BackgroundTasks for {request.request_id}."
            )
            background_tasks.add_task(
                _run_ai_job,
                request_id=request.request_id,
                specialization=request.specialization,
                prompt=request.prompt,
                context=request.context,
                output_format=request.output_format,
                input_payload=input_payload,
            )

        # Baseline estimate for Gemini flash models is 2.5s with 1.0s polling
        return AsyncJobAcceptedResponse(
            request_id=request.request_id,
            status="PENDING",
            estimated_duration_seconds=2.5,
            poll_interval_seconds=1.0,
            check_url=f"/api/v1/ai/results/{request.request_id}",
            message="Task queued successfully." + (" (Celery)" if dispatched_celery else " (Background)"),
        )

    # Synchronous Execution Path
    ai_service = get_ai_service()
    try:
        result = await ai_service.generate_structured_content(
            request_id=request.request_id,
            system_instruction=request.specialization,
            prompt=full_prompt,
            response_schema=request.output_format,
            input_payload=input_payload,
            db=db,
        )
        return result

    except Exception as e:
        logger.error(f"Generic AI process failed for {request.request_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"AI processing failed: {str(e)}",
        )


@router.get("/results/{request_id}")
async def get_ai_result(
    request_id: str,
    db: AsyncSession | None = Depends(get_db_optional),
):
    """
    Fetch the status and stored structured result for a previous or asynchronous AI request.
    """
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection not available to query stored results.",
        )

    stmt = select(AITransactionAudit).where(AITransactionAudit.request_id == request_id)
    audit = (await db.execute(stmt)).scalar_one_or_none()

    if not audit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No AI transaction found for request_id '{request_id}'.",
        )

    parsed_output = None
    if audit.processed_output:
        try:
            parsed_output = json.loads(audit.processed_output)
        except Exception:
            parsed_output = audit.processed_output

    return {
        "request_id": audit.request_id,
        "status": audit.status,
        "model_used": audit.model_used,
        "latency_ms": audit.latency_ms,
        "created_at": audit.created_at,
        "updated_at": audit.updated_at,
        "result": parsed_output,
        "error_message": audit.error_message,
    }
