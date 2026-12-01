import asyncio
from typing import Any, Dict

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.celery_app import app as celery_app
from app.core.config import get_app_settings
from app.ai.models import AITransactionAudit
from app.ai.service import get_ai_service


async def _run_ai_job(
    request_id: str,
    specialization: str,
    prompt: str,
    context: Dict[str, Any],
    output_format: Dict[str, Any] | str,
    input_payload: str,
) -> None:
    settings = get_app_settings()
    engine = create_async_engine(
        str(settings.database_url),
        pool_pre_ping=True,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    full_prompt = f"Using the following context:\n{context}\n\nTask:\n{prompt}"
    ai_service = get_ai_service()

    try:
        session = None
        try:
            session_ctx = session_factory()
            session = await session_ctx.__aenter__()
            # Check or create initial PENDING record
            stmt = select(AITransactionAudit).where(AITransactionAudit.request_id == request_id)
            audit_entry = (await session.execute(stmt)).scalar_one_or_none()
            if not audit_entry:
                audit_entry = AITransactionAudit(
                    request_id=request_id,
                    provider="gemini",
                    model_used="pending",
                    status="PENDING",
                    input_payload=input_payload,
                    prompt=full_prompt,
                )
                session.add(audit_entry)
                await session.commit()
        except Exception as db_init_err:
            logger.warning(f"Database session unavailable for async task {request_id}: {db_init_err}")
            session = None

        try:
            # Execute Gemini call (runs with db session if available, else None)
            await ai_service.generate_structured_content(
                request_id=request_id,
                system_instruction=specialization,
                prompt=full_prompt,
                response_schema=output_format,
                input_payload=input_payload,
                db=session,
            )
            logger.info(f"Async AI task completed successfully for request_id={request_id}")
        finally:
            if session:
                await session_ctx.__aexit__(None, None, None)

    except Exception as e:
        logger.error(f"Async Celery AI task failed for request_id={request_id}: {e}")
        try:
            async with session_factory() as session:
                stmt = select(AITransactionAudit).where(AITransactionAudit.request_id == request_id)
                audit_entry = (await session.execute(stmt)).scalar_one_or_none()
                if audit_entry:
                    audit_entry.status = "FAILED"
                    audit_entry.error_message = str(e)
                else:
                    audit_entry = AITransactionAudit(
                        request_id=request_id,
                        provider="gemini",
                        model_used="none",
                        status="FAILED",
                        input_payload=input_payload,
                        prompt=full_prompt,
                        error_message=str(e),
                    )
                    session.add(audit_entry)
                await session.commit()
        except Exception as db_err:
            logger.error(f"Failed to record failure in DB for {request_id}: {db_err}")
    finally:
        await engine.dispose()


@celery_app.task(name="app.ai.tasks.process_generic_ai_task", bind=True)
def process_generic_ai_task(
    self,
    request_id: str,
    specialization: str,
    prompt: str,
    context: Dict[str, Any],
    output_format: Dict[str, Any] | str,
    input_payload: str,
) -> None:
    logger.info(f"Starting Celery task for request_id={request_id}")
    asyncio.run(
        _run_ai_job(
            request_id=request_id,
            specialization=specialization,
            prompt=prompt,
            context=context,
            output_format=output_format,
            input_payload=input_payload,
        )
    )
