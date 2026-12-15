"""
Pure-Python Staff Authentication & Signed Token Service.
Zero native dependencies (stdlib hashlib.pbkdf2_hmac + hmac + base64).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import StaffUser, Tenant

security = HTTPBearer(auto_error=False)


def _signing_secret() -> bytes:
    settings = get_settings()
    seed = f"eye7-carepilot-secret-{settings.WHATSAPP_VERIFY_TOKEN}-{settings.DATABASE_URL[:24]}"
    return hashlib.sha256(seed.encode("utf-8")).digest()


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """Hash password using PBKDF2-HMAC-SHA256."""
    actual_salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), actual_salt, 120_000)
    return f"{actual_salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time PBKDF2 password verification."""
    try:
        salt_hex, digest_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(data: str) -> bytes:
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def create_signed_token(payload: Dict[str, Any], ttl_seconds: int = 86400) -> str:
    """Create an HMAC-SHA256 signed token with expiration."""
    body = dict(payload)
    body["exp"] = int(time.time()) + ttl_seconds
    raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = _b64encode(raw)
    sig = _b64encode(hmac.new(_signing_secret(), b64.encode("ascii"), hashlib.sha256).digest())
    return f"{b64}.{sig}"


def verify_signed_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify HMAC signature and expiration, returning payload or None."""
    try:
        b64, sig = token.strip().split(".", 1)
        expected_sig = _b64encode(
            hmac.new(_signing_secret(), b64.encode("ascii"), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(_b64decode(b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def create_dossier_access_token(claim_id: int, ttl_seconds: int = 86400) -> str:
    """Create a claim-scoped token so WhatsApp patient links can download their own PDF safely."""
    return create_signed_token({"scope": "dossier_pdf", "claim_id": claim_id}, ttl_seconds=ttl_seconds)


def verify_dossier_access_token(token: str, claim_id: int) -> bool:
    payload = verify_signed_token(token)
    return bool(
        payload
        and payload.get("scope") == "dossier_pdf"
        and int(payload.get("claim_id", -1)) == int(claim_id)
    )


def get_current_staff(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> StaffUser:
    """FastAPI dependency enforcing authenticated Eye7 hospital/TPA staff."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Staff authentication required. Please log in first.",
        )
    payload = verify_signed_token(credentials.credentials)
    if not payload or payload.get("scope") != "staff":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired staff session. Please log in again.",
        )
    staff = db.query(StaffUser).filter(StaffUser.id == payload.get("staff_id"), StaffUser.is_active == True).first()  # noqa: E712
    if not staff:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Staff account not found or inactive.",
        )
    tenant = db.query(Tenant).filter(Tenant.id == staff.tenant_id).first()
    if tenant and str(tenant.status).upper() == "SUSPENDED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant account is suspended",
        )
    return staff
