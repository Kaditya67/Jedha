from unittest.mock import AsyncMock, patch

import pytest

from app.ai.service import CentralAIService
from app.lothal.algorithm import (
    evaluate_deterministically,
    evaluate_rule_based_fallback,
)
from app.lothal.models import (
    HealthAssessmentRequest,
    IngredientItem,
    IsGoodForMeType,
    KnownAllergen,
    NameSlugPair,
    NutrientInfo,
    NutrientValue,
    ProductDetails,
    UserProfile,
)


# -------------------------------------------------------------
# Test Key Rotation in CentralAIService
# -------------------------------------------------------------
class TestCentralAIServiceKeyRotation:
    def test_ordered_accounts_round_robin(self):
        svc = CentralAIService(api_keys=["key-1", "key-2", "key-3"])
        accs1 = svc.get_ordered_accounts()
        assert len(accs1) == 3
        assert accs1[0][1] == "key-1"

        accs2 = svc.get_ordered_accounts()
        assert accs2[0][1] == "key-2"

        accs3 = svc.get_ordered_accounts()
        assert accs3[0][1] == "key-3"

        accs4 = svc.get_ordered_accounts()
        assert accs4[0][1] == "key-1"

    def test_empty_keys_fallback(self):
        svc = CentralAIService(api_keys=[])
        with patch("app.ai.service.get_app_settings") as mock_settings:
            mock_settings.return_value.gemini_api_keys = []
            assert svc.get_ordered_accounts() == []


# -------------------------------------------------------------
# Test Algorithmic Pre-checks (Fast Paths)
# -------------------------------------------------------------
class TestAlgorithmicPreChecks:
    def test_empty_user_profile_fast_path(self):
        req = HealthAssessmentRequest(
            request_id="req-empty",
            user_profile=UserProfile(
                allergens=[], dietary_preferences=[], medical_restrictions=[]
            ),
            product_details=ProductDetails(
                name="White Bread",
                ingredients=[
                    IngredientItem(name="Wheat Flour"),
                    IngredientItem(name="Yeast"),
                ],
                claims_and_agromarks=["Freshly Baked"],
            ),
        )
        result = evaluate_deterministically(req)
        assert result is not None
        assert result.data_completeness == "no_profile"
        assert result.verdict is None
        assert "No specific dietary restrictions" in result.label
        assert len(result.reasons) == 2

    def test_incomplete_product_data_fast_path(self):
        req = HealthAssessmentRequest(
            request_id="req-partial",
            user_profile=UserProfile(
                allergens=[NameSlugPair(name="Peanuts", slug="peanuts")],
                dietary_preferences=[],
                medical_restrictions=[],
            ),
            product_details=ProductDetails(
                name="Mystery Spice Mix",
                ingredients=[],
                nutrients_per_100=None,
                claims_and_agromarks=["Organic"],
            ),
        )
        result = evaluate_deterministically(req)
        assert result is not None
        assert result.data_completeness == "partial"
        assert result.verdict is None
        assert "Insufficient product information" in result.label
        assert any(
            r.dimension == "ingredient_flags" and r.severity == "warning"
            for r in result.reasons
        )

    def test_direct_allergen_conflict_known_allergens(self):
        req = HealthAssessmentRequest(
            request_id="req-direct-allergen",
            user_profile=UserProfile(
                allergens=[NameSlugPair(name="Peanuts", slug="peanuts")],
                dietary_preferences=[],
                medical_restrictions=[],
            ),
            product_details=ProductDetails(
                name="Nutty Crunch Bar",
                known_allergens=[KnownAllergen(name="Peanuts", is_trace=False)],
                ingredients=[IngredientItem(name="Peanut paste")],
            ),
        )
        result = evaluate_deterministically(req)
        assert result is not None
        assert result.verdict is False
        assert result.data_completeness == "complete"
        assert any(
            r.dimension == "allergens" and r.severity == "error" for r in result.reasons
        )

    def test_direct_allergen_conflict_in_ingredients(self):
        req = HealthAssessmentRequest(
            request_id="req-direct-ing",
            user_profile=UserProfile(
                allergens=[NameSlugPair(name="Cashews", slug="cashews")],
                dietary_preferences=[],
                medical_restrictions=[],
            ),
            product_details=ProductDetails(
                name="Trail Mix",
                ingredients=[
                    IngredientItem(name="Roasted Cashews"),
                    IngredientItem(name="Raisins"),
                ],
            ),
        )
        result = evaluate_deterministically(req)
        assert result is not None
        assert result.verdict is False
        assert result.reasons[0].severity == "error"
        assert "cashews" in result.label.lower()

    def test_ambiguous_case_returns_none_for_llm_handoff(self):
        req = HealthAssessmentRequest(
            request_id="req-ambiguous",
            user_profile=UserProfile(
                allergens=[],
                dietary_preferences=[NameSlugPair(name="Vegan", slug="vegan")],
                medical_restrictions=[],
            ),
            product_details=ProductDetails(
                name="Plant Beverage",
                ingredients=[
                    IngredientItem(name="Almond extract"),
                    IngredientItem(name="Water"),
                ],
            ),
        )
        # Should not resolve deterministically; hands off to LLM
        result = evaluate_deterministically(req)
        assert result is None


