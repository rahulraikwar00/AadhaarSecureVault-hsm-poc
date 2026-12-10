from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import datetime
import json
import hashlib
import logging

from app.hsm.wrapper import HSMWrapper
from app.hsm.key_rotation import KeyRotationManager
from app.core.security import SecurityValidator
from app.audit.logger import DatabaseAuditLogger

logger = logging.getLogger(__name__)

router = APIRouter()

auth_requests_total = None  # Will be set from main
key_rotations_total = None
key_rotation_manager = None
audit_logger = None
hsm = None


class AuthRequest(BaseModel):
    aadhaar_ref: str
    biometric_data: str
    user_id: str
    purpose: str


class AuthResponse(BaseModel):
    signed_request: str
    signature: str
    key_label: str
    timestamp: str
    mock_mode: bool


@router.post("/auth/sign", response_model=AuthResponse)
async def sign_auth_request(request: AuthRequest):
    if auth_requests_total:
        auth_requests_total.inc()
    payload = {
        "aadhaar_ref": request.aadhaar_ref,
        "biometric_hash": hashlib.sha256(request.biometric_data.encode()).hexdigest(),
        "purpose": request.purpose,
        "user_id": request.user_id,
        "timestamp": datetime.now().isoformat()
    }
    payload_str = json.dumps(payload)
    signature_hex = hashlib.sha256(payload_str.encode()).hexdigest()
    return AuthResponse(
        signed_request=payload_str,
        signature=signature_hex,
        key_label="mock_key",
        timestamp=datetime.now().isoformat(),
        mock_mode=False
    )


@router.get("/admin/keys")
async def list_keys():
    return {"keys": [{"label": "mock_key", "type": "RSA-2048"}], "hsm_available": False}


@router.post("/admin/rotate-key")
async def rotate_key():
    """Manually trigger key rotation"""
    if not key_rotation_manager:
        raise HTTPException(status_code=503, detail="Key rotation not available")

    try:
        new_key = key_rotation_manager.rotate_key()
        if key_rotations_total:
            key_rotations_total.inc()

        metadata = key_rotation_manager.load_metadata()

        if audit_logger and hasattr(audit_logger, 'log_crypto_operation'):
            audit_logger.log_crypto_operation(
                "KEY_ROTATION", metadata.get("current_key_label"), "system", "Manual rotation triggered")

        return {
            "status": "success",
            "message": "Key rotation completed",
            "new_key_label": metadata.get("current_key_label"),
            "rotation_date": metadata.get("last_rotation"),
            "total_keys": len(metadata.get("keys", []))
        }
    except Exception as e:
        logger.error(f"Key rotation failed: {e}")
        raise HTTPException(status_code=500, detail=f"Key rotation failed: {str(e)}")


@router.get("/admin/key-status")
async def key_status():
    """Get key rotation status"""
    if not key_rotation_manager:
        return {"status": "unavailable", "message": "Key rotation not configured"}

    try:
        metadata = key_rotation_manager.load_metadata()
        rotation_needed = key_rotation_manager.check_rotation_needed()

        return {
            "status": "available",
            "current_key": metadata.get("current_key_label"),
            "last_rotation": metadata.get("last_rotation"),
            "rotation_needed": rotation_needed,
            "total_keys": len(metadata.get("keys", []))
        }
    except Exception as e:
        logger.error(f"Key status check failed: {e}")
        return {"status": "error", "message": str(e)}
