import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from business_api.main import app, vault_client, init_db, DB_PATH

client = TestClient(app)


class TestBusinessAPI:
    """Test business-api endpoints with mocked vault-api"""

    def setup_method(self):
        """Reset the database before each test"""
        import os
        db_path = "./test_business.db"
        if os.path.exists(db_path):
            os.remove(db_path)
        # Temporarily override DB path and re-init
        import business_api.main as main_module
        main_module.DB_PATH = db_path
        init_db()

    def test_root(self):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "business-api"

    def test_health(self):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    @patch.object(vault_client, "tokenize", new_callable=AsyncMock)
    def test_register(self, mock_tokenize):
        """Test user registration - calls vault-api tokenize, stores reference_key only"""
        mock_tokenize.return_value = {
            "reference_key": "ref-test-123",
            "masked_aadhaar": "xxxxxxxx9012",
        }

        response = client.post(
            "/register",
            json={
                "aadhaar_number": "123456789012",
                "name": "Test User",
                "email": "test@example.com",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["user_id"].startswith("user-")
        assert data["reference_key"] == "ref-test-123"
        assert data["masked_aadhaar"] == "xxxxxxxx9012"
        mock_tokenize.assert_called_once()

    @patch.object(vault_client, "tokenize", new_callable=AsyncMock)
    @patch.object(vault_client, "detokenize", new_callable=AsyncMock)
    def test_register_and_get_user_roundtrip(self, mock_detokenize, mock_tokenize):
        """Test full flow: register stores ref_key, get_user decrypts via vault-api"""
        mock_tokenize.return_value = {
            "reference_key": "ref-test-456",
            "masked_aadhaar": "xxxxxxxx9012",
        }

        # Register
        reg_response = client.post(
            "/register",
            json={
                "aadhaar_number": "123456789012",
                "name": "Test User",
                "email": "test@example.com",
            },
        )
        assert reg_response.status_code == 200
        user_id = reg_response.json()["user_id"]

        # Mock detokenize to return decrypted data
        mock_detokenize.return_value = {
            "aadhaar_number": "123456789012",
            "name": "Test User",
            "email": "test@example.com",
        }

        # Get user - should decrypt Aadhaar from vault-api
        get_response = client.get(f"/user/{user_id}")
        assert get_response.status_code == 200
        data = get_response.json()
        assert data["user_id"] == user_id
        assert data["reference_key"] == "ref-test-456"
        assert data["aadhaar_number"] == "123456789012"
        assert data["name"] == "Test User"
        assert data["email"] == "test@example.com"

    def test_get_user_not_found(self):
        response = client.get("/user/user-nonexistent")
        assert response.status_code == 404

    @patch.object(vault_client, "tokenize", new_callable=AsyncMock)
    def test_list_users(self, mock_tokenize):
        """Test list users - only reference_key, no plaintext Aadhaar"""
        mock_tokenize.return_value = {
            "reference_key": "ref-test-789",
            "masked_aadhaar": "xxxxxxxx9012",
        }

        client.post(
            "/register",
            json={"aadhaar_number": "123456789012", "name": "Test User"},
        )

        response = client.get("/users")
        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 1
        assert data["users"][0]["user_id"].startswith("user-")
        assert data["users"][0]["reference_key"] == "ref-test-789"
        assert data["users"][0]["name"] == "Test User"
