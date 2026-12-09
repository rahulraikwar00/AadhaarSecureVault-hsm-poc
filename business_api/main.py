from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import sqlite3
import uuid
import os
import logging
import httpx
from datetime import datetime
from typing import Optional

from shared.models import (
    AadhaarData,
    RegisterRequest,
    RegisterResponse,
    UserResponse,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Business API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
VAULT_API_URL = os.getenv("VAULT_API_URL", "http://vault-api:8001")
DB_PATH = os.getenv("BUSINESS_DB_PATH", "./business.db")


def get_db():
    """Get SQLite connection"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize SQLite tables"""
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            reference_key TEXT NOT NULL,
            name TEXT,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


# Initialize on startup
@app.on_event("startup")
async def startup():
    init_db()


class VaultClient:
    """HTTP client to talk to vault-api"""

    def __init__(self, base_url: str):
        self.base_url = base_url

    async def tokenize(self, aadhaar_data: AadhaarData):
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base_url}/tokenize",
                json=aadhaar_data.model_dump(),
            )
            resp.raise_for_status()
            return resp.json()

    async def detokenize(self, reference_key: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/detokenize/{reference_key}")
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()

    async def get_masked(self, reference_key: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/masked/{reference_key}")
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()


vault_client = VaultClient(VAULT_API_URL)


@app.get("/")
async def root():
    return {
        "service": "business-api",
        "status": "running",
        "vault_api_url": VAULT_API_URL,
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.post("/register", response_model=RegisterResponse)
async def register(request: RegisterRequest):
    """Register a user with Aadhaar data.
    Business API only stores reference_key - plaintext Aadhaar goes to vault-api."""
    user_id = f"user-{uuid.uuid4()}"
    created_at = datetime.now().isoformat()

    # Convert to AadhaarData for vault-api
    aadhaar_data = AadhaarData(
        aadhaar_number=request.aadhaar_number,
        name=request.name,
        date_of_birth=request.date_of_birth,
        gender=request.gender,
        address=request.address,
        phone=request.phone,
        email=request.email,
        biometric_data=request.biometric_data,
    )

    # Tokenize via vault-api (encrypts Aadhaar, returns reference_key)
    token_result = await vault_client.tokenize(aadhaar_data)
    reference_key = token_result["reference_key"]

    # Store ONLY reference_key in business database - NO plaintext Aadhaar
    conn = get_db()
    conn.execute(
        "INSERT INTO users (user_id, reference_key, name, created_at) VALUES (?, ?, ?, ?)",
        (user_id, reference_key, request.name, created_at),
    )
    conn.commit()
    conn.close()

    logger.info(f"Registered user: user_id={user_id}, reference_key={reference_key}")

    return RegisterResponse(
        user_id=user_id,
        reference_key=reference_key,
        masked_aadhaar=token_result["masked_aadhaar"],
        created_at=created_at,
    )


@app.get("/user/{user_id}", response_model=UserResponse)
async def get_user(user_id: str):
    """Get user data - retrieves reference_key from SQLite, decrypts Aadhaar from vault-api"""
    conn = get_db()
    row = conn.execute(
        "SELECT user_id, reference_key, name, created_at FROM users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="User not found")

    reference_key = row["reference_key"]

    # Detokenize via vault-api (decrypts Aadhaar)
    decrypted = await vault_client.detokenize(reference_key)
    if decrypted is None:
        raise HTTPException(status_code=404, detail="Vault data not found or deleted")

    return UserResponse(
        user_id=row["user_id"],
        reference_key=reference_key,
        aadhaar_number=decrypted["aadhaar_number"],
        name=decrypted.get("name") or row["name"],
        date_of_birth=decrypted.get("date_of_birth"),
        gender=decrypted.get("gender"),
        address=decrypted.get("address"),
        phone=decrypted.get("phone"),
        email=decrypted.get("email"),
        biometric_data=decrypted.get("biometric_data"),
        created_at=row["created_at"],
    )


@app.get("/users")
async def list_users():
    """List all users (reference_key only, no plaintext Aadhaar)"""
    conn = get_db()
    rows = conn.execute(
        "SELECT user_id, reference_key, name, created_at FROM users"
    ).fetchall()
    conn.close()
    return {
        "users": [
            {
                "user_id": row["user_id"],
                "reference_key": row["reference_key"],
                "name": row["name"],
                "created_at": row["created_at"],
            }
            for row in rows
        ],
        "count": len(rows),
    }
