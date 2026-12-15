"""
Hospital ADMIN-Only WhatsApp Template Designer & Sequence Builder API.
Allows clinic admins to customize Meta-style templates, variables, CTA buttons,
active state, and execution sequence while restricting TPA_COORDINATOR / ON_CALL_MD (403).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import enforce_tenant_active
from app.db.database import get_db
from app.db.models import StaffUser, Tenant, WhatsAppTemplate
from app.services.auth import get_current_staff

router = APIRouter(prefix="/api", tags=["WhatsApp Templates"])


class TemplateCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    category: str = Field("UTILITY", max_length=40)
    language: str = Field("en", max_length=20)
    trigger_event: str = Field("MANUAL", max_length=60)
    body_text: str = Field(..., min_length=5)
    variables_json: List[str] = Field(default_factory=list)
    buttons_json: List[str] = Field(default_factory=list)
    sequence_order: Optional[int] = None
    is_active: bool = True
    meta_status: str = Field("APPROVED", max_length=30)


class TemplateUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    category: Optional[str] = Field(None, max_length=40)
    language: Optional[str] = Field(None, max_length=20)
    trigger_event: Optional[str] = Field(None, max_length=60)
    body_text: Optional[str] = Field(None, min_length=5)
    variables_json: Optional[List[str]] = None
    buttons_json: Optional[List[str]] = None
    sequence_order: Optional[int] = None
    is_active: Optional[bool] = None
    meta_status: Optional[str] = Field(None, max_length=30)


class TemplateReorderRequest(BaseModel):
    ordered_ids: List[int] = Field(..., min_length=1)


def _slugify_template_name(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw.strip().lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "custom_template"


def _serialize_template(t: WhatsAppTemplate) -> Dict[str, Any]:
    return {
        "id": t.id,
        "tenant_id": t.tenant_id,
        "name": t.name,
        "category": t.category,
        "language": t.language,
        "trigger_event": t.trigger_event,
        "body_text": t.body_text,
        "variables_json": t.variables_json or [],
        "buttons_json": t.buttons_json or [],
        "sequence_order": t.sequence_order,
        "is_active": bool(t.is_active),
        "meta_status": t.meta_status,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


def require_hospital_admin(
    staff: StaffUser = Depends(get_current_staff),
    tenant: Tenant = Depends(enforce_tenant_active),
) -> Tuple[StaffUser, Tenant]:
    """Strictly restrict template design and sequencing to the clinic's ADMIN role."""
    if staff.tenant_id != tenant.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff account does not belong to this hospital tenant.",
        )
    if str(staff.role or "").upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Hospital ADMIN users can design or reorder WhatsApp templates.",
        )
    return staff, tenant


def render_active_template(
    db: Session,
    tenant_id: int,
    trigger_event: str,
    params: List[str],
    fallback_text: str,
) -> Tuple[Optional[str], str, List[str]]:
    """
    Look up the highest-priority active WhatsApp template (lowest sequence_order)
    for a tenant + trigger_event, substitute {{1}}..{{n}} placeholders, and return
    (template_name, rendered_body, quick_reply_buttons).
    """
    tmpl = (
        db.query(WhatsAppTemplate)
        .filter(
            WhatsAppTemplate.tenant_id == tenant_id,
            WhatsAppTemplate.trigger_event == trigger_event,
            WhatsAppTemplate.is_active == True,  # noqa: E712
        )
        .order_by(WhatsAppTemplate.sequence_order.asc(), WhatsAppTemplate.id.asc())
        .first()
    )
    if not tmpl:
        return None, fallback_text, []

    rendered = tmpl.body_text
    for idx, val in enumerate(params, start=1):
        rendered = rendered.replace(f"{{{{{idx}}}}}", str(val))
    return tmpl.name, rendered, list(tmpl.buttons_json or [])


def _list_templates_for_tenant(db: Session, tenant_id: int) -> List[Dict[str, Any]]:
    rows = (
        db.query(WhatsAppTemplate)
        .filter(WhatsAppTemplate.tenant_id == tenant_id)
        .order_by(WhatsAppTemplate.sequence_order.asc(), WhatsAppTemplate.id.asc())
        .all()
    )
    return [_serialize_template(r) for r in rows]


@router.get("/whatsapp/templates")
def list_whatsapp_templates(
    staff: StaffUser = Depends(get_current_staff),
    tenant: Tenant = Depends(enforce_tenant_active),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """List tenant WhatsApp templates ordered by sequence_order."""
    if staff.tenant_id != tenant.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff account does not belong to this hospital tenant.",
        )
    return {
        "tenant_slug": tenant.slug,
        "can_edit": str(staff.role or "").upper() == "ADMIN",
        "templates": _list_templates_for_tenant(db, tenant.id),
    }


