from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uuid
import hashlib
import base64
import os
import logging
from datetime import datetime
from typing import Dict

from shared.models import AadhaarData, TokenResponse, VaultData

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Vault API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mock HSM configuration
USE_MOCK_HSM = os.getenv("USE_MOCK_HSM", "true").lower() == "true"
MOCK_HSM_KEY = os.getenv("MOCK_HSM_KEY", "aadhaar-hsm-mock-key-2025")


class MockHSM:
    """Mock HSM that provides encrypt/decrypt for hackathon demo.
    Falls back to real SoftHSM via pkcs11 if available and configured."""

    def __init__(self):
        self.session = None
        self.mock_mode = USE_MOCK_HSM
        self._aes_key = None

        if not self.mock_mode:
            try:
                from pkcs11 import lib

                library_path = os.getenv(
                    "HSM_LIBRARY", "/usr/lib/softhsm/libsofthsm2.so"
                )
                token_label = os.getenv("HSM_TOKEN_LABEL", "AuthToken")
                user_pin = os.getenv("HSM_USER_PIN", "12345678")
                self.lib = lib(library_path)
                self.token = self.lib.get_token(token_label=token_label)
                self.session = self.token.open(user_pin=user_pin)
                self.mock_mode = False
                logger.info("Connected to real SoftHSM")
            except Exception as e:
                logger.warning(f"Real HSM unavailable ({e}), falling back to mock HSM")
                self.mock_mode = True

    def _get_key(self) -> bytes:
        if self._aes_key is None:
            self._aes_key = hashlib.sha256(MOCK_HSM_KEY.encode()).digest()
        return self._aes_key

    def encrypt(self, data: bytes) -> bytes:
        """Encrypt data - mock mode uses XOR + base64, real mode uses AES-GCM"""
        if self.mock_mode:
            key = self._get_key()
            encrypted = bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
            result = base64.b64encode(encrypted)
            logger.info(f"MOCK HSM encrypted {len(data)} bytes -> {len(result)} bytes")
            return result
        else:
            from pkcs11 import Mechanism

            key = self._get_or_create_aes_key()
            iv = os.urandom(12)
            mechanism = Mechanism.AES_GCM(iv)
            encrypted = key.encrypt(data, mechanism=mechanism)
            return iv + encrypted

    def decrypt(self, encrypted_data: bytes) -> bytes:
        """Decrypt data - mock mode reverses XOR + base64"""
        if self.mock_mode:
            try:
                data = base64.b64decode(encrypted_data)
            except Exception:
                data = encrypted_data
            key = self._get_key()
            decrypted = bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
            logger.info(f"MOCK HSM decrypted {len(encrypted_data)} bytes")
            return decrypted
        else:
            from pkcs11 import Mechanism

            key = self._get_or_create_aes_key()
            iv = encrypted_data[:12]
            ciphertext = encrypted_data[12:]
            mechanism = Mechanism.AES_GCM(iv)
            return key.decrypt(ciphertext, mechanism=mechanism)

    def _get_or_create_aes_key(self):
        """Get or create AES key in real HSM session"""
        label = "vault_key"
        for key in self.session.get_objects():
            if hasattr(key, "label") and key.label == label:
                return key
        from pkcs11 import KeyType

        return self.session.generate_key(
            KeyType.AES,
            length=256,
            label=label,
            token=True,
            private=True,
            sensitive=True,
            extractable=False,
            encrypt=True,
            decrypt=True,
        )

    def sign(self, data: bytes) -> bytes:
        """Sign data - mock uses SHA256, real uses RSA"""
        if self.mock_mode:
            return hashlib.sha256(data).digest()
        from pkcs11 import Mechanism

        key = self._get_or_create_aes_key()
        mechanism = Mechanism.RSA_PKCS
        return key.sign(data, mechanism=mechanism)

    def list_keys(self):
        if self.mock_mode:
            return [{"label": "mock_key", "key_type": "RSA-2048", "status": "mock"}]
        keys = []
        for key in self.session.get_objects():
            if hasattr(key, "label") and key.label:
                keys.append(
                    {
                        "label": key.label,
                        "key_type": str(key.key_type),
                        "id": hex(key.id)[:10] if key.id else None,
                    }
                )
        return keys


