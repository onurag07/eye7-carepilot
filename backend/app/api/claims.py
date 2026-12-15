"""Tenant-Scoped TPA HITL Verification, Doc Toggle, Insurer Autofill, Webhook & PDF Dossier."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.chat import persist_chat_message
from app.api.whatsapp_templates import render_active_template
from app.db.database import get_db
from app.db.models import Claim, ClaimDoc, StaffUser, StatusEvent, Tenant
from app.graph.workflow import resume_carepilot_hitl
from app.rules.insurance_rules import audit_claim_documents
from app.services.auth import (
    create_dossier_access_token,
    get_current_staff,
    verify_dossier_access_token,
    verify_signed_token,
)
from app.services.insurer_autofill import (
    INSURER_PORTAL_DIRECTORY,
    generate_insurer_autofill_payload,
    resolve_portal_code,
)
from app.services.pdf_dossier import generate_claim_dossier_pdf
from app.services.webhook_dispatcher import dispatch_hms_webhook
from app.services.whatsapp_service import send_whatsapp_cloud_message, send_whatsapp_template_message

router = APIRouter(prefix="/api/claims", tags=["claims"])
optional_bearer = HTTPBearer(auto_error=False)


class HitlDecisionRequest(BaseModel):
    decision: str  # FORWARD_TO_INSURER | PRE_AUTH_APPROVED | CLAIM_SETTLED | APPROVED | REJECTED
    insurer_portal: Optional[str] = None
    tpa_notes: str = ""


def _build_claim_autofill(claim: Claim, portal_code: str) -> Dict[str, Any]:
    patient = claim.patient
    branch_name = claim.branch.name if claim.branch else "Main Hospital Centre"
    present_docs = [d.doc_type for d in claim.documents if d.status == "PRESENT"]
    missing_docs = [d.doc_type for d in claim.documents if d.status != "PRESENT"]
    return generate_insurer_autofill_payload(
        portal_code=portal_code,
        claim_ref=claim.claim_ref,
        patient_name=patient.name if patient else "Synthetic Patient",
        patient_code=patient.patient_code if patient else "PT",
        patient_age=patient.age if patient else 35,
        branch_name=branch_name,
        procedure_type=claim.procedure_type,
        lens_tier=claim.lens_tier or "Standard Package",
        insurer_name=claim.insurer_name,
        policy_number_masked=claim.policy_number_masked,
        policy_inception_date=claim.policy_inception_date or "N/A",
        estimated_total_cost_inr=claim.estimated_total_cost_inr,
        estimated_insurer_share_inr=claim.estimated_insurer_share_inr,
        estimated_patient_oop_inr=claim.estimated_patient_oop_inr,
        spherical_eq_od=claim.spherical_eq_od,
        spherical_eq_os=claim.spherical_eq_os,
        present_docs=present_docs,
        missing_docs=missing_docs,
    )


@router.post("/{claim_id}/docs/{doc_id}/toggle")
async def toggle_claim_document(
    claim_id: int,
    doc_id: int,
    db: Session = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> Dict[str, Any]:
    """Allow authenticated TPA staff to mark a missing doc as received (PRESENT) or MISSING."""
    claim = db.query(Claim).filter(Claim.id == claim_id, Claim.tenant_id == staff.tenant_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    doc = db.query(ClaimDoc).filter(ClaimDoc.id == doc_id, ClaimDoc.claim_id == claim_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Claim document not found.")

    tenant = db.query(Tenant).filter(Tenant.id == claim.tenant_id).first()
    now = datetime.now(timezone.utc)
    if doc.status == "PRESENT":
        doc.status = "MISSING"
        doc.extracted_summary = "Marked missing by TPA staff"
        doc.uploaded_at = None
    else:
        doc.status = "PRESENT"
        doc.extracted_summary = f"Verified by {staff.full_name}"
        doc.uploaded_at = now

    db.flush()
    present_docs = [d.doc_type for d in claim.documents if d.status == "PRESENT"]
    audit = audit_claim_documents(claim.procedure_type, present_docs)
    claim.readiness_score_pct = audit["readiness_score_pct"]
    claim.tpa_notes = "; ".join(audit["rejection_risk_alerts"]) or "All mandatory documents verified — ready to forward."
    portal_code = claim.insurer_portal_code or resolve_portal_code(claim.insurer_name)
    claim.autofill_payload = _build_claim_autofill(claim, portal_code)

    if claim.patient:
        db.add(
            StatusEvent(
                patient_id=claim.patient_id,
                stage=claim.patient.current_stage,
                title=f"Doc Updated ({claim.claim_ref}): {doc.doc_type}",
                detail=f"Marked {doc.status} by {staff.full_name}. Readiness: {claim.readiness_score_pct}%.",
                actor=f"{staff.full_name} ({staff.role})",
            )
        )
    db.commit()

    if claim.patient and doc.status == "PRESENT":
        clinic_label = tenant.name if tenant else "CarePilot"
        fallback_doc_msg = (
            f"**Document Verified ({claim.claim_ref}):**\n"
            f"{clinic_label} TPA Desk ne aapka **{doc.doc_type}** verify kar liya hai. "
            f"Ab aapki claim readiness **{claim.readiness_score_pct}%** hai!"
        )
        doc_params = [claim.claim_ref, doc.doc_type, str(claim.readiness_score_pct)]
        tmpl_name, wa_msg, tmpl_btns = render_active_template(
            db, claim.tenant_id, "CLAIM_DOC_VERIFIED", doc_params, fallback_doc_msg
        )
        persist_chat_message(
            db,
            tenant_id=claim.tenant_id,
            patient_id=claim.patient_id,
            thread_id=claim.thread_id or f"sim_{tenant.slug if tenant else 'eye7'}_{claim.patient_id}",
            sender="staff_push",
            channel="whatsapp_push",
            text=wa_msg,
            quick_replies=tmpl_btns or [],
            dossier_url=f"/api/claims/{claim.id}/dossier.pdf?access_token={create_dossier_access_token(claim.id)}",
            template_name=tmpl_name,
            template_params_json=doc_params if tmpl_name else [],
            delivery_status="DELIVERED",
            route="claim_doc_verified",
            metadata_json={"claim_ref": claim.claim_ref, "doc_type": doc.doc_type},
        )

    return {
        "claim_id": claim.id,
        "doc_id": doc.id,
        "doc_status": doc.status,
        "readiness_score_pct": claim.readiness_score_pct,
        "tpa_notes": claim.tpa_notes,
    }


@router.post("/{claim_id}/hitl")
async def submit_hitl_decision(
    claim_id: int,
    req: HitlDecisionRequest,
    db: Session = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> Dict[str, Any]:
    """Authenticated HITL TPA Decision, Insurer Portal Autofill Forwarding & HMS Webhook Dispatch."""
    claim = db.query(Claim).filter(Claim.id == claim_id, Claim.tenant_id == staff.tenant_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")

    tenant = db.query(Tenant).filter(Tenant.id == claim.tenant_id).first()
    if tenant and str(tenant.status).upper() == "SUSPENDED":
        raise HTTPException(status_code=403, detail="Tenant account is suspended")

    raw_dec = req.decision.upper().strip()
    allowed = {"FORWARD_TO_INSURER", "PRE_AUTH_APPROVED", "CLAIM_SETTLED", "APPROVED", "REJECTED"}
    if raw_dec not in allowed:
        raise HTTPException(status_code=400, detail=f"Decision must be one of {sorted(allowed)}.")

    now = datetime.now(timezone.utc)
    portal_code = req.insurer_portal or claim.insurer_portal_code or resolve_portal_code(claim.insurer_name)
    portal_meta = INSURER_PORTAL_DIRECTORY.get(portal_code, INSURER_PORTAL_DIRECTORY["STAR_HEALTH"])
    autofill = _build_claim_autofill(claim, portal_code)
    claim.insurer_portal_code = portal_code
    claim.autofill_payload = autofill
    clinic_label = tenant.name if tenant else "Eye7"

    if raw_dec in ("FORWARD_TO_INSURER", "APPROVED"):
        claim.status = "FORWARDED_TO_INSURER"
        claim.forwarded_at = now
        new_stage = "Insurance Pre-Auth / Self-Pay"
        event_title = f"HITL Forwarded Autofill Packet -> {portal_meta['portal_name']}"
        trigger_event = "CLAIM_FORWARDED_TO_INSURER"
        tmpl_params = [
            claim.claim_ref,
            clinic_label,
            portal_meta["portal_name"],
            portal_meta["rohini_hospital_id"],
            f"{claim.estimated_insurer_share_inr:,}",
        ]
        wa_msg = (
            f"**Real-Time Claim Update ({claim.claim_ref}):**\n"
            f"Hamare {clinic_label} TPA Coordinator ({staff.full_name}) ne aapki details verify karke **auto-filled claim packet** seedha **{portal_meta['portal_name']}** "
            f"(ROHINI ID: {portal_meta['rohini_hospital_id']}) par forward kar diya hai.\n"
            f"• **Claimed Insurer Share:** ₹{claim.estimated_insurer_share_inr:,}\n"
            f"• **Status:** Forwarded to Insurer ({portal_meta['settlement_sla']})\n"
            "Jaise hi insurance company se approval aayega, aapko yahin WhatsApp par live update milega!"
        )
    elif raw_dec == "PRE_AUTH_APPROVED":
        claim.status = "PRE_AUTH_APPROVED"
        new_stage = "Surgery Scheduled"
        event_title = f"Insurer Pre-Auth Approved ({claim.claim_ref})"
        trigger_event = "CLAIM_PRE_AUTH_APPROVED"
        tmpl_params = [
            claim.patient.name if claim.patient else "Patient",
            claim.claim_ref,
            portal_meta["portal_name"],
            f"{claim.estimated_insurer_share_inr:,}",
            f"{claim.estimated_patient_oop_inr:,}",
        ]
        wa_msg = (
            f"**Good News! Pre-Auth Approved ({claim.claim_ref})**\n"
            f"**{portal_meta['portal_name']}** ne aapka cashless/reimbursement pre-auth approve kar diya hai!\n"
            f"• **Approved Insurer Share:** ₹{claim.estimated_insurer_share_inr:,}\n"
            f"• **Estimated Patient Copay/OOP:** ₹{claim.estimated_patient_oop_inr:,}\n"
            "Aapki surgery schedule confirm ho chuki hai (Stage 4/7: Surgery Scheduled)."
        )
    elif raw_dec == "CLAIM_SETTLED":
        claim.status = "CLAIM_SETTLED"
        claim.settled_at = now
        new_stage = "Reimbursement Settled"
        event_title = f"Claim Settled ({claim.claim_ref})"
        trigger_event = "CLAIM_SETTLED"
        tmpl_params = [
            claim.claim_ref,
            claim.procedure_type,
            portal_meta["portal_name"],
            f"{claim.estimated_insurer_share_inr:,}",
        ]
        wa_msg = (
            f"**Claim Settled! ({claim.claim_ref})**\n"
            f"**{portal_meta['portal_name']}** dwara aapka claim **SETTLE** ho gaya hai (₹{claim.estimated_insurer_share_inr:,}).\n"
            "• **Lifecycle Status (Stage 7/7):** Reimbursement Settled.\n"
            f"{clinic_label} par bharosa karne ke liye dhanyavaad!"
        )
    else:
        claim.status = "REJECTED"
        new_stage = claim.patient.current_stage if claim.patient else "Insurance Pre-Auth / Self-Pay"
        event_title = f"TPA Hold / Missing Docs ({claim.claim_ref})"
        missing = [d.doc_type for d in claim.documents if d.status != "PRESENT"]
        trigger_event = "DOCS_MISSING_ALERT"
        tmpl_params = [
            claim.claim_ref,
            claim.procedure_type,
            str(claim.readiness_score_pct),
            ", ".join(missing) if missing else (req.tpa_notes or "Mandatory document"),
        ]
        wa_msg = (
            f"**Action Needed on Claim ({claim.claim_ref}):**\n"
            f"{clinic_label} TPA Coordinator ne aapka claim hold kiya hai.\n"
            f"• **Notes:** {req.tpa_notes or 'Missing mandatory documents'}\n"
            + (f"• **Missing Docs:** {', '.join(missing)}\n" if missing else "")
            + "Kripya missing document yahin WhatsApp par upload karein taaki hum turant insurer ko forward kar sakein."
        )

    tmpl_name, rendered_msg, tmpl_btns = render_active_template(
        db, claim.tenant_id, trigger_event, tmpl_params, wa_msg
    )
    final_wa_msg = rendered_msg if tmpl_name else wa_msg
    final_quick_replies = tmpl_btns if tmpl_btns else ["Download Claim Dossier PDF", "View My 7-Stage Status"]

    if req.tpa_notes:
        claim.tpa_notes = req.tpa_notes

    if claim.patient:
        claim.patient.current_stage = new_stage
        db.add(
            StatusEvent(
                patient_id=claim.patient_id,
                stage=new_stage,
                title=event_title,
                detail=req.tpa_notes or final_wa_msg.split("\n")[0],
                actor=f"{staff.full_name} ({staff.role})",
            )
        )

    db.commit()

    if claim.patient:
        tid = claim.thread_id or f"sim_{tenant.slug if tenant else 'eye7'}_{claim.patient_id}"
        signed_dossier = f"/api/claims/{claim.id}/dossier.pdf?access_token={create_dossier_access_token(claim.id)}"
        if tmpl_name:
            sent = await send_whatsapp_template_message(claim.patient.phone, tmpl_name, tmpl_params)
        else:
            sent = await send_whatsapp_cloud_message(claim.patient.phone, final_wa_msg)
        persist_chat_message(
            db,
            tenant_id=claim.tenant_id,
            patient_id=claim.patient_id,
            thread_id=tid,
            sender="staff_push",
            channel="whatsapp_push",
            text=final_wa_msg,
            quick_replies=final_quick_replies,
            dossier_url=signed_dossier,
            template_name=tmpl_name,
            template_params_json=tmpl_params if tmpl_name else [],
            delivery_status="SENT" if sent else "DELIVERED",
            route=trigger_event.lower(),
            metadata_json={"claim_ref": claim.claim_ref, "decision": raw_dec, "portal_code": portal_code},
        )

    if tenant:
        await dispatch_hms_webhook(
            db,
            tenant,
            f"CLAIM_{claim.status}",
            {
                "claim_ref": claim.claim_ref,
                "status": claim.status,
                "portal_code": portal_code,
                "insurer_share_inr": claim.estimated_insurer_share_inr,
            },
        )

    resumed = None
    if claim.thread_id:
        resumed = resume_carepilot_hitl(
            claim.thread_id,
            approved=(raw_dec != "REJECTED"),
            notes=req.tpa_notes,
            decision=claim.status,
        )

    return {
        "id": claim.id,
        "claim_ref": claim.claim_ref,
        "status": claim.status,
        "insurer_portal_code": claim.insurer_portal_code,
        "autofill_payload": claim.autofill_payload,
        "tpa_notes": claim.tpa_notes,
        "workflow_resumed": resumed,
    }


@router.get("/{claim_id}/dossier.pdf")
def download_claim_dossier_pdf(
    claim_id: int,
    access_token: Optional[str] = Query(None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_bearer),
    db: Session = Depends(get_db),
) -> Response:
    """
    Generate and return the ReportLab Claim Readiness & Reimbursement Packet PDF.
    Requires authenticated Staff Bearer token OR claim-scoped signed access_token.
    """
    authorized = False
    staff_tenant_id: Optional[int] = None
    if credentials and credentials.credentials:
        staff_payload = verify_signed_token(credentials.credentials)
        if staff_payload and staff_payload.get("scope") == "staff":
            authorized = True
            staff_tenant_id = staff_payload.get("tenant_id")
    if not authorized and access_token and verify_dossier_access_token(access_token, claim_id):
        authorized = True

    if not authorized:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to download Claim Dossier PDF.",
        )

    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if staff_tenant_id is not None and claim.tenant_id != staff_tenant_id:
        raise HTTPException(status_code=403, detail="Cross-tenant PDF access denied.")

    patient = claim.patient
    branch_name = claim.branch.name if claim.branch else "Main Hospital Centre"

    pdf_bytes = generate_claim_dossier_pdf(
        claim_data={
            "claim_ref": claim.claim_ref,
            "procedure_type": claim.procedure_type,
            "claim_mode": claim.claim_mode,
            "insurer_name": claim.insurer_name,
            "policy_number_masked": claim.policy_number_masked,
            "lens_tier": claim.lens_tier,
            "estimated_total_cost_inr": claim.estimated_total_cost_inr,
            "estimated_insurer_share_inr": claim.estimated_insurer_share_inr,
            "estimated_patient_oop_inr": claim.estimated_patient_oop_inr,
            "eligible": claim.eligible,
            "eligibility_summary": claim.eligibility_summary,
            "readiness_score_pct": claim.readiness_score_pct,
            "status": claim.status,
        },
        patient_data={
            "name": patient.name if patient else "Synthetic Patient",
            "patient_code": patient.patient_code if patient else "PT",
            "dpdp_consent_at": patient.dpdp_consent_at.strftime("%d %b %Y %H:%M UTC") if patient and patient.dpdp_consent_at else "Verified",
        },
        branch_name=branch_name,
        documents=[
            {
                "doc_type": d.doc_type,
                "status": d.status,
                "extracted_summary": d.extracted_summary,
            }
            for d in claim.documents
        ],
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{claim.claim_ref}_dossier.pdf"'},
    )
