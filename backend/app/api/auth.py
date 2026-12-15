"""Staff Authentication API endpoints (login & current profile)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import StaffUser
from app.services.auth import create_signed_token, get_current_staff, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


def _staff_profile(staff: StaffUser) -> Dict[str, Any]:
    return {
        "id": staff.id,
        "email": staff.email,
        "full_name": staff.full_name,
        "role": staff.role,
        "branch_code": staff.branch_code,
    }


@router.post("/login")
def staff_login(req: LoginRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Authenticate Eye7 hospital/TPA staff and issue signed session token."""
    staff = db.query(StaffUser).filter(StaffUser.email == req.email.strip().lower()).first()
    if not staff or not verify_password(req.password, staff.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid staff email or password.",
        )
    if not staff.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account inactive.")

    token = create_signed_token({"scope": "staff", "staff_id": staff.id, "role": staff.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "staff": _staff_profile(staff),
    }


@router.get("/me")
def get_me(staff: StaffUser = Depends(get_current_staff)) -> Dict[str, Any]:
    """Return currently authenticated staff user profile."""
    return {"staff": _staff_profile(staff)}
