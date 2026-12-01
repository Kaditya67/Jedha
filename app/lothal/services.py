import json

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.service import get_ai_service
from app.lothal.algorithm import (
    evaluate_deterministically,
    evaluate_rule_based_fallback,
)
from app.lothal.models import HealthAssessmentRequest, IsGoodForMeType

SYSTEM_PROMPT = """You are an expert AI health and nutrition assistant. Your task is to assess if a food product is suitable for a user based on their dietary preferences, allergies, and medical restrictions.

Analyze the provided User Profile, Product Details, and Specific Rules thoroughly.

Strict Decision Rules:
1. Verdict:
   - Set `verdict` to true if the product is SAFE and aligns with user preferences.
   - Set `verdict` to false if the product is UNSAFE (e.g. contains allergens, violates medical restrictions, or violates strict dietary preferences).
   - Set `verdict` to null if there is NO_PROFILE or INSUFFICIENT_DATA to make a confident recommendation.
2. Data Completeness:
   - "no_profile": User profile has no allergens, dietary preferences, or medical restrictions provided.
   - "partial": Critical product data (like ingredient list or nutritional information) is missing or incomplete.
   - "complete": Both user profile and product details are adequately provided.
3. Reasons:
   - Dimension: "allergens", "dietary_preferences", "medical_restrictions", "nutrient_goals", or "ingredient_flags".
   - Severity: "error" for direct conflicts/allergens, "warning" for traces/potential concerns, "pass" for compliant goals, "info" for neutral observations.
   - Sentiment: "positive" for beneficial/safe points, "negative" for conflicts/risks, "neutral" for informative notes.
   - Confidence: "HIGH", "MEDIUM", or "LOW".

Output your assessment in STRICT JSON matching the response schema.
"""


async def analyze_health_assessment(
    request: HealthAssessmentRequest,
    db: AsyncSession | None = None,
    allow_rule_fallback: bool = True,
) -> IsGoodForMeType:
    input_json = request.model_dump_json(indent=2)
    rules_text = (
        "\n".join(f"- {r}" for r in (request.rules or []))
        if request.rules
        else "None provided"
    )
    ai_service = get_ai_service()

    # -------------------------------------------------------------
    # 1. ALGORITHMIC PRE-CHECK (Save tokens & latency)
    # -------------------------------------------------------------
    algo_result = evaluate_deterministically(request)
    if algo_result is not None:
        await ai_service.log_audit(
            db=db,
            request_id=request.request_id,
            provider="algorithmic_engine",
            account_id="internal_precheck",
            model_used="deterministic_precheck_v1",
            status="algo_resolved",
            input_payload=input_json,
            additional_data=json.dumps({"rules": request.rules}),
            prompt="Bypassed - resolved by algorithmic pre-check",
            raw_output=algo_result.model_dump_json(),
            processed_output=algo_result.model_dump_json(),
            latency_ms=0.5,
        )
        return algo_result

    # -------------------------------------------------------------
    # 2. CALL CENTRAL AI SERVICE
    # -------------------------------------------------------------
    prompt = f"""
USER PROFILE:
{request.user_profile.model_dump_json(indent=2)}

PRODUCT DETAILS:
{request.product_details.model_dump_json(indent=2)}

SPECIFIC FLAGGING RULES:
{rules_text}

Provide the health assessment as a JSON object matching the requested schema.
"""

    try:
        return await ai_service.generate_structured_content(
            request_id=request.request_id,
            system_instruction=SYSTEM_PROMPT,
            prompt=prompt,
            response_schema=IsGoodForMeType,
            input_payload=input_json,
            additional_data=json.dumps({"rules": request.rules}),
            db=db,
        )
    except Exception as e:
        logger.warning(
            f"AI model call failed for request {request.request_id}: {e}. Triggering rule-based fallback."
        )
        if not allow_rule_fallback:
            raise

        # -------------------------------------------------------------
        # 3. RULE-BASED FALLBACK (When AI fails completely)
        # -------------------------------------------------------------
        fallback_result = evaluate_rule_based_fallback(request)
        await ai_service.log_audit(
            db=db,
            request_id=request.request_id,
            provider="rule_engine_fallback",
            account_id="internal_rules",
            model_used="rule_fallback_v1",
            status="rule_fallback",
            input_payload=input_json,
            additional_data=json.dumps(
                {"rules": request.rules, "original_ai_error": str(e)}
            ),
            prompt=prompt,
            raw_output=fallback_result.model_dump_json(),
            processed_output=fallback_result.model_dump_json(),
            latency_ms=1.0,
            error_message=f"AI model call failed: {e}",
        )
        return fallback_result


__all__ = ["SYSTEM_PROMPT", "analyze_health_assessment"]