@router.get("/tenants/{slug}/whatsapp/templates")
def list_whatsapp_templates_by_slug(
    slug: str,
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """SEO-friendly path-based endpoint to list a clinic's WhatsApp templates."""
    tenant = db.query(Tenant).filter(Tenant.slug == slug.strip().lower()).first()
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Clinic tenant '{slug}' not found.")
    if str(tenant.status).upper() == "SUSPENDED":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant account is suspended")
    if staff.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-tenant access denied.")
    return {
        "tenant_slug": tenant.slug,
        "can_edit": str(staff.role or "").upper() == "ADMIN",
        "templates": _list_templates_for_tenant(db, tenant.id),
    }


@router.post("/whatsapp/templates", status_code=status.HTTP_201_CREATED)
def create_whatsapp_template(
    req: TemplateCreateRequest,
    auth: Tuple[StaffUser, Tenant] = Depends(require_hospital_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _, tenant = auth
    clean_name = _slugify_template_name(req.name)
    exists = (
        db.query(WhatsAppTemplate)
        .filter(WhatsAppTemplate.tenant_id == tenant.id, WhatsAppTemplate.name == clean_name)
        .first()
    )
    if exists:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Template '{clean_name}' already exists for {tenant.name}.",
        )

    seq = req.sequence_order
    if seq is None:
        max_seq = (
            db.query(WhatsAppTemplate)
            .filter(WhatsAppTemplate.tenant_id == tenant.id)
            .order_by(WhatsAppTemplate.sequence_order.desc())
            .first()
        )
        seq = (max_seq.sequence_order + 1) if max_seq else 1

    detected_vars = req.variables_json
    if not detected_vars:
        # Derive placeholder hints automatically if omitted
        nums = sorted(set(re.findall(r"\{\{(\d+)\}\}", req.body_text)), key=lambda x: int(x))
        detected_vars = [f"var_{n}" for n in nums]

    tmpl = WhatsAppTemplate(
        tenant_id=tenant.id,
        name=clean_name,
        category=req.category.upper(),
        language=req.language,
        trigger_event=req.trigger_event.upper(),
        body_text=req.body_text,
        variables_json=detected_vars,
        buttons_json=req.buttons_json,
        sequence_order=seq,
        is_active=req.is_active,
        meta_status=req.meta_status.upper(),
    )
    db.add(tmpl)
    db.commit()
    db.refresh(tmpl)
    return {"status": "created", "template": _serialize_template(tmpl)}


@router.patch("/whatsapp/templates/{template_id}")
def update_whatsapp_template(
    template_id: int,
    req: TemplateUpdateRequest,
    auth: Tuple[StaffUser, Tenant] = Depends(require_hospital_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _, tenant = auth
    tmpl = (
        db.query(WhatsAppTemplate)
        .filter(WhatsAppTemplate.id == template_id, WhatsAppTemplate.tenant_id == tenant.id)
        .first()
    )
    if not tmpl:
        raise HTTPException(status_code=404, detail="WhatsApp template not found for this clinic.")

    if req.name is not None:
        clean_name = _slugify_template_name(req.name)
        dup = (
            db.query(WhatsAppTemplate)
            .filter(
                WhatsAppTemplate.tenant_id == tenant.id,
                WhatsAppTemplate.name == clean_name,
                WhatsAppTemplate.id != tmpl.id,
            )
            .first()
        )
        if dup:
            raise HTTPException(status_code=400, detail=f"Template '{clean_name}' already exists.")
        tmpl.name = clean_name
    if req.category is not None:
        tmpl.category = req.category.upper()
    if req.language is not None:
        tmpl.language = req.language
    if req.trigger_event is not None:
        tmpl.trigger_event = req.trigger_event.upper()
    if req.body_text is not None:
        tmpl.body_text = req.body_text
    if req.variables_json is not None:
        tmpl.variables_json = req.variables_json
    if req.buttons_json is not None:
        tmpl.buttons_json = req.buttons_json
    if req.sequence_order is not None:
        tmpl.sequence_order = req.sequence_order
    if req.is_active is not None:
        tmpl.is_active = req.is_active
    if req.meta_status is not None:
        tmpl.meta_status = req.meta_status.upper()

    db.commit()
    db.refresh(tmpl)
    return {"status": "updated", "template": _serialize_template(tmpl)}


@router.delete("/whatsapp/templates/{template_id}")
def delete_whatsapp_template(
    template_id: int,
    auth: Tuple[StaffUser, Tenant] = Depends(require_hospital_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _, tenant = auth
    tmpl = (
        db.query(WhatsAppTemplate)
        .filter(WhatsAppTemplate.id == template_id, WhatsAppTemplate.tenant_id == tenant.id)
        .first()
    )
    if not tmpl:
        raise HTTPException(status_code=404, detail="WhatsApp template not found for this clinic.")
    db.delete(tmpl)
    db.commit()
    return {"status": "deleted", "template_id": template_id}


@router.post("/whatsapp/templates/reorder")
def reorder_whatsapp_templates(
    req: TemplateReorderRequest,
    auth: Tuple[StaffUser, Tenant] = Depends(require_hospital_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Arrange WhatsApp template sequence_order (Hospital ADMIN only)."""
    _, tenant = auth
    rows = (
        db.query(WhatsAppTemplate)
        .filter(WhatsAppTemplate.tenant_id == tenant.id)
        .all()
    )
    by_id = {r.id: r for r in rows}

    next_order = 1
    seen = set()
    for tid in req.ordered_ids:
        if tid in by_id and tid not in seen:
            by_id[tid].sequence_order = next_order
            next_order += 1
            seen.add(tid)
    # Preserve relative ordering for any remaining tenant templates not listed
    for r in sorted(rows, key=lambda x: (x.sequence_order, x.id)):
        if r.id not in seen:
            r.sequence_order = next_order
            next_order += 1

    db.commit()
    return {
        "status": "reordered",
        "tenant_slug": tenant.slug,
        "templates": _list_templates_for_tenant(db, tenant.id),
    }