# -------------------------------------------------------------
# Test Rule-Based Fallback when AI fails
# -------------------------------------------------------------
class TestRuleBasedFallback:
    def test_rule_based_fallback_vegan_conflict(self):
        req = HealthAssessmentRequest(
            request_id="req-fallback-vegan",
            user_profile=UserProfile(
                allergens=[],
                dietary_preferences=[NameSlugPair(name="Vegan", slug="vegan")],
                medical_restrictions=[],
            ),
            product_details=ProductDetails(
                name="Greek Yogurt",
                ingredients=[
                    IngredientItem(name="Whole Milk"),
                    IngredientItem(name="Honey"),
                ],
            ),
        )
        res = evaluate_rule_based_fallback(req)
        assert res.verdict is False
        assert any(
            r.dimension == "dietary_preferences" and r.severity == "error"
            for r in res.reasons
        )

    def test_rule_based_fallback_diabetic_sugar_conflict(self):
        req = HealthAssessmentRequest(
            request_id="req-fallback-diabetic",
            user_profile=UserProfile(
                allergens=[],
                dietary_preferences=[],
                medical_restrictions=[
                    NameSlugPair(name="Type 2 Diabetes", slug="diabetes")
                ],
            ),
            product_details=ProductDetails(
                name="Sweet Cola",
                ingredients=[
                    IngredientItem(name="Carbonated Water"),
                    IngredientItem(name="Sugar"),
                ],
                nutrients_per_100=NutrientInfo(
                    sugar=NutrientValue(value=25.0, unit="g")
                ),
            ),
        )
        res = evaluate_rule_based_fallback(req)
        assert res.verdict is False
        assert any(
            r.dimension == "medical_restrictions" and r.severity == "error"
            for r in res.reasons
        )

    def test_rule_based_fallback_compliant_pass(self):
        req = HealthAssessmentRequest(
            request_id="req-fallback-pass",
            user_profile=UserProfile(
                allergens=[],
                dietary_preferences=[
                    NameSlugPair(name="High Protein", slug="high-protein")
                ],
                medical_restrictions=[],
            ),
            product_details=ProductDetails(
                name="Protein Isolate",
                ingredients=[IngredientItem(name="Pea Protein")],
                nutrients_per_100=NutrientInfo(
                    protein=NutrientValue(value=80.0, unit="g")
                ),
            ),
        )
        res = evaluate_rule_based_fallback(req)
        assert res.verdict is True
        assert any(
            r.dimension == "dietary_preferences" and r.severity == "pass"
            for r in res.reasons
        )


# -------------------------------------------------------------
# Test CentralAIService & DB Audit Logging
# -------------------------------------------------------------
@pytest.mark.anyio
class TestCentralAIServiceAudit:
    async def test_audit_logging_db_call(self):
        mock_session = AsyncMock()

        with patch(
            "app.ai.service.save_ai_transaction", new_callable=AsyncMock
        ) as mock_save:
            ai_service = CentralAIService(api_keys=["key-1"])
            await ai_service.log_audit(
                db=mock_session,
                request_id="req-test-audit",
                provider="gemini",
                account_id="gemini-acc-1",
                model_used="gemini-3.5-flash-lite",
                status="success",
                input_payload='{"test": 1}',
                additional_data='{"rules": []}',
                prompt="test prompt",
                raw_output='{"verdict": true}',
                processed_output='{"verdict": true}',
                latency_ms=120.5,
            )

            mock_save.assert_called_once()
            call_kwargs = mock_save.call_args.kwargs
            assert call_kwargs["request_id"] == "req-test-audit"
            assert call_kwargs["status"] == "success"
            assert call_kwargs["latency_ms"] == 120.5

    async def test_analyze_health_assessment_bypasses_model_on_fast_path(self):
        from app.lothal.services import analyze_health_assessment

        empty_req = HealthAssessmentRequest(
            request_id="req-eval-bypass",
            user_profile=UserProfile(
                allergens=[], dietary_preferences=[], medical_restrictions=[]
            ),
            product_details=ProductDetails(
                name="Spring Water",
                ingredients=[IngredientItem(name="Purified Water")],
            ),
        )

        with patch("app.ai.service.genai.Client") as mock_client:
            result = await analyze_health_assessment(empty_req)
            assert isinstance(result, IsGoodForMeType)
            assert result.data_completeness == "no_profile"
            mock_client.assert_not_called()

    async def test_analyze_health_assessment_triggers_rule_fallback_on_ai_failure(self):
        from app.lothal.services import analyze_health_assessment

        ambiguous_req = HealthAssessmentRequest(
            request_id="req-ai-failure-fallback",
            user_profile=UserProfile(
                allergens=[],
                dietary_preferences=[NameSlugPair(name="Vegan", slug="vegan")],
                medical_restrictions=[],
            ),
            product_details=ProductDetails(
                name="Greek Yogurt with Honey",
                ingredients=[IngredientItem(name="Milk"), IngredientItem(name="Honey")],
            ),
        )

        with patch("app.ai.service.genai.Client") as mock_client:
            mock_client.return_value.aio.models.generate_content.side_effect = (
                RuntimeError("503 AI Outage")
            )
            # Should not raise; falls back to rule-based engine
            res = await analyze_health_assessment(
                ambiguous_req, allow_rule_fallback=True
            )
            assert isinstance(res, IsGoodForMeType)
            assert res.verdict is False
            assert (
                "conflict" in res.label.lower() or "not suitable" in res.label.lower()
            )
