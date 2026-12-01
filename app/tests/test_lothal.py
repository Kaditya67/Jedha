from unittest.mock import AsyncMock, patch

import pytest

from app.lothal.models import IsGoodForMeType

VALID_PAYLOAD = {
    "request_id": "req-12345-abcde",
    "user_profile": {
        "allergens": [{"name": "Peanuts", "slug": "peanuts"}],
        "dietary_preferences": [{"name": "Vegan", "slug": "vegan"}],
        "medical_restrictions": [],
    },
    "product_details": {
        "barcode": "8901030776534",
        "name": "Oat Milk Unsweetened",
        "ingredients": [
            {"name": "Water", "percentage": 85.0, "is_sub_ingredient": False},
            {"name": "Oats", "percentage": 10.0, "is_sub_ingredient": False},
        ],
        "known_allergens": [],
        "claims_and_agromarks": ["Vegan"],
    },
}

VALID_RESPONSE_DATA = {
    "verdict": False,
    "label": "Not suitable",
    "tags": ["Contains Gluten"],
    "disclaimer": "Verify with doctor.",
    "data_completeness": "complete",
    "reasons": [
        {
            "dimension": "allergens",
            "message": "Traces of gluten",
            "confidence": "HIGH",
            "severity": "error",
            "sentiment": "negative",
            "detail": "Oats have gluten",
            "source": "ingredient_list",
        }
    ],
}


@pytest.mark.anyio
class TestLothalEndpoints:
    @pytest.fixture(autouse=True)
    def setup_auth_override(self, app):
        from app.users.dependencies import get_current_user
        from app.users.models import TokenUser

        mock_user = TokenUser(
            token="dummy-token", user_id="test-user", role="user", is_employee=False
        )
        app.dependency_overrides[get_current_user] = lambda: mock_user
        yield
        app.dependency_overrides.clear()

    async def test_assess_health_success(self, client):
        with patch(
            "app.lothal.views.analyze_health_assessment", new_callable=AsyncMock
        ) as mock_service:
            # Mock the Gemini service to return a valid pydantic model
            mock_service.return_value = IsGoodForMeType(**VALID_RESPONSE_DATA)

            response = await client.post(
                "/api/v1/lothal/assess-health", json=VALID_PAYLOAD
            )

            assert response.status_code == 200
            data = response.json()
            assert data["verdict"] is False
            assert data["label"] == "Not suitable"
            assert len(data["reasons"]) == 1
            assert data["reasons"][0]["severity"] == "error"

    async def test_assess_health_invalid_payload(self, client):
        # Missing required field `request_id`
        invalid_payload = VALID_PAYLOAD.copy()
        del invalid_payload["request_id"]

        response = await client.post(
            "/api/v1/lothal/assess-health", json=invalid_payload
        )

        # FastAPI should return 422 Unprocessable Entity due to validation failure
        assert response.status_code == 422
        data = response.json()
        assert "errors" in data
        assert data["errors"][0]["loc"] == ["body", "request_id"]

    async def test_assess_health_ai_failure(self, client):
        with patch(
            "app.lothal.views.analyze_health_assessment", new_callable=AsyncMock
        ) as mock_service:
            # Mock the Gemini service failing with an exception
            mock_service.side_effect = Exception("AI API failed")

            response = await client.post(
                "/api/v1/lothal/assess-health", json=VALID_PAYLOAD
            )

            # We designed the endpoint to gracefully fallback with a 503 error
            assert response.status_code == 503
            data = response.json()
            # In Jedha, HTTPExceptions might be wrapped in 'errors' list
            if "errors" in data:
                if isinstance(data["errors"][0], str):
                    assert "AI service unavailable" in data["errors"][0]
                else:
                    assert "AI service unavailable" in data["errors"][0].get(
                        "message", ""
                    ) or "AI service unavailable" in data["errors"][0].get("detail", "")
            else:
                assert "AI service unavailable" in data.get(
                    "detail", data.get("message", "")
                )

    async def test_assess_health_service_gemini_mock(self):
        """
        Tests the analyze_health_assessment logic to ensure it initializes
        the client and parses output correctly.
        """
        import json

        from app.lothal.models import HealthAssessmentRequest
        from app.lothal.services import analyze_health_assessment

        request_model = HealthAssessmentRequest(**VALID_PAYLOAD)

        with patch("app.ai.service.genai.Client") as MockClient:
            # Setup mock for the async generate_content response
            mock_client_instance = MockClient.return_value

            # Create a mock response object
            mock_response = AsyncMock()
            mock_response.text = json.dumps(VALID_RESPONSE_DATA)

            # The async generate_content method must be awaited
            mock_client_instance.aio.models.generate_content = AsyncMock(
                return_value=mock_response
            )

            with patch("app.ai.service.get_app_settings") as mock_settings:
                mock_settings.return_value.gemini_api_keys = ["test_key"]
                mock_settings.return_value.gemini_models_pool = [
                    "gemini-3.5-flash-lite"
                ]

                result = await analyze_health_assessment(request_model)

                assert isinstance(result, IsGoodForMeType)
                assert result.verdict is False
                assert result.label == "Not suitable"

                # Verify generate_content was called
                mock_client_instance.aio.models.generate_content.assert_called_once()

    async def test_all_saved_evaluation_scenarios(self, client):
        """
        Validates that all saved evaluation scenarios (both input and output)
        strictly conform to Pydantic models and serialize cleanly through the API router.
        """
        import json
        from pathlib import Path

        from app.lothal.models import HealthAssessmentRequest, IsGoodForMeType

        results_dir = Path("evaluations/results")
        assert results_dir.exists(), "Evaluations results directory must exist"

        json_files = list(results_dir.glob("*.json"))
        assert len(json_files) >= 7, (
            f"Expected at least 7 scenarios, found {len(json_files)}"
        )

        for file_path in json_files:
            with open(file_path, "r", encoding="utf-8") as f:  # noqa: ASYNC230
                record = json.load(f)

            inp = record["input"]
            out = record["output"]

            # Verify input validation
            req_obj = HealthAssessmentRequest(**inp)
            assert req_obj.request_id == inp["request_id"]

            # Verify output validation
            out_obj = IsGoodForMeType(**out)
            assert out_obj.data_completeness in ("complete", "partial", "no_profile")
            for reason in out_obj.reasons:
                assert reason.confidence in ("HIGH", "MEDIUM", "LOW")
                assert reason.severity in ("pass", "warning", "error", "info")
                assert reason.sentiment in ("positive", "neutral", "negative")

            # Verify end-to-end routing with mocked service
            with patch(
                "app.lothal.views.analyze_health_assessment", new_callable=AsyncMock
            ) as mock_service:
                mock_service.return_value = out_obj
                response = await client.post("/api/v1/lothal/assess-health", json=inp)
                assert response.status_code == 200
                data = response.json()
                assert data["data_completeness"] == out_obj.data_completeness
                assert data["verdict"] == out_obj.verdict
