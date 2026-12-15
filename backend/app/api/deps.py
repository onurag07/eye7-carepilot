"""
Multi-Tenant Resolution, Quota/Feature Enforcement, API-Key Auth, and
Strictly Isolated Super Admin JWT Dependencies.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any, Dict, Optional

import jwt
from fastapi import Depends, Header, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import AIUsageLog, SuperAdmin, SuperAdminAuditLog, Tenant

bearer_scheme = HTTPBearer(auto_error=False)


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def get_current_tenant(
    x_tenant_slug: Optional[str] = Header(None, alias="X-Tenant-Slug"),
    clinic: Optional[str] = Query(None),
    db: Session = Depends(get_db),
) -> Tenant:
    """Resolve clinic tenant from X-Tenant-Slug header or ?clinic= param (defaulting to 'eye7')."""
    slug = (x_tenant_slug or clinic or "eye7").strip().lower()
    tenant = db.query(Tenant).filter(Tenant.slug == slug).first()
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Clinic tenant '{slug}' not found.")
    return tenant


def enforce_tenant_active(tenant: Tenant = Depends(get_current_tenant)) -> Tenant:
    """Reject requests cleanly with 403 if the tenant is SUSPENDED."""
    if str(tenant.status).upper() == "SUSPENDED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant account is suspended",
        )
    return tenant


def verify_tenant_api_key(
    x_tenant_slug: Optional[str] = Header(None, alias="X-Tenant-Slug"),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> Tenant:
    """Authenticate external B2B tenant API requests via X-Tenant-Slug + X-API-Key."""
    if not x_tenant_slug or not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Tenant-Slug or X-API-Key header.",
        )
    tenant = db.query(Tenant).filter(Tenant.slug == x_tenant_slug.strip().lower()).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid tenant or API key.")
    if str(tenant.status).upper() == "SUSPENDED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant account is suspended",
        )
    candidate_hash = hash_api_key(x_api_key.strip())
    if not hmac.compare_digest(candidate_hash, tenant.api_key_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key.")
    return tenant


def enforce_feature_flag(tenant: Tenant, flag_name: str) -> None:
    flags = tenant.feature_flags_json or {}
    if not bool(flags.get(flag_name, True)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Feature '{flag_name}' is disabled for tenant '{tenant.slug}'.",
        )


def consume_ai_quota(
    db: Session,
    tenant: Tenant,
    endpoint_or_node: str,
    *,
    provider_used: str = "deterministic",
    model_used: str = "rules-engine",
    est_tokens: int = 250,
    latency_ms: int = 25,
) -> None:
    """Enforce ai_calls_used < ai_calls_limit (429 if exceeded) and record metering row."""
    if tenant.ai_calls_used >= tenant.ai_calls_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Monthly AI quota exceeded ({tenant.ai_calls_used}/{tenant.ai_calls_limit}) for '{tenant.slug}'.",
        )
    tenant.ai_calls_used += 1
    db.add(
        AIUsageLog(
            tenant_id=tenant.id,
            endpoint_or_node=endpoint_or_node,
            provider_used=provider_used,
            model_used=model_used,
            est_tokens=est_tokens,
            latency_ms=latency_ms,
        )
    )
    db.commit()


def require_super_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> SuperAdmin:
    """
    Strictly isolated Super Admin JWT dependency.
    Verifies HS256 PyJWT signed with SUPER_ADMIN_JWT_SECRET and role='super_admin'.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Super Admin authentication required.",
        )
    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SUPER_ADMIN_JWT_SECRET,
            algorithms=["HS256"],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Super Admin token expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Super Admin token.")

    if payload.get("role") != "super_admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient privileges.")

    admin = (
        db.query(SuperAdmin)
        .filter(SuperAdmin.email == str(payload.get("sub", "")).lower(), SuperAdmin.is_active == True)  # noqa: E712
        .first()
    )
    if not admin:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Super Admin account not found.")
    return admin


def record_audit_log(
    db: Session,
    admin_email: str,
    action: str,
    target_tenant_slug: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> SuperAdminAuditLog:
    """Append an immutable entry to super_admin_audit_logs."""
    entry = SuperAdminAuditLog(
        admin_email=admin_email,
        action=action,
        target_tenant_slug=target_tenant_slug,
        metadata_json=metadata or {},
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
