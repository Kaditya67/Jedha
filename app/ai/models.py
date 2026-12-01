import uuid

from sqlalchemy import Column, DateTime, Float, Index, String, Text, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base


class AITransactionAudit(Base):
    """
    Audit table to store all AI model transactions including inputs,
    rules/additional context, prompts, raw and processed responses,
    model metrics, and resolution statuses.
    """

    __tablename__ = "ai_transaction_audits"
    __allow_unmapped__ = True

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    request_id = Column(String(128), index=True, nullable=False)
    provider = Column(String(64), nullable=False, default="gemini")
    account_id = Column(String(64), nullable=True)
    model_used = Column(String(64), nullable=False)
    status = Column(
        String(32), nullable=False, default="success"
    )  # success, failed, algo_resolved, rule_fallback
    latency_ms = Column(Float, nullable=True)

    input_payload = Column(Text, nullable=False)
    additional_data = Column(Text, nullable=True)
    prompt = Column(Text, nullable=True)
    raw_output = Column(Text, nullable=True)
    processed_output = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_ai_audit_request_status", "request_id", "status"),
        Index("ix_ai_audit_created_at", "created_at"),
    )


async def save_ai_transaction(
    session: AsyncSession,
    *,
    request_id: str,
    provider: str = "gemini",
    account_id: str | None = None,
    model_used: str,
    status: str,
    input_payload: str,
    additional_data: str | None = None,
    prompt: str | None = None,
    raw_output: str | None = None,
    processed_output: str | None = None,
    latency_ms: float | None = None,
    error_message: str | None = None,
) -> AITransactionAudit:
    """
    Direct asynchronous persistence helper avoiding repository boilerplate.
    """
    # Check if a pending or existing record exists for this request_id
    from sqlalchemy import select
    stmt = select(AITransactionAudit).where(AITransactionAudit.request_id == request_id)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    
    if existing:
        existing.provider = provider
        existing.account_id = account_id
        existing.model_used = model_used
        existing.status = status
        existing.input_payload = input_payload
        existing.additional_data = additional_data
        existing.prompt = prompt
        existing.raw_output = raw_output
        existing.processed_output = processed_output
        existing.latency_ms = latency_ms
        existing.error_message = error_message
        await session.commit()
        await session.refresh(existing)
        return existing

    instance = AITransactionAudit(
        request_id=request_id,
        provider=provider,
        account_id=account_id,
        model_used=model_used,
        status=status,
        input_payload=input_payload,
        additional_data=additional_data,
        prompt=prompt,
        raw_output=raw_output,
        processed_output=processed_output,
        latency_ms=latency_ms,
        error_message=error_message,
    )
    session.add(instance)
    await session.commit()
    await session.refresh(instance)
    return instance


__all__ = ["AITransactionAudit", "save_ai_transaction"]
