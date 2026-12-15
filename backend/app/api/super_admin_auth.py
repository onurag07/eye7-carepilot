"""Super Admin Control Plane Authentication API (isolated HS256 JWT + bcrypt)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import record_audit_log, require_super_admin
from app.config import get_settings
from app.db.database import get_db
from app.db.models import SuperAdmin

router = APIRouter(prefix="/api/super-admin/auth", tags=["super-admin-auth"])


class SuperAdminLoginRequest(BaseModel):
    email: str
    password: str


def _admin_profile(admin: SuperAdmin) -> Dict[str, Any]:
    return {
        "id": admin.id,
        "email": admin.email,
        "full_name": admin.full_name,
        "role": "super_admin",
        "last_login_at": admin.last_login_at.isoformat() if admin.last_login_at else None,
    }


@router.get("/config")
def get_login_config() -> Dict[str, Any]:
    """Return non-sensitive login UI hints when DEMO_MODE=true."""
    settings = get_settings()
    return {
        "demo_mode": settings.DEMO_MODE,
        "demo_email_hint": settings.SUPER_ADMIN_EMAIL if settings.DEMO_MODE else None,
    }


@router.post("/login")
def super_admin_login(req: SuperAdminLoginRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Validate Super Admin credentials against super_admins and issue HS256 JWT."""
    email = req.email.strip().lower()
    admin = db.query(SuperAdmin).filter(SuperAdmin.email == email).first()
    if not admin:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Super Admin credentials.")

    if not bcrypt.checkpw(req.password.encode("utf-8"), admin.password_hash.encode("utf-8")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Super Admin credentials.")

    if not admin.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin account disabled.")

    now = datetime.now(timezone.utc)
    admin.last_login_at = now
    db.commit()

    settings = get_settings()
    token = jwt.encode(
        {
            "sub": admin.email,
            "role": "super_admin",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=12)).timestamp()),
        },
        settings.SUPER_ADMIN_JWT_SECRET,
        algorithm="HS256",
    )
    record_audit_log(db, admin.email, "SUPER_ADMIN_LOGIN", None, {"ip": "control-plane"})
    return {
        "access_token": token,
        "token_type": "bearer",
        "admin": _admin_profile(admin),
    }


@router.get("/me")
def super_admin_me(admin: SuperAdmin = Depends(require_super_admin)) -> Dict[str, Any]:
    """Verify and return active Super Admin profile."""
    return {"admin": _admin_profile(admin)}
