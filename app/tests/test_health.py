from unittest.mock import AsyncMock, MagicMock, patch


class TestHealthEndpoints:
    async def test_health_root(self, client):
        response = await client.get("/api/health/")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "timestamp" in data

    async def test_health_server(self, client):
        response = await client.get("/api/health/server/")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "timestamp" in data

    async def test_health_db_success(self, app, client):
        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock()

        mock_sessionmaker = MagicMock(return_value=mock_session)
        mock_engine = MagicMock()

        app.state.db_engine = mock_engine
        with patch(
            "app.core.database.get_sessionmaker", return_value=mock_sessionmaker
        ):
            response = await client.get("/api/health/db/")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ok"

    async def test_health_db_failure(self, app, client):
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(side_effect=Exception("DB down"))
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock()

        mock_sessionmaker = MagicMock(return_value=mock_session)
        mock_engine = MagicMock()

        app.state.db_engine = mock_engine
        with patch(
            "app.core.database.get_sessionmaker", return_value=mock_sessionmaker
        ):
            response = await client.get("/api/health/db/")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "error"
