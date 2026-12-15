"""Multi-Tenant Meta WhatsApp Cloud API webhook endpoints (GET verification + POST inbound)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.api.chat import persist_chat_message
from app.api.deps import consume_ai_quota, enforce_feature_flag, enforce_tenant_active
from app.config import get_settings
from app.db.database import get_db
from app.db.models import Patient, Tenant
from app.graph.workflow import run_carepilot_turn
from app.services.whatsapp_service import parse_meta_webhook_payload, send_whatsapp_cloud_message

router = APIRouter(prefix="/webhooks", tags=["whatsapp"])


@router.get("/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """Meta Cloud API webhook challenge verification."""
    settings = get_settings()
    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge or "", status_code=200)
    raise HTTPException(status_code=403, detail="Invalid WhatsApp verify token.")


@router.post("/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    tenant: Tenant = Depends(enforce_tenant_active),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Process inbound WhatsApp messages scoped by tenant with feature-flag & quota checks."""
    enforce_feature_flag(tenant, "enable_whatsapp_bot")
    payload = await request.json()
    messages = parse_meta_webhook_payload(payload)
    processed = []

    for msg in messages:
        consume_ai_quota(db, tenant, "whatsapp_webhook")
        patient = (
            db.query(Patient)
            .filter(Patient.phone == msg.sender_phone, Patient.tenant_id == tenant.id)
            .first()
        )
        if not patient:
            count = db.query(Patient).count() + 101
            prefix = tenant.slug.upper()[:4]
            patient = Patient(
                tenant_id=tenant.id,
                patient_code=f"{prefix}-WA-{count}",
                name=f"WhatsApp Patient {msg.sender_phone[-4:]}",
                phone=msg.sender_phone,
                preferred_language="hinglish",
                current_stage="Enquiry",
            )
            db.add(patient)
            db.commit()
            db.refresh(patient)

        tid = msg.thread_id or f"wa_{tenant.slug}_{patient.id}"
        persist_chat_message(
            db,
            tenant_id=tenant.id,
            patient_id=patient.id,
            thread_id=tid,
            sender="patient",
            channel="whatsapp_cloud",
            text=msg.text,
            attachment_label=msg.attachment_name,
            delivery_status="RECEIVED",
        )

        result = run_carepilot_turn(
            {
                "thread_id": tid,
                "tenant_id": tenant.id,
                "tenant_slug": tenant.slug,
                "patient_id": patient.id,
                "sender_phone": patient.phone,
                "channel": "whatsapp_cloud",
                "user_text": msg.text,
                "dpdp_consent": bool(patient.dpdp_consent),
            },
            thread_id=tid,
        )
        reply_text = result.get("reply_text", "")
        quick_replies = result.get("quick_replies", [])
        dossier_url = result.get("dossier_url")
        red_flag = bool(result.get("red_flag_detected"))

        dispatched = await send_whatsapp_cloud_message(msg.sender_phone, reply_text, quick_replies=quick_replies)
        persist_chat_message(
            db,
            tenant_id=tenant.id,
            patient_id=patient.id,
            thread_id=tid,
            sender="bot",
            channel="whatsapp_cloud",
            text=reply_text,
            quick_replies=quick_replies,
            dossier_url=dossier_url,
            red_flag=red_flag,
            route=result.get("route"),
            delivery_status="SENT" if dispatched else "DELIVERED",
            metadata_json={"dispatched_via_meta": dispatched},
        )
        processed.append(
            {
                "tenant_slug": tenant.slug,
                "phone": msg.sender_phone,
                "patient_id": patient.id,
                "route": result.get("route"),
                "dispatched_via_meta": dispatched,
                "reply_preview": reply_text[:140],
            }
        )

    return {"status": "ok", "processed_count": len(processed), "processed": processed}
