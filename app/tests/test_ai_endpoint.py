from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.ai.models import AITransactionAudit
from app.lothal.models import IsGoodForMeType
from app.main import get_application


@pytest.fixture
def test_app():
    application = get_application()
    application.state.db_engine = None
    return application


@pytest.mark.asyncio
async def test_process_generic_ai_with_registered_schema(test_app):
    mock_model_response = IsGoodForMeType(
        verdict=True,
        label="Healthy item",
        tags=["organic"],
        disclaimer="Standard disclaimer",
        data_completeness="complete",
        reasons=[],
    )

    with patch(
        "app.ai.service.CentralAIService.generate_structured_content",
        new_callable=AsyncMock,
    ) as mock_generate:
        mock_generate.return_value = mock_model_response

        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "request_id": "test-reg-123",
                "specialization": "Nutritional Expert",
                "prompt": "Evaluate organic spinach",
                "context": {"user_id": 42},
                "output_format": "IsGoodForMeType",
            }
            response = await client.post("/api/v1/ai/process", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["verdict"] is True
        assert data["label"] == "Healthy item"
        mock_generate.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_generic_ai_with_raw_schema(test_app):
    mock_dict_response = {
        "sentiment": "positive",
        "confidence": 0.98,
    }

    with patch(
        "app.ai.service.CentralAIService.generate_structured_content",
        new_callable=AsyncMock,
    ) as mock_generate:
        mock_generate.return_value = mock_dict_response

        raw_schema = {
            "type": "object",
            "properties": {
                "sentiment": {"type": "string"},
                "confidence": {"type": "number"},
            },
            "required": ["sentiment", "confidence"],
        }

        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "request_id": "test-raw-456",
                "specialization": "Sentiment Classifier",
                "prompt": "I really loved this service!",
                "context": {"source": "review"},
                "output_format": raw_schema,
            }
            response = await client.post("/api/v1/ai/process", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["sentiment"] == "positive"
        assert data["confidence"] == 0.98
        mock_generate.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_generic_ai_async_mode_celery_dispatch(test_app):
    with patch("app.ai.tasks.process_generic_ai_task.delay") as mock_delay:
        mock_delay.return_value = None

        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "request_id": "test-async-789",
                "specialization": "Summarizer",
                "prompt": "Summarize this long text",
                "context": {"length": "short"},
                "output_format": {
                    "type": "object",
                    "properties": {"summary": {"type": "string"}},
                    "required": ["summary"],
                },
                "async_mode": True,
            }
            response = await client.post("/api/v1/ai/process", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["request_id"] == "test-async-789"
        assert data["status"] == "PENDING"
        assert data["estimated_duration_seconds"] == 2.5
        assert data["poll_interval_seconds"] == 1.0
        assert data["check_url"] == "/api/v1/ai/results/test-async-789"
        mock_delay.assert_called_once()


@pytest.mark.asyncio
async def test_get_ai_result_endpoint(test_app):
    mock_audit = AITransactionAudit(
        request_id="test-fetch-101",
        provider="gemini",
        model_used="gemini-3.5-flash-lite",
        status="success",
        input_payload="{}",
        processed_output='{"verdict": true, "score": 95}',
        latency_ms=1240.5,
    )

    from unittest.mock import MagicMock
    mock_db = AsyncMock()
    mock_execute_result = MagicMock()
    mock_execute_result.scalar_one_or_none.return_value = mock_audit
    mock_db.execute.return_value = mock_execute_result

    from app.core.database import get_db_optional
    test_app.dependency_overrides[get_db_optional] = lambda: mock_db

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/ai/results/test-fetch-101")

    test_app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["request_id"] == "test-fetch-101"
    assert data["status"] == "success"
    assert data["result"] == {"verdict": True, "score": 95}
    assert data["latency_ms"] == 1240.5
