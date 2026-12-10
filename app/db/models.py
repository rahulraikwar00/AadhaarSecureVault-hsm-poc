from typing import Optional, List
from datetime import datetime
import json
import uuid
import hashlib


class AadhaarData:
    def __init__(
        self,
        aadhaar_number: str,
        name: Optional[str] = None,
        date_of_birth: Optional[str] = None,
        gender: Optional[str] = None,
        address: Optional[str] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        biometric_data: Optional[str] = None
    ):
        self.aadhaar_number = aadhaar_number
        self.name = name
        self.date_of_birth = date_of_birth
        self.gender = gender
        self.address = address
        self.phone = phone
        self.email = email
        self.biometric_data = biometric_data

    def to_dict(self) -> dict:
        result = {}
        for attr in ['aadhaar_number', 'name', 'date_of_birth', 'gender', 'address', 'phone', 'email', 'biometric_data']:
            result[attr] = getattr(self, attr, None)
        return result

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "AadhaarData":
        return cls(
            aadhaar_number=data.get('aadhaar_number', ''),
            name=data.get('name'),
            date_of_birth=data.get('date_of_birth'),
            gender=data.get('gender'),
            address=data.get('address'),
            phone=data.get('phone'),
            email=data.get('email'),
            biometric_data=data.get('biometric_data')
        )


class TokenResponse:
    def __init__(self, token: str, masked_aadhaar: str, created_at: str):
        self.token = token
        self.masked_aadhaar = masked_aadhaar
        self.created_at = created_at