hsm = MockHSM()

# In-memory vault store
vault_store: Dict[str, VaultData] = {}


def mask_aadhaar(aadhaar_number: str, visible_digits: int = 4) -> str:
    if len(aadhaar_number) <= visible_digits:
        return "x" * len(aadhaar_number)
    return (
        "x" * (len(aadhaar_number) - visible_digits) + aadhaar_number[-visible_digits:]
    )


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return "x" * len(email) if email else ""
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = "x" * len(local)
    else:
        masked_local = local[0] + "x" * (len(local) - 2) + local[-1]
    return f"{masked_local}@{domain}"


def mask_phone(phone: str) -> str:
    if len(phone) <= 4:
        return "x" * len(phone)
    return "x" * (len(phone) - 4) + phone[-4:]


def mask_data(data: dict) -> dict:
    masked = {}
    for key, value in data.items():
        if value is None:
            masked[key] = None
        elif key == "aadhaar_number":
            masked[key] = mask_aadhaar(value)
        elif key == "email":
            masked[key] = mask_email(value)
        elif key == "phone":
            masked[key] = mask_phone(value)
        else:
            masked[key] = value
    return masked


@app.get("/")
async def root():
    return {
        "service": "vault-api",
        "status": "running",
        "hsm_mode": "mock" if hsm.mock_mode else "real",
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "hsm_mode": "mock" if hsm.mock_mode else "real",
        "timestamp": datetime.now().isoformat(),
    }


@app.post("/tokenize", response_model=TokenResponse)
async def tokenize(data: AadhaarData):
    """Encrypt Aadhaar data with mock HSM and return reference_key"""
    reference_key = f"ref-{uuid.uuid4()}"
    created_at = datetime.now().isoformat()

    # Encrypt the full Aadhaar data
    plaintext = data.model_dump_json().encode("utf-8")
    encrypted_bytes = hsm.encrypt(plaintext)
    encrypted_str = base64.b64encode(encrypted_bytes).decode("utf-8")

    # Create masked version for response
    masked = mask_data(data.model_dump())

    vault_entry = VaultData(
        reference_key=reference_key,
        encrypted_data=encrypted_str,
        masked_data=masked,
        created_at=created_at,
    )
    vault_store[reference_key] = vault_entry

    logger.info(f"Tokenized: reference_key={reference_key}")
    return TokenResponse(
        reference_key=reference_key,
        masked_aadhaar=masked.get("aadhaar_number", ""),
        created_at=created_at,
    )


@app.get("/detokenize/{reference_key}")
async def detokenize(reference_key: str):
    """Decrypt and return full Aadhaar data by reference_key"""
    if reference_key not in vault_store:
        raise HTTPException(status_code=404, detail="Reference key not found")

    entry = vault_store[reference_key]
    if entry.is_deleted:
        raise HTTPException(status_code=404, detail="Reference key has been deleted")

    encrypted_str = entry.encrypted_data
    encrypted_bytes = base64.b64decode(encrypted_str.encode("utf-8"))
    decrypted_bytes = hsm.decrypt(encrypted_bytes)
    decrypted_str = decrypted_bytes.decode("utf-8")

    import json

    data_dict = json.loads(decrypted_str)
    return AadhaarData(**data_dict)


@app.get("/masked/{reference_key}")
async def get_masked(reference_key: str):
    """Return masked data only"""
    if reference_key not in vault_store:
        raise HTTPException(status_code=404, detail="Reference key not found")

    entry = vault_store[reference_key]
    if entry.is_deleted:
        raise HTTPException(status_code=404, detail="Reference key has been deleted")

    return entry.masked_data


@app.delete("/delete/{reference_key}")
async def delete(reference_key: str):
    """Soft delete - mark as deleted"""
    if reference_key not in vault_store:
        raise HTTPException(status_code=404, detail="Reference key not found")

    vault_store[reference_key].is_deleted = True
    logger.info(f"Deleted: reference_key={reference_key}")
    return {"message": "Data deleted successfully", "reference_key": reference_key}


@app.get("/keys")
async def list_keys():
    return {"keys": hsm.list_keys(), "hsm_mode": "mock" if hsm.mock_mode else "real"}
