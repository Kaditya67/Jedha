from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_optional
from app.lothal.models import HealthAssessmentRequest, IsGoodForMeType
from app.lothal.services import analyze_health_assessment

router = APIRouter()


@router.post("/assess-health", response_model=IsGoodForMeType)
async def assess_health(
    request: HealthAssessmentRequest,
    db: AsyncSession | None = Depends(get_db_optional),
    # user: TokenUser = AuthenticatedUser
):
    """
    Receives product and user data from Lothal, calls AI model,
    and returns a strict format health assessment.
    """
    try:
        result = await analyze_health_assessment(request, db=db)
        return result
    except Exception as e:
        logger.error(
            f"Failed to process health assessment for request {request.request_id}: {e}"
        )
        # Graceful fallback: return a "partial" or error-like response so the client
        # knows to fall back to its internal rule-based engine.
        # Alternatively, a 503 Service Unavailable so the upstream can cleanly retry or fallback.
        raise HTTPException(
            status_code=503,
            detail="AI service unavailable or failed to process the request.",
        )
