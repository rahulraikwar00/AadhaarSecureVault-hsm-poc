from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class AadhaarData(BaseModel):
    aadhaar_number: str
    name: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    biometric_data: Optional[str] = None


class TokenResponse(BaseModel):
    reference_key: str
    masked_aadhaar: str
    created_at: str


class VaultData(BaseModel):
    reference_key: str
    encrypted_data: str
    masked_data: dict
    created_at: str
    is_deleted: bool = False


class RegisterRequest(BaseModel):
    aadhaar_number: str
    name: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    biometric_data: Optional[str] = None


class RegisterResponse(BaseModel):
    user_id: str
    reference_key: str
    masked_aadhaar: str
    created_at: str


class UserResponse(BaseModel):
    user_id: str
    reference_key: str
    aadhaar_number: str
    name: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    biometric_data: Optional[str] = None
    created_at: str
