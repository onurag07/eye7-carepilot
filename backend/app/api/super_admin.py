"""Super Admin Control Plane Management Router (strictly protected by require_super_admin)."""

from __future__ import annotations

import re
import secrets
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import hash_api_key, record_audit_log, require_super_admin
from app.db.database import get_db
from app.db.models import (
    DEFAULT_FEATURE_FLAGS,
    DEFAULT_PRICING,
    PLAN_QUOTA_DEFAULTS,
    AIUsageLog,
    Appointment,
    Branch,
    ChatMessage,
    Claim,
    Doctor,
    Escalation,
    StaffUser,
    SuperAdmin,
    SuperAdminAuditLog,
    Tenant,
    WebhookDelivery,
    WhatsAppTemplate,
)
from app.db.seed import seed_whatsapp_templates_for_tenant
from app.services.auth import hash_password
from app.services.webhook_dispatcher import retry_webhook_delivery

router = APIRouter(prefix="/api/super-admin", tags=["super-admin"])

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")


class BranchSeedInput(BaseModel):
    code: str
    name: str
    city_zone: str = "Main Zone"
    is_flagship: bool = False
    timings: str = "Mon–Sat 9:30 AM–6:30 PM"
    open_days: List[str] = Field(default_factory=lambda: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"])
    closed_days: List[str] = Field(default_factory=lambda: ["Sun"])
    specialties: List[str] = Field(default_factory=lambda: ["Specs Removal", "Cataract", "General Ophthalmology"])
    address: str = "Main Road"
    doctor_name: Optional[str] = "Dr. Chief Ophthalmologist"
    doctor_specialty: Optional[str] = "Refractive & Cataract Surgery"


class TenantCreateRequest(BaseModel):
    name: str
    slug: str
    tagline: str = "Ophthalmology Triage & IRDAI TPA Co-Pilot"
    helpline: str = "(011) 40 40 40 70"
    city: str = "Jaipur"
    primary_color: str = "#0F4C5C"
    accent_color: str = "#0D9488"
    plan_tier: str = "PILOT"  # PILOT | GROWTH | ENTERPRISE
    status: str = "ACTIVE"  # ACTIVE | TRIAL | SUSPENDED
    ai_calls_limit: Optional[int] = None
    feature_flags_json: Optional[Dict[str, bool]] = None
    pricing_json: Optional[Dict[str, Any]] = None
    hms_webhook_url: Optional[str] = None
    contact_email: Optional[str] = None
    branches: List[BranchSeedInput] = Field(default_factory=list)


class TenantPatchRequest(BaseModel):
    name: Optional[str] = None
    tagline: Optional[str] = None
    helpline: Optional[str] = None
    city: Optional[str] = None
    primary_color: Optional[str] = None
    accent_color: Optional[str] = None
    plan_tier: Optional[str] = None
    ai_calls_limit: Optional[int] = None
    feature_flags_json: Optional[Dict[str, bool]] = None
    pricing_json: Optional[Dict[str, Any]] = None
    hms_webhook_url: Optional[str] = None
    contact_email: Optional[str] = None


class TenantStatusRequest(BaseModel):
    status: str  # ACTIVE | TRIAL | SUSPENDED
    reason: str


def _serialize_tenant(db: Session, t: Tenant) -> Dict[str, Any]:
    return {
        "id": t.id,
        "slug": t.slug,
        "name": t.name,
        "tagline": t.tagline,
        "helpline": t.helpline,
        "city": t.city,
        "primary_color": t.primary_color,
        "accent_color": t.accent_color,
        "status": t.status,
        "plan_tier": t.plan_tier,
        "ai_calls_limit": t.ai_calls_limit,
        "ai_calls_used": t.ai_calls_used,
        "feature_flags_json": t.feature_flags_json or dict(DEFAULT_FEATURE_FLAGS),
        "pricing_json": t.pricing_json or dict(DEFAULT_PRICING),
        "api_key_prefix": t.api_key_prefix,
        "hms_webhook_url": t.hms_webhook_url,
        "contact_email": t.contact_email,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "branch_count": db.query(Branch).filter(Branch.tenant_id == t.id).count(),
        "doctor_count": db.query(Doctor).filter(Doctor.tenant_id == t.id).count(),
        "appointment_count": db.query(Appointment).filter(Appointment.tenant_id == t.id).count(),
        "claims_count": db.query(Claim).filter(Claim.tenant_id == t.id).count(),
        "open_escalations": db.query(Escalation).filter(Escalation.tenant_id == t.id, Escalation.status == "OPEN").count(),
    }


@router.get("/overview")
def get_platform_overview(
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenants = db.query(Tenant).order_by(Tenant.ai_calls_used.desc()).all()
    deliveries = db.query(WebhookDelivery).all()
    delivered_count = sum(1 for d in deliveries if d.delivery_status == "DELIVERED")
    webhook_health_pct = round((delivered_count / len(deliveries)) * 100) if deliveries else 100

    return {
        "metrics": {
            "total_tenants": len(tenants),
            "active_tenants": sum(1 for t in tenants if t.status == "ACTIVE"),
            "trial_tenants": sum(1 for t in tenants if t.status == "TRIAL"),
            "suspended_tenants": sum(1 for t in tenants if t.status == "SUSPENDED"),
            "total_appointments": db.query(Appointment).count(),
            "total_claims": db.query(Claim).count(),
            "open_escalations": db.query(Escalation).filter(Escalation.status == "OPEN").count(),
            "total_ai_calls_used": sum(t.ai_calls_used for t in tenants),
            "webhook_success_rate_pct": webhook_health_pct,
        },
        "leaderboard": [_serialize_tenant(db, t) for t in tenants],
    }


@router.get("/tenants")
def list_tenants(
    status: Optional[str] = Query(None),
    plan_tier: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    query = db.query(Tenant)
    if status and status != "ALL":
        query = query.filter(Tenant.status == status.upper())
    if plan_tier and plan_tier != "ALL":
        query = query.filter(Tenant.plan_tier == plan_tier.upper())
    tenants = query.order_by(Tenant.id.asc()).all()
    if search:
        s = search.strip().lower()
        tenants = [t for t in tenants if s in t.name.lower() or s in t.slug.lower() or s in t.city.lower()]
    return {"tenants": [_serialize_tenant(db, t) for t in tenants]}


@router.post("/tenants")
def create_tenant(
    req: TenantCreateRequest,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    slug = req.slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise HTTPException(
            status_code=400,
            detail="Invalid slug. Use lowercase alphanumeric characters and hyphens (min 3 chars).",
        )
    if db.query(Tenant).filter(Tenant.slug == slug).first():
        raise HTTPException(status_code=409, detail=f"Tenant slug '{slug}' already exists.")

    plan = req.plan_tier.upper().strip()
    if plan not in PLAN_QUOTA_DEFAULTS:
        raise HTTPException(status_code=400, detail="plan_tier must be PILOT, GROWTH, or ENTERPRISE.")

    raw_api_key = f"cp_live_{slug[:8]}_{secrets.token_urlsafe(18)}"
    raw_wh_secret = f"whsec_{secrets.token_hex(16)}"

    tenant = Tenant(
        slug=slug,
        name=req.name.strip(),
        tagline=req.tagline.strip(),
        helpline=req.helpline.strip(),
        city=req.city.strip(),
        primary_color=req.primary_color,
        accent_color=req.accent_color,
        status=req.status.upper().strip(),
        plan_tier=plan,
        ai_calls_limit=req.ai_calls_limit or PLAN_QUOTA_DEFAULTS[plan],
        ai_calls_used=0,
        feature_flags_json=req.feature_flags_json or dict(DEFAULT_FEATURE_FLAGS),
        pricing_json=req.pricing_json or dict(DEFAULT_PRICING),
        api_key_hash=hash_api_key(raw_api_key),
        api_key_prefix=raw_api_key[:16],
        hms_webhook_url=req.hms_webhook_url,
        hms_webhook_secret=raw_wh_secret,
        contact_email=req.contact_email,
    )
    db.add(tenant)
    db.flush()

    branches_input = req.branches or [
        BranchSeedInput(
            code="MAIN_CENTRE",
            name=f"{req.name.strip()} — Main Centre",
            city_zone=req.city.strip(),
            is_flagship=True,
        )
    ]
    for b_in in branches_input:
        branch = Branch(
            tenant_id=tenant.id,
            code=b_in.code.upper().strip().replace(" ", "_"),
            name=b_in.name.strip(),
            city_zone=b_in.city_zone,
            is_flagship=b_in.is_flagship,
            timings=b_in.timings,
            open_days=b_in.open_days,
            closed_days=b_in.closed_days,
            specialties=b_in.specialties,
            address=b_in.address,
            helpline=req.helpline.strip(),
        )
        db.add(branch)
        db.flush()
        if b_in.doctor_name:
            db.add(
                Doctor(
                    tenant_id=tenant.id,
                    branch_id=branch.id,
                    name=b_in.doctor_name,
                    designation="Senior Ophthalmologist",
                    specialty=b_in.doctor_specialty or "Specs Removal & Cataract",
                    available_slots=["10:00 AM", "1:00 PM", "4:30 PM"],
                )
            )

    # Create default clinic TPA + Hospital ADMIN logins and starter WhatsApp templates
    default_branch_code = branches_input[0].code.upper().strip().replace(" ", "_")
    db.add_all(
        [
            StaffUser(
                tenant_id=tenant.id,
                email=f"admin@{slug}.in",
                full_name=f"{req.name.strip()} Hospital Admin",
                role="ADMIN",
                branch_code=default_branch_code,
                password_hash=hash_password("Eye7@2026"),
            ),
            StaffUser(
                tenant_id=tenant.id,
                email=f"tpa@{slug}.in",
                full_name=f"{req.name.strip()} TPA Lead",
                role="TPA_COORDINATOR",
                branch_code=default_branch_code,
                password_hash=hash_password("Eye7@2026"),
            ),
        ]
    )
    seed_whatsapp_templates_for_tenant(db, tenant)
    db.commit()
    db.refresh(tenant)

    record_audit_log(
        db,
        admin.email,
        "TENANT_CREATED",
        tenant.slug,
        {"name": tenant.name, "plan_tier": tenant.plan_tier, "branches": len(branches_input)},
    )

    return {
        "tenant": _serialize_tenant(db, tenant),
        "raw_api_key": raw_api_key,
        "raw_hms_webhook_secret": raw_wh_secret,
        "demo_url": f"/clinic/{tenant.slug}",
        "one_time_warning": "Store this API key & webhook secret securely now. They will not be displayed again.",
    }


@router.patch("/tenants/{tenant_id}")
def update_tenant(
    tenant_id: int,
    req: TenantPatchRequest,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")

    changed: Dict[str, Any] = {}
    for field in (
        "name",
        "tagline",
        "helpline",
        "city",
        "primary_color",
        "accent_color",
        "plan_tier",
        "ai_calls_limit",
        "feature_flags_json",
        "pricing_json",
        "hms_webhook_url",
        "contact_email",
    ):
        val = getattr(req, field)
        if val is not None:
            setattr(tenant, field, val)
            changed[field] = val

    db.commit()
    db.refresh(tenant)
    record_audit_log(db, admin.email, "TENANT_UPDATED", tenant.slug, changed)
    return {"tenant": _serialize_tenant(db, tenant)}


@router.post("/tenants/{tenant_id}/status")
def change_tenant_status(
    tenant_id: int,
    req: TenantStatusRequest,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")

    new_status = req.status.upper().strip()
    if new_status not in ("ACTIVE", "TRIAL", "SUSPENDED"):
        raise HTTPException(status_code=400, detail="Status must be ACTIVE, TRIAL, or SUSPENDED.")
    if not req.reason.strip():
        raise HTTPException(status_code=400, detail="A reason is required when changing tenant status.")

    prev_status = tenant.status
    tenant.status = new_status
    db.commit()
    db.refresh(tenant)

    record_audit_log(
        db,
        admin.email,
        "TENANT_STATUS_CHANGED",
        tenant.slug,
        {"from": prev_status, "to": new_status, "reason": req.reason.strip()},
    )
    return {"tenant": _serialize_tenant(db, tenant)}


@router.post("/tenants/{tenant_id}/rotate-api-key")
def rotate_api_key(
    tenant_id: int,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")

    new_key = f"cp_live_{tenant.slug[:8]}_{secrets.token_urlsafe(18)}"
    tenant.api_key_hash = hash_api_key(new_key)
    tenant.api_key_prefix = new_key[:16]
    db.commit()

    record_audit_log(db, admin.email, "API_KEY_ROTATED", tenant.slug, {"prefix": tenant.api_key_prefix})
    return {
        "tenant_slug": tenant.slug,
        "raw_api_key": new_key,
        "api_key_prefix": tenant.api_key_prefix,
        "one_time_warning": "This API key will only be shown once.",
    }


@router.post("/tenants/{tenant_id}/rotate-webhook-secret")
def rotate_webhook_secret(
    tenant_id: int,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")

    new_secret = f"whsec_{secrets.token_hex(16)}"
    tenant.hms_webhook_secret = new_secret
    db.commit()

    record_audit_log(db, admin.email, "WEBHOOK_SECRET_ROTATED", tenant.slug, {})
    return {
        "tenant_slug": tenant.slug,
        "raw_hms_webhook_secret": new_secret,
        "one_time_warning": "This webhook secret will only be shown once.",
    }


@router.post("/tenants/{tenant_id}/reset-quota")
def reset_tenant_quota(
    tenant_id: int,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")

    prev_used = tenant.ai_calls_used
    tenant.ai_calls_used = 0
    db.commit()

    record_audit_log(db, admin.email, "QUOTA_RESET", tenant.slug, {"previous_used": prev_used})
    return {"tenant": _serialize_tenant(db, tenant)}


@router.get("/tenants/{tenant_id}/branches")
def list_tenant_branches(
    tenant_id: int,
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    branches = db.query(Branch).filter(Branch.tenant_id == tenant_id).order_by(Branch.id).all()
    return {
        "branches": [
            {
                "id": b.id,
                "code": b.code,
                "name": b.name,
                "city_zone": b.city_zone,
                "timings": b.timings,
                "open_days": b.open_days,
                "closed_days": b.closed_days,
                "specialties": b.specialties,
            }
            for b in branches
        ]
    }


@router.post("/tenants/{tenant_id}/branches")
def add_tenant_branch(
    tenant_id: int,
    req: BranchSeedInput,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    code = req.code.upper().strip().replace(" ", "_")
    branch = Branch(
        tenant_id=tenant.id,
        code=code,
        name=req.name.strip(),
        city_zone=req.city_zone,
        is_flagship=req.is_flagship,
        timings=req.timings,
        open_days=req.open_days,
        closed_days=req.closed_days,
        specialties=req.specialties,
        address=req.address,
        helpline=tenant.helpline,
    )
    db.add(branch)
    db.flush()
    if req.doctor_name:
        db.add(
            Doctor(
                tenant_id=tenant.id,
                branch_id=branch.id,
                name=req.doctor_name,
                designation="Consultant Ophthalmologist",
                specialty=req.doctor_specialty or "General Ophthalmology",
                available_slots=["10:00 AM", "1:30 PM", "4:30 PM"],
            )
        )
    db.commit()
    record_audit_log(db, admin.email, "BRANCH_ADDED", tenant.slug, {"branch_code": code, "name": req.name})
    return {"id": branch.id, "code": branch.code, "name": branch.name}


@router.get("/webhooks")
def list_webhooks(
    tenant_slug: Optional[str] = Query(None),
    delivery_status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    query = db.query(WebhookDelivery)
    if tenant_slug and tenant_slug != "ALL":
        t = db.query(Tenant).filter(Tenant.slug == tenant_slug).first()
        if t:
            query = query.filter(WebhookDelivery.tenant_id == t.id)
    if delivery_status and delivery_status != "ALL":
        query = query.filter(WebhookDelivery.delivery_status == delivery_status.upper())
    rows = query.order_by(WebhookDelivery.id.desc()).limit(100).all()
    return {
        "webhooks": [
            {
                "id": w.id,
                "tenant_slug": w.tenant.slug if w.tenant else "",
                "tenant_name": w.tenant.name if w.tenant else "",
                "event_type": w.event_type,
                "target_url": w.target_url,
                "payload_json": w.payload_json,
                "signature_hmac": w.signature_hmac,
                "delivery_status": w.delivery_status,
                "http_status": w.http_status,
                "attempts": w.attempts,
                "created_at": w.created_at.isoformat() if w.created_at else None,
            }
            for w in rows
        ]
    }


@router.post("/webhooks/{delivery_id}/retry")
async def retry_webhook(
    delivery_id: int,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    delivery = db.query(WebhookDelivery).filter(WebhookDelivery.id == delivery_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="Webhook delivery not found.")
    tenant = db.query(Tenant).filter(Tenant.id == delivery.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    updated = await retry_webhook_delivery(db, delivery, tenant)
    record_audit_log(db, admin.email, "WEBHOOK_RETRIED", tenant.slug, {"delivery_id": delivery.id, "status": updated.delivery_status})
    return {"id": updated.id, "delivery_status": updated.delivery_status, "attempts": updated.attempts}


@router.get("/ai-usage")
def list_ai_usage_logs(
    tenant_slug: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    query = db.query(AIUsageLog)
    if tenant_slug and tenant_slug != "ALL":
        t = db.query(Tenant).filter(Tenant.slug == tenant_slug).first()
        if t:
            query = query.filter(AIUsageLog.tenant_id == t.id)
    rows = query.order_by(AIUsageLog.id.desc()).limit(100).all()
    return {
        "ai_usage_logs": [
            {
                "id": r.id,
                "tenant_slug": r.tenant.slug if r.tenant else "",
                "endpoint_or_node": r.endpoint_or_node,
                "provider_used": r.provider_used,
                "model_used": r.model_used,
                "est_tokens": r.est_tokens,
                "latency_ms": r.latency_ms,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    total = db.query(SuperAdminAuditLog).count()
    rows = (
        db.query(SuperAdminAuditLog)
        .order_by(SuperAdminAuditLog.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "audit_logs": [
            {
                "id": a.id,
                "admin_email": a.admin_email,
                "action": a.action,
                "target_tenant_slug": a.target_tenant_slug,
                "metadata_json": a.metadata_json,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in rows
        ],
    }


@router.get("/whatsapp-templates")
def list_super_admin_whatsapp_templates(
    tenant_slug: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    """Cross-tenant view of all WhatsApp templates configured by Hospital Admins."""
    tenants = {t.id: t for t in db.query(Tenant).all()}
    query = db.query(WhatsAppTemplate)
    if tenant_slug and tenant_slug != "ALL":
        t = db.query(Tenant).filter(Tenant.slug == tenant_slug).first()
        if t:
            query = query.filter(WhatsAppTemplate.tenant_id == t.id)
    rows = query.order_by(WhatsAppTemplate.tenant_id.asc(), WhatsAppTemplate.sequence_order.asc()).limit(200).all()
    return {
        "templates": [
            {
                "id": tpl.id,
                "tenant_slug": tenants[tpl.tenant_id].slug if tpl.tenant_id in tenants else "",
                "tenant_name": tenants[tpl.tenant_id].name if tpl.tenant_id in tenants else "",
                "name": tpl.name,
                "category": tpl.category,
                "language": tpl.language,
                "trigger_event": tpl.trigger_event,
                "body_text": tpl.body_text,
                "sequence_order": tpl.sequence_order,
                "is_active": bool(tpl.is_active),
                "meta_status": tpl.meta_status,
            }
            for tpl in rows
        ]
    }


@router.get("/chat-logs")
def list_super_admin_chat_logs(
    tenant_slug: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=300),
    db: Session = Depends(get_db),
    _admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    """Cross-tenant WhatsApp conversation audit logs (with templates & delivery statuses)."""
    tenants = {t.id: t for t in db.query(Tenant).all()}
    query = db.query(ChatMessage)
    if tenant_slug and tenant_slug != "ALL":
        t = db.query(Tenant).filter(Tenant.slug == tenant_slug).first()
        if t:
            query = query.filter(ChatMessage.tenant_id == t.id)
    rows = query.order_by(ChatMessage.id.desc()).limit(limit).all()
    return {
        "chat_logs": [
            {
                "id": m.id,
                "tenant_slug": tenants[m.tenant_id].slug if m.tenant_id in tenants else "",
                "patient_id": m.patient_id,
                "thread_id": m.thread_id,
                "sender": m.sender,
                "channel": m.channel,
                "text": m.text,
                "template_name": m.template_name,
                "template_params_json": m.template_params_json or [],
                "delivery_status": m.delivery_status,
                "route": m.route,
                "red_flag": bool(m.red_flag),
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in rows
        ]
    }


@router.post("/tenants/{tenant_id}/impersonate-log")
def log_impersonation(
    tenant_id: int,
    db: Session = Depends(get_db),
    admin: SuperAdmin = Depends(require_super_admin),
) -> Dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    record_audit_log(
        db,
        admin.email,
        "IMPERSONATION_LAUNCHED",
        tenant.slug,
        {"launch_url": f"/clinic/{tenant.slug}"},
    )
    return {"launch_url": f"/clinic/{tenant.slug}", "tenant_slug": tenant.slug}
