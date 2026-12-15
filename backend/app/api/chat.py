"""Multi-Tenant Web Simulator chat, branding, persistent history, DPDP-gated upload & sample docs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import (
    consume_ai_quota,
    enforce_feature_flag,
    enforce_tenant_active,
    get_current_tenant,
)
from app.db.database import get_db
from app.db.models import ChatMessage, Patient, Tenant
from app.graph.workflow import run_carepilot_turn
from app.rules.pii_guard import check_dpdp_consent
from app.services.ocr_extractor import extract_document_payload
from app.services.sample_docs_gen import ensure_sample_docs

router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    patient_id: Optional[int] = None
    sender_phone: str = "+919811009999"
    patient_name: Optional[str] = None
    text: str
    dpdp_consent: bool = False
    thread_id: Optional[str] = None
    sample_doc_name: Optional[str] = None


def _resolve_or_create_patient(
    db: Session,
    tenant: Tenant,
    req_phone: str,
    patient_id: Optional[int],
    name: Optional[str],
) -> Patient:
    if patient_id is not None:
        patient = (
            db.query(Patient)
            .filter(Patient.id == patient_id, Patient.tenant_id == tenant.id)
            .first()
        )
        if patient:
            return patient
    patient = (
        db.query(Patient)
        .filter(Patient.phone == req_phone, Patient.tenant_id == tenant.id)
        .first()
    )
    if patient:
        return patient

    count = db.query(Patient).count() + 101
    prefix = tenant.slug.upper()[:4]
    new_pt = Patient(
        tenant_id=tenant.id,
        patient_code=f"{prefix}-PT-{count}",
        name=name or f"Walk-In Patient {count}",
        phone=req_phone,
        age=30,
        preferred_language="hinglish",
        dpdp_consent=False,
        current_stage="Enquiry",
        clinical_summary=f"New WhatsApp enquiry ({tenant.name}).",
    )
    db.add(new_pt)
    db.commit()
    db.refresh(new_pt)
    return new_pt


def persist_chat_message(
    db: Session,
    *,
    tenant_id: int,
    patient_id: int,
    thread_id: str,
    sender: str,
    channel: str,
    text: str,
    quick_replies: Optional[List[str]] = None,
    dossier_url: Optional[str] = None,
    red_flag: bool = False,
    attachment_label: Optional[str] = None,
    template_name: Optional[str] = None,
    template_params_json: Optional[List[Any]] = None,
    delivery_status: str = "DELIVERED",
    wa_message_id: Optional[str] = None,
    route: Optional[str] = None,
    metadata_json: Optional[Dict[str, Any]] = None,
) -> ChatMessage:
    msg = ChatMessage(
        tenant_id=tenant_id,
        patient_id=patient_id,
        thread_id=thread_id,
        sender=sender,
        channel=channel,
        text=text,
        quick_replies=quick_replies or [],
        dossier_url=dossier_url,
        red_flag=red_flag,
        attachment_label=attachment_label,
        template_name=template_name,
        template_params_json=template_params_json or [],
        delivery_status=delivery_status,
        wa_message_id=wa_message_id,
        route=route,
        metadata_json=metadata_json or {},
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


@router.get("/tenant/branding")
def get_tenant_branding(tenant: Tenant = Depends(get_current_tenant)) -> Dict[str, Any]:
    """Return clinic branding, theme colors, helpline & status."""
    return {
        "id": tenant.id,
        "slug": tenant.slug,
        "name": tenant.name,
        "tagline": tenant.tagline,
        "helpline": tenant.helpline,
        "city": tenant.city,
        "primary_color": tenant.primary_color,
        "accent_color": tenant.accent_color,
        "status": tenant.status,
        "plan_tier": tenant.plan_tier,
        "feature_flags_json": tenant.feature_flags_json,
    }


@router.get("/tenants/{slug}/branding")
def get_tenant_branding_by_slug(slug: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """SEO-friendly path-based branding endpoint (/api/tenants/{slug}/branding)."""
    clean_slug = slug.strip().lower()
    tenant = db.query(Tenant).filter(Tenant.slug == clean_slug).first()
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Clinic tenant '{clean_slug}' not found.")
    return {
        "id": tenant.id,
        "slug": tenant.slug,
        "name": tenant.name,
        "tagline": tenant.tagline,
        "helpline": tenant.helpline,
        "city": tenant.city,
        "primary_color": tenant.primary_color,
        "accent_color": tenant.accent_color,
        "status": tenant.status,
        "plan_tier": tenant.plan_tier,
        "feature_flags_json": tenant.feature_flags_json,
    }


@router.get("/tenants/{slug}/patients/public")
def list_public_patients_by_slug(slug: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """SEO-friendly path-based patient selector endpoint."""
    clean_slug = slug.strip().lower()
    tenant = db.query(Tenant).filter(Tenant.slug == clean_slug).first()
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Clinic tenant '{clean_slug}' not found.")
    if str(tenant.status).upper() == "SUSPENDED":
        raise HTTPException(status_code=403, detail="Tenant account is suspended")
    patients = (
        db.query(Patient)
        .filter(Patient.tenant_id == tenant.id)
        .order_by(Patient.id.asc())
        .all()
    )
    return {
        "tenant_slug": tenant.slug,
        "patients": [
            {
                "id": p.id,
                "patient_code": p.patient_code,
                "name": p.name,
                "phone": p.phone,
            }
            for p in patients
        ],
    }


@router.get("/patients/public")
def list_public_patients(
    tenant: Tenant = Depends(enforce_tenant_active),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Minimal tenant-scoped patient selector info for WhatsApp Simulator."""
    patients = (
        db.query(Patient)
        .filter(Patient.tenant_id == tenant.id)
        .order_by(Patient.id.asc())
        .all()
    )
    return {
        "tenant_slug": tenant.slug,
        "patients": [
            {
                "id": p.id,
                "patient_code": p.patient_code,
                "name": p.name,
                "phone": p.phone,
            }
            for p in patients
        ],
    }


