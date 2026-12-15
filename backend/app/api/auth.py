"""Tenant-scoped Staff Authentication API endpoints (login & current profile)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import enforce_tenant_active
from app.db.database import get_db
from app.db.models import StaffUser, Tenant
from app.services.auth import create_signed_token, get_current_staff, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


def _staff_profile(staff: StaffUser, tenant_slug: str = "eye7") -> Dict[str, Any]:
    return {
        "id": staff.id,
        "tenant_id": staff.tenant_id,
        "tenant_slug": tenant_slug,
        "email": staff.email,
        "full_name": staff.full_name,
        "role": staff.role,
        "branch_code": staff.branch_code,
    }


@router.post("/login")
def staff_login(
    req: LoginRequest,
    tenant: Tenant = Depends(enforce_tenant_active),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Authenticate hospital/TPA staff for the active tenant and issue signed session token."""
    staff = (
        db.query(StaffUser)
        .filter(StaffUser.tenant_id == tenant.id, StaffUser.email == req.email.strip().lower())
        .first()
    )
    if not staff or not verify_password(req.password, staff.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid staff email or password.",
        )
    if not staff.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account inactive.")

    token = create_signed_token(
        {"scope": "staff", "staff_id": staff.id, "tenant_id": tenant.id, "role": staff.role}
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "staff": _staff_profile(staff, tenant.slug),
    }


@router.get("/me")
def get_me(
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return currently authenticated staff user profile."""
    tenant = db.query(Tenant).filter(Tenant.id == staff.tenant_id).first()
    return {"staff": _staff_profile(staff, tenant.slug if tenant else "eye7")}
