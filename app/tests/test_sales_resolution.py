import base64
from unittest.mock import AsyncMock, patch
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import get_application


@pytest.fixture
def test_app():
    application = get_application()
    application.state.db_engine = None
    return application


@pytest.mark.asyncio
async def test_dynamic_resolve_document_accepted(test_app):
    mock_result = {
        "status": "ACCEPTED",
        "verification": {
            "is_valid_po_or_pi": True,
            "document_type": "PROFORMA_INVOICE",
            "confidence_score": 0.99,
            "is_readable": True,
            "rejection_reason": None,
        },
        "data": {
            "invoice_no": "PI-1001",
            "customer": "Global Corp",
            "line_items": [
                {"title": "Product X", "qty": 5, "price": 500}
            ],
            "total": 2500,
        },
        "processing_time_ms": 110.0,
    }

    with patch(
        "app.sales.views.processor.process_document_dynamic",
        new_callable=AsyncMock,
    ) as mock_process:
        mock_process.return_value = mock_result

        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "file_base64": base64.b64encode(b"%PDF-mock").decode("utf-8"),
                "target_schema": {
                    "type": "object",
                    "properties": {
                        "invoice_no": {"type": "string"},
                        "customer": {"type": "string"},
                        "total": {"type": "number"},
                    },
                    "required": ["invoice_no", "customer", "total"],
                },
                "context_instructions": "Convert all prices to integer paise if applicable.",
                "context_data": {"caller_system": "any_erp", "company_id": 99},
            }
            res = await client.post("/api/v1/sales/resolve-document", json=payload)

        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ACCEPTED"
        assert data["verification"]["is_valid_po_or_pi"] is True
        assert data["data"]["invoice_no"] == "PI-1001"
        assert data["data"]["customer"] == "Global Corp"


@pytest.mark.asyncio
async def test_dynamic_resolve_document_rejected(test_app):
    mock_result = {
        "status": "REJECTED",
        "verification": {
            "is_valid_po_or_pi": False,
            "document_type": "BILL_OF_LADING",
            "confidence_score": 0.95,
            "is_readable": True,
            "rejection_reason": "Not a purchase order or invoice.",
        },
        "data": None,
        "processing_time_ms": 75.0,
    }

    with patch(
        "app.sales.views.processor.process_document_dynamic",
        new_callable=AsyncMock,
    ) as mock_process:
        mock_process.return_value = mock_result

        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "file_base64": base64.b64encode(b"%PDF-mock").decode("utf-8"),
                "target_schema": {
                    "type": "object",
                    "properties": {"order_id": {"type": "string"}},
                },
            }
            res = await client.post("/api/v1/sales/resolve-document", json=payload)

        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "REJECTED"
        assert data["verification"]["is_valid_po_or_pi"] is False
        assert data["data"] is None
        assert "Not a purchase order" in data["verification"]["rejection_reason"]
