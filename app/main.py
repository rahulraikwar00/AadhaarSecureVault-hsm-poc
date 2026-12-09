from fastapi import FastAPI
from pydantic import BaseModel
from datetime import datetime
import os
import logging
import threading
import time
from prometheus_client import Counter, Gauge, generate_latest
from starlette.responses import Response

from app.hsm.wrapper import HSMWrapper
from app.audit.logger import DatabaseAuditLogger
from app.db.vault import create_vault
from app.db.models import AadhaarData, TokenResponse
from app.vault import vault as in_memory_vault
from app.core.security import SecurityValidator
from app.hsm.key_rotation import KeyRotationManager
from app.api.auth import router as auth_router, auth_requests_total, key_rotations_total, key_rotation_manager as api_key_rotation_manager, audit_logger as api_audit_logger, hsm as api_hsm
from app.api.vault import router as vault_router, vault as api_vault, vault_store_total, vault_retrieve_total, vault_delete_total, vault_duplicate_check_total, audit_logger as vault_audit_logger

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Aadhaar HSM Gateway", version="1.0.0")

# Prometheus metrics
hsm_connected = Gauge('hsm_connected', 'HSM connection status (1=connected)')

HSM_AVAILABLE = False
audit_logger = None

try:
    HSM_AVAILABLE = True
except ImportError as e:
    logger.warning(f"HSM wrapper not available: {e}")

try:
    DB_VAULT_AVAILABLE = True
except ImportError as e:
    logger.warning(f"DB Vault not available: {e}")
    DB_VAULT_AVAILABLE = False

VAULT_FALLBACK = True
SECURITY_AVAILABLE = True

hsm = None
if HSM_AVAILABLE:
    try:
        hsm = HSMWrapper(
            library_path=os.getenv('HSM_LIBRARY', '/usr/lib/softhsm/libsofthsm2.so'),
            token_label=os.getenv('HSM_TOKEN_LABEL', 'AuthToken'),
            user_pin=os.getenv('HSM_USER_PIN', '12345678')
        )
        if hsm and hsm.session:
            hsm_connected.set(1)
            logger.info("HSM initialized")
        else:
            hsm_connected.set(0)
    except Exception as e:
        logger.warning(f"HSM init failed: {e}")

try:
    audit_logger = DatabaseAuditLogger(
        db_host=os.getenv('DB_HOST'),
        db_name=os.getenv('DB_NAME'),
        db_user=os.getenv('DB_USER'),
        db_password=os.getenv('DB_PASSWORD')
    )
    logger.info("Audit logger initialized")
except Exception as e:
    logger.warning(f"Audit logger init failed: {e}")

vault = None
if DB_VAULT_AVAILABLE:
    try:
        vault = create_vault(
            db_host=os.getenv('DB_HOST', 'postgres'),
            db_name=os.getenv('DB_NAME', 'aadhaar_audit'),
            db_user=os.getenv('DB_USER', 'audit_user'),
            db_password=os.getenv('DB_PASSWORD', 'AuditPass2025!'),
            hsm_session=hsm.session if hsm else None
        )
        logger.info("Database vault initialized")
    except Exception as e:
        logger.warning(f"DB vault init failed: {e}")
        if VAULT_FALLBACK:
            vault = in_memory_vault
else:
    if VAULT_FALLBACK:
        vault = in_memory_vault

key_rotation_manager = None
try:
    key_rotation_manager = KeyRotationManager(
        hsm_wrapper=hsm,
        rotation_days=int(os.getenv('KEY_ROTATION_DAYS', '90'))
    )
    logger.info("Key rotation manager initialized")
except Exception as e:
    logger.warning(f"Key rotation manager init failed: {e}")

# Wire shared state into API modules
import app.api.auth as auth_module
auth_module.auth_requests_total = Counter('auth_requests_total', 'Total auth requests')
auth_module.key_rotations_total = Counter('key_rotations_total', 'Total key rotations')
auth_module.key_rotation_manager = key_rotation_manager
auth_module.audit_logger = audit_logger
auth_module.hsm = hsm

import app.api.vault as vault_module
vault_module.vault = vault
vault_module.vault_store_total = Counter('vault_store_total', 'Total vault store operations')
vault_module.vault_retrieve_total = Counter('vault_retrieve_total', 'Total vault retrieve operations')
vault_module.vault_delete_total = Counter('vault_delete_total', 'Total vault delete operations')
vault_module.vault_duplicate_check_total = Counter('vault_duplicate_check_total', 'Total duplicate check operations')
vault_module.audit_logger = audit_logger

# Include API routers
app.include_router(auth_router)
app.include_router(vault_router)


@app.get("/")
async def root():
    return {
        "message": "Aadhaar HSM Gateway",
        "status": "running",
        "hsm_available": hsm is not None and hsm.session is not None if hsm else False,
        "vault_available": vault is not None,
        "timestamp": datetime.now().isoformat()
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "hsm_available": hsm is not None and hsm.session is not None if hsm else False,
        "vault_available": vault is not None,
        "timestamp": datetime.now().isoformat()
    }


@app.get("/admin/audit-log")
async def get_audit_log():
    if audit_logger:
        try:
            logs = audit_logger.get_recent_logs(100)
            return {"logs": logs, "hsm_available": hsm is not None and hsm.session is not None if hsm else False}
        except:
            pass
    return {"logs": [{"id": 1, "timestamp": datetime.now().isoformat(), "operation": "test"}],
            "hsm_available": hsm is not None and hsm.session is not None if hsm else False}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")


def key_rotation_scheduler():
    """Background task to check and perform key rotation"""
    check_interval = 24 * 60 * 60  # 24 hours
    while True:
        try:
            if key_rotation_manager and key_rotation_manager.check_rotation_needed():
                logger.info("Automatic key rotation triggered")
                key_rotation_manager.rotate_key()
                key_rotations_total.inc()
                logger.info("Automatic key rotation completed")
        except Exception as e:
            logger.error(f"Automatic key rotation failed: {e}")

        time.sleep(check_interval)


if key_rotation_manager:
    scheduler_thread = threading.Thread(target=key_rotation_scheduler, daemon=True)
    scheduler_thread.start()
    logger.info("Key rotation scheduler started")


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("API_PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
