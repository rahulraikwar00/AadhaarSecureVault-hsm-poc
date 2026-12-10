import pytest
import json
from fastapi.testclient import TestClient

from vault_api.main import app, vault_store, hsm, mask_aadhaar, mask_email, mask_phone

client = TestClient(app)


class TestVaultAPI:
    """Test vault-api endpoints with mock HSM"""

    def setup_method(self):
        """Clear vault store before each test"""
        vault_store.clear()

    def test_root(self):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "vault-api"
        assert data["hsm_mode"] == "mock"

    def test_health(self):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    def test_tokenize_and_detokenize_roundtrip(self):
        """Test full encrypt -> decrypt roundtrip"""
        # Tokenize
        token_response = client.post(
            "/tokenize",
            json={
                "aadhaar_number": "123456789012",
                "name": "Test User",
                "email": "test@example.com",
                "phone": "9876543210",
            },
        )
        assert token_response.status_code == 200
        token_data = token_response.json()
        reference_key = token_data["reference_key"]
        assert reference_key.startswith("ref-")
        assert token_data["masked_aadhaar"] == "xxxxxxxx9012"

        # Detokenize
        detokenize_response = client.get(f"/detokenize/{reference_key}")
        assert detokenize_response.status_code == 200
        decrypted = detokenize_response.json()
        assert decrypted["aadhaar_number"] == "123456789012"
        assert decrypted["name"] == "Test User"
        assert decrypted["email"] == "test@example.com"
        assert decrypted["phone"] == "9876543210"

    def test_get_masked(self):
        """Test masked data endpoint"""
        token_response = client.post(
            "/tokenize",
            json={
                "aadhaar_number": "123456789012",
                "name": "Test User",
                "email": "test@example.com",
                "phone": "9876543210",
            },
        )
        reference_key = token_response.json()["reference_key"]

        masked_response = client.get(f"/masked/{reference_key}")
        assert masked_response.status_code == 200
        masked = masked_response.json()
        assert masked["aadhaar_number"] == "xxxxxxxx9012"
        assert masked["email"] == "txxt@example.com"
        assert masked["phone"] == "xxxxxx3210"

    def test_delete(self):
        """Test soft delete"""
        token_response = client.post(
            "/tokenize",
            json={"aadhaar_number": "123456789012", "name": "Test"},
        )
        reference_key = token_response.json()["reference_key"]

        delete_response = client.delete(f"/delete/{reference_key}")
        assert delete_response.status_code == 200

        # Detokenize should fail after delete
        detokenize_response = client.get(f"/detokenize/{reference_key}")
        assert detokenize_response.status_code == 404

    def test_detokenize_not_found(self):
        """Test detokenize with non-existent key"""
        response = client.get("/detokenize/ref-nonexistent")
        assert response.status_code == 404

    def test_masked_not_found(self):
        """Test masked with non-existent key"""
        response = client.get("/masked/ref-nonexistent")
        assert response.status_code == 404

    def test_delete_not_found(self):
        """Test delete with non-existent key"""
        response = client.delete("/delete/ref-nonexistent")
        assert response.status_code == 404

    def test_mask_aadhaar(self):
        assert mask_aadhaar("123456789012") == "xxxxxxxx9012"
        assert mask_aadhaar("1234") == "xxxx"
        assert mask_aadhaar("12") == "xx"

    def test_mask_email(self):
        assert mask_email("test@example.com") == "txxt@example.com"
        assert mask_email("ab@example.com") == "xx@example.com"

    def test_mask_phone(self):
        assert mask_phone("9876543210") == "xxxxxx3210"
        assert mask_phone("1234") == "xxxx"

    def test_list_keys(self):
        response = client.get("/keys")
        assert response.status_code == 200
        data = response.json()
        assert data["hsm_mode"] == "mock"
        assert len(data["keys"]) == 1
        assert data["keys"][0]["status"] == "mock"