@router.get("/chat/history/{patient_id}")
def get_chat_history(
    patient_id: int,
    tenant: Tenant = Depends(enforce_tenant_active),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return persistent WhatsApp / Simulator messages for the active tenant."""
    patient = (
        db.query(Patient)
        .filter(Patient.id == patient_id, Patient.tenant_id == tenant.id)
        .first()
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found for this clinic.")
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.patient_id == patient_id, ChatMessage.tenant_id == tenant.id)
        .order_by(ChatMessage.id.asc())
        .all()
    )
    return {
        "patient_id": patient_id,
        "patient_name": patient.name,
        "messages": [
            {
                "id": f"msg_{r.id}",
                "sender": r.sender,
                "channel": r.channel,
                "text": r.text,
                "quickReplies": r.quick_replies or [],
                "dossierUrl": r.dossier_url,
                "redFlag": r.red_flag,
                "attachmentLabel": r.attachment_label,
                "templateName": r.template_name,
                "templateParams": r.template_params_json or [],
                "deliveryStatus": r.delivery_status or "DELIVERED",
                "route": r.route,
                "metadata": r.metadata_json or {},
                "timestamp": r.created_at.strftime("%I:%M %p") if r.created_at else "",
            }
            for r in rows
        ],
    }


@router.post("/chat")
def chat_endpoint(
    req: ChatRequest,
    tenant: Tenant = Depends(enforce_tenant_active),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Run one conversational turn through CarePilot LangGraph with tenant isolation & AI quota check."""
    enforce_feature_flag(tenant, "enable_whatsapp_bot")
    consume_ai_quota(db, tenant, "chat_turn")

    patient = _resolve_or_create_patient(db, tenant, req.sender_phone, req.patient_id, req.patient_name)
    thread_id = req.thread_id or f"sim_{tenant.slug}_{patient.id}"

    persist_chat_message(
        db,
        tenant_id=tenant.id,
        patient_id=patient.id,
        thread_id=thread_id,
        sender="patient",
        channel="web_sim",
        text=req.text,
        attachment_label=req.sample_doc_name,
        delivery_status="RECEIVED",
        metadata_json={"dpdp_consent": bool(req.dpdp_consent or patient.dpdp_consent)},
    )

    attachment_extracted = None
    attachment_name = None
    if req.sample_doc_name:
        enforce_feature_flag(tenant, "enable_ocr_vision")
        docs_map = ensure_sample_docs()
        sample_path = docs_map.get(req.sample_doc_name)
        if not sample_path:
            raise HTTPException(status_code=404, detail="Sample document not found.")
        ok, err_msg = check_dpdp_consent(req.dpdp_consent or patient.dpdp_consent)
        if not ok:
            persist_chat_message(
                db,
                tenant_id=tenant.id,
                patient_id=patient.id,
                thread_id=thread_id,
                sender="bot",
                channel="web_sim",
                text=err_msg,
                quick_replies=["I Consent (DPDP Act)"],
                route="dpdp_gate",
                delivery_status="DELIVERED",
            )
            return {
                "patient_id": patient.id,
                "thread_id": thread_id,
                "route": "dpdp_gate",
                "reply_text": err_msg,
                "quick_replies": ["I Consent (DPDP Act)"],
                "red_flag_detected": False,
            }
        attachment_name = req.sample_doc_name
        attachment_extracted = extract_document_payload(sample_path.read_bytes(), attachment_name, "application/pdf")

    if req.dpdp_consent and not patient.dpdp_consent:
        patient.dpdp_consent = True
        patient.dpdp_consent_at = datetime.now(timezone.utc)
        db.commit()

    result = run_carepilot_turn(
        {
            "thread_id": thread_id,
            "tenant_id": tenant.id,
            "tenant_slug": tenant.slug,
            "patient_id": patient.id,
            "sender_phone": patient.phone,
            "channel": "web_sim",
            "user_text": req.text,
            "dpdp_consent": bool(req.dpdp_consent or patient.dpdp_consent),
            "attachment_name": attachment_name,
            "attachment_extracted": attachment_extracted,
        },
        thread_id=thread_id,
    )

    reply_text = result.get("reply_text", "")
    quick_replies = result.get("quick_replies", [])
    dossier_url = result.get("dossier_url")
    red_flag = bool(result.get("red_flag_detected"))

    persist_chat_message(
        db,
        tenant_id=tenant.id,
        patient_id=patient.id,
        thread_id=thread_id,
        sender="bot",
        channel="web_sim",
        text=reply_text,
        quick_replies=quick_replies,
        dossier_url=dossier_url,
        red_flag=red_flag,
        route=result.get("route"),
        delivery_status="DELIVERED",
        metadata_json={
            "claim_id": result.get("claim_id"),
            "appointment_id": result.get("appointment_id"),
            "escalation_id": result.get("escalation_id"),
            "hitl_status": result.get("hitl_status"),
        },
    )

    db.refresh(patient)
    return {
        "tenant_slug": tenant.slug,
        "patient_id": patient.id,
        "patient_name": patient.name,
        "thread_id": thread_id,
        "route": result.get("route"),
        "red_flag_detected": red_flag,
        "reply_text": reply_text,
        "quick_replies": quick_replies,
        "claim_id": result.get("claim_id"),
        "dossier_url": dossier_url,
        "escalation_id": result.get("escalation_id"),
        "appointment_id": result.get("appointment_id"),
        "hitl_status": result.get("hitl_status"),
    }


@router.post("/chat/upload")
async def chat_upload_endpoint(
    file: UploadFile = File(...),
    patient_id: Optional[int] = Form(None),
    sender_phone: str = Form("+919811009999"),
    dpdp_consent: bool = Form(False),
    text: str = Form("Please audit my uploaded prescription / insurance policy."),
    thread_id: Optional[str] = Form(None),
    tenant: Tenant = Depends(enforce_tenant_active),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Upload a real PDF or image prescription/policy (enforces tenant flags, quota & DPDP consent)."""
    enforce_feature_flag(tenant, "enable_whatsapp_bot")
    enforce_feature_flag(tenant, "enable_ocr_vision")
    consume_ai_quota(db, tenant, "chat_upload_ocr")

    patient = _resolve_or_create_patient(db, tenant, sender_phone, patient_id, None)
    tid = thread_id or f"sim_{tenant.slug}_{patient.id}"

    persist_chat_message(
        db,
        tenant_id=tenant.id,
        patient_id=patient.id,
        thread_id=tid,
        sender="patient",
        channel="web_sim",
        text=text,
        attachment_label=file.filename,
        delivery_status="RECEIVED",
    )

    ok, err_msg = check_dpdp_consent(dpdp_consent or patient.dpdp_consent)
    if not ok:
        persist_chat_message(
            db,
            tenant_id=tenant.id,
            patient_id=patient.id,
            thread_id=tid,
            sender="bot",
            channel="web_sim",
            text=err_msg,
            quick_replies=["I Consent (DPDP Act)"],
            route="dpdp_gate",
            delivery_status="DELIVERED",
        )
        return {
            "patient_id": patient.id,
            "thread_id": tid,
            "route": "dpdp_gate",
            "reply_text": err_msg,
            "quick_replies": ["I Consent (DPDP Act)"],
            "red_flag_detected": False,
        }

    file_bytes = await file.read()
    extracted = extract_document_payload(file_bytes, file.filename or "upload.pdf", file.content_type or "application/pdf")

    result = run_carepilot_turn(
        {
            "thread_id": tid,
            "tenant_id": tenant.id,
            "tenant_slug": tenant.slug,
            "patient_id": patient.id,
            "sender_phone": patient.phone,
            "channel": "web_sim",
            "user_text": text,
            "dpdp_consent": True,
            "attachment_name": file.filename,
            "attachment_extracted": extracted,
        },
        thread_id=tid,
    )

    reply_text = result.get("reply_text", "")
    quick_replies = result.get("quick_replies", [])
    dossier_url = result.get("dossier_url")
    red_flag = bool(result.get("red_flag_detected"))

    persist_chat_message(
        db,
        tenant_id=tenant.id,
        patient_id=patient.id,
        thread_id=tid,
        sender="bot",
        channel="web_sim",
        text=reply_text,
        quick_replies=quick_replies,
        dossier_url=dossier_url,
        red_flag=red_flag,
        route=result.get("route"),
        delivery_status="DELIVERED",
        metadata_json={"claim_id": result.get("claim_id"), "attachment": file.filename},
    )

    return {
        "tenant_slug": tenant.slug,
        "patient_id": patient.id,
        "patient_name": patient.name,
        "thread_id": tid,
        "route": result.get("route"),
        "red_flag_detected": red_flag,
        "reply_text": reply_text,
        "quick_replies": quick_replies,
        "claim_id": result.get("claim_id"),
        "dossier_url": dossier_url,
        "extracted": extracted,
    }


@router.get("/sample-docs/{filename}")
def download_sample_doc(filename: str):
    """Download one of the 2 synthetic sample PDFs."""
    docs_map = ensure_sample_docs()
    path = docs_map.get(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Sample document not found.")
    return FileResponse(path, media_type="application/pdf", filename=filename)
