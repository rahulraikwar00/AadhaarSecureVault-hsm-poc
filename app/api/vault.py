from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import logging

from app.db.vault import create_vault, AadhaarData as DBAadhaarData
from app.db.models import TokenResponse
from app.vault import vault as in_memory_vault
from app.core.security import SecurityValidator
from app.audit.logger import DatabaseAuditLogger

logger = logging.getLogger(__name__)

router = APIRouter()

vault = None
vault_store_total = None
vault_retrieve_total = None
vault_delete_total = None
vault_duplicate_check_total = None
audit_logger = None


class VaultStoreRequest(BaseModel):
    aadhaar_number: str
    name: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    biometric_data: Optional[str] = None
    user_id: str = "system"


class VaultStoreResponse(BaseModel):
    token: str
    masked_aadhaar: str
    created_at: str
    message: str = "Data stored successfully"


class VaultRetrieveResponse(BaseModel):
    token: str
    aadhaar_number: str
    name: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None


class VaultCheckDuplicateRequest(BaseModel):
    aadhaar_number: str


class VaultCheckDuplicateResponse(BaseModel):
    is_duplicate: bool
    token: Optional[str] = None


@router.post("/vault/store", response_model=VaultStoreResponse)
async def vault_store(request: VaultStoreRequest):
    if vault_store_total:
        vault_store_total.inc()

    try:
        if SECURITY_AVAILABLE:
            is_valid, error = SecurityValidator.validate_aadhaar(request.aadhaar_number)
            if not is_valid:
                raise HTTPException(status_code=400, detail=error)
            if request.email:
                is_valid, error = SecurityValidator.validate_email(request.email)
                if not is_valid:
                    raise HTTPException(status_code=400, detail=error)
            if request.phone:
                is_valid, error = SecurityValidator.validate_phone(request.phone)
                if not is_valid:
                    raise HTTPException(status_code=400, detail=error)
            if request.name:
                is_valid, error = SecurityValidator.validate_name(request.name)
                if not is_valid:
                    raise HTTPException(status_code=400, detail=error)

        aadhaar_data = DBAadhaarData(
            aadhaar_number=request.aadhaar_number,
            name=request.name,
            date_of_birth=request.date_of_birth,
            gender=request.gender,
            address=request.address,
            phone=request.phone,
            email=request.email,
            biometric_data=request.biometric_data
        )

        response = vault.store_data(aadhaar_data, request.user_id)
        logger.info(f"Vault store: token={response.token}")

        if audit_logger and hasattr(audit_logger, 'log_vault_operation'):
            audit_logger.log_vault_operation("STORE", response.token, request.user_id, {})

        return VaultStoreResponse(token=response.token, masked_aadhaar=response.masked_aadhaar, created_at=response.created_at)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Vault store failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/vault/tokens")
async def vault_list_tokens():
    if vault_duplicate_check_total:
        vault_duplicate_check_total.inc()
    tokens = vault.get_all_tokens()
    return {"tokens": tokens, "count": len(tokens)}


@router.post("/vault/check-duplicate", response_model=VaultCheckDuplicateResponse)
async def vault_check_duplicate(request: VaultCheckDuplicateRequest):
    if vault_duplicate_check_total:
        vault_duplicate_check_total.inc()
    is_duplicate = vault.check_duplicate(request.aadhaar_number)
    if is_duplicate:
        token = vault.get_token_by_aadhaar(request.aadhaar_number)
        if token:
            if audit_logger and hasattr(audit_logger, 'log_vault_operation'):
                audit_logger.log_vault_operation("CHECK_DUPLICATE", token, "system", {})
            return VaultCheckDuplicateResponse(is_duplicate=True, token=token)
    return VaultCheckDuplicateResponse(is_duplicate=False)


@router.get("/vault/audit")
async def vault_audit(token: str = None, limit: int = 100):
    if audit_logger and hasattr(audit_logger, 'get_vault_logs'):
        logs = audit_logger.get_vault_logs(token, limit)
        return {"logs": logs, "count": len(logs)}
    return {"logs": [], "count": 0, "message": "Audit logging not available"}


@router.get("/vault/{token}", response_model=VaultRetrieveResponse)
async def vault_retrieve(token: str):
    if vault_retrieve_total:
        vault_retrieve_total.inc()
    try:
        data = vault.retrieve_data(token)
        if not data:
            raise HTTPException(status_code=404, detail="Token not found or deleted")
        if audit_logger and hasattr(audit_logger, 'log_vault_operation'):
            audit_logger.log_vault_operation("RETRIEVE", token, "system", {})
        return VaultRetrieveResponse(
            token=token,
            aadhaar_number=data.aadhaar_number,
            name=data.name,
            date_of_birth=data.date_of_birth,
            gender=data.gender,
            address=data.address,
            phone=data.phone,
            email=data.email
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Vault retrieve failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/vault/{token}/masked")
async def vault_get_masked(token: str):
    masked = vault.get_masked(token)
    if not masked:
        raise HTTPException(status_code=404, detail="Token not found or deleted")
    return masked


@router.delete("/vault/{token}")
async def vault_delete(token: str):
    if vault_delete_total:
        vault_delete_total.inc()
    success = vault.delete_data(token)
    if not success:
        raise HTTPException(status_code=404, detail="Token not found")
    if audit_logger and hasattr(audit_logger, 'log_vault_operation'):
        audit_logger.log_vault_operation("DELETE", token, "system", {})
    return {"message": "Data deleted successfully", "token": token}


@router.get("/vault/{token}/validate")
async def vault_validate_token(token: str):
    is_valid = vault.check_duplicate_by_token(token)
    return {"token": token, "is_valid": is_valid, "status": "active" if is_valid else "not_found_or_deleted"}


# These are set from main.py after initialization
SECURITY_AVAILABLE = True
DB_VAULT_AVAILABLE = True
VAULT_FALLBACK = True
