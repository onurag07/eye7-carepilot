"""TPA HITL Verification, Insurer Portal Autofill Forwarding, Settlement & Real-Time WhatsApp Push."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.chat import persist_chat_message
from app.db.database import get_db
from app.db.models import Claim, StatusEvent
from app.graph.workflow import resume_carepilot_hitl
from app.services.insurer_autofill import (
    INSURER_PORTAL_DIRECTORY,
    generate_insurer_autofill_payload,
    resolve_portal_code,
)
from app.services.pdf_dossier import generate_claim_dossier_pdf
from app.services.whatsapp_service import send_whatsapp_cloud_message

router = APIRouter(prefix="/api/claims", tags=["claims"])


class HitlDecisionRequest(BaseModel):
    decision: str  # FORWARD_TO_INSURER | PRE_AUTH_APPROVED | CLAIM_SETTLED | APPROVED | REJECTED
    insurer_portal: Optional[str] = None
    tpa_notes: str = ""


def _build_claim_autofill(claim: Claim, portal_code: str) -> Dict[str, Any]:
    patient = claim.patient
    branch_name = claim.branch.name if claim.branch else "Eye7 Chaudhary Eye Centre — Lajpat Nagar"
    present_docs = [d.doc_type for d in claim.documents if d.status == "PRESENT"]
    missing_docs = [d.doc_type for d in claim.documents if d.status != "PRESENT"]
    return generate_insurer_autofill_payload(
        portal_code=portal_code,
        claim_ref=claim.claim_ref,
        patient_name=patient.name if patient else "Synthetic Patient",
        patient_code=patient.patient_code if patient else "EYE7-PT",
        patient_age=patient.age if patient else 35,
        branch_name=branch_name,
        procedure_type=claim.procedure_type,
        lens_tier=claim.lens_tier or "Standard Eye7 Package",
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


@router.post("/{claim_id}/hitl")
async def submit_hitl_decision(
    claim_id: int,
    req: HitlDecisionRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    HITL TPA Decision & Insurer Portal Autofill Forwarding:
    - FORWARD_TO_INSURER / APPROVED: Autofills target insurer portal packet, forwards claim, pushes live WhatsApp update.
    - PRE_AUTH_APPROVED: Marks insurer pre-auth approved, pushes live WhatsApp update.
    - CLAIM_SETTLED: Marks claim settled (Stage 7/7), pushes live WhatsApp update.
    - REJECTED: Holds claim for missing docs, notifies patient on WhatsApp.
    """
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")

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

    if raw_dec in ("FORWARD_TO_INSURER", "APPROVED"):
        claim.status = "FORWARDED_TO_INSURER"
        claim.forwarded_at = now
        new_stage = "Insurance Pre-Auth / Self-Pay"
        event_title = f"HITL Forwarded Autofill Packet -> {portal_meta['portal_name']}"
        wa_msg = (
            f"**Real-Time Claim Update ({claim.claim_ref}):**\n"
            f"Hamare Eye7 TPA Coordinator ne aapki details verify karke **auto-filled claim packet** seedha **{portal_meta['portal_name']}** "
            f"(ROHINI ID: {portal_meta['rohini_hospital_id']}) par forward kar diya hai.\n"
            f"• **Claimed Insurer Share:** ₹{claim.estimated_insurer_share_inr:,}\n"
            f"• **Status:** Forwarded to Insurer ({portal_meta['settlement_sla']})\n"
            "Jaise hi insurance company se approval aayega, aapko yahin WhatsApp par real-time update milega!"
        )
    elif raw_dec == "PRE_AUTH_APPROVED":
        claim.status = "PRE_AUTH_APPROVED"
        new_stage = "Surgery Scheduled"
        event_title = f"Insurer Pre-Auth Approved ({claim.claim_ref})"
        wa_msg = (
            f"**Good News! Pre-Auth Approved ({claim.claim_ref})**\n"
            f"**{portal_meta['portal_name']}** ne aapka cashless/reimbursement pre-auth approve kar diya hai!\n"
            f"• **Approved Insurer Share:** ₹{claim.estimated_insurer_share_inr:,}\n"
            f"• **Estimated Patient Copay/OOP:** ₹{claim.estimated_patient_oop_inr:,}\n"
            "Aapki Eye7 surgery schedule confirm ho chuki hai (Stage 4/7: Surgery Scheduled)."
        )
    elif raw_dec == "CLAIM_SETTLED":
        claim.status = "CLAIM_SETTLED"
        claim.settled_at = now
        new_stage = "Reimbursement Settled"
        event_title = f"Claim Settled ({claim.claim_ref})"
        wa_msg = (
            f"**Claim Settled! ({claim.claim_ref})**\n"
            f"**{portal_meta['portal_name']}** dwara aapka claim **SETTLE** ho gaya hai (₹{claim.estimated_insurer_share_inr:,}).\n"
            "• **Lifecycle Status (Stage 7/7):** Reimbursement Settled.\n"
            "Eye7 Eye Hospitals par bharosa karne ke liye dhanyavaad!"
        )
    else:
        claim.status = "REJECTED"
        new_stage = claim.patient.current_stage if claim.patient else "Insurance Pre-Auth / Self-Pay"
        event_title = f"TPA Hold / Missing Docs ({claim.claim_ref})"
        missing = [d.doc_type for d in claim.documents if d.status != "PRESENT"]
        wa_msg = (
            f"**Action Needed on Claim ({claim.claim_ref}):**\n"
            f"Eye7 TPA Coordinator ne aapka claim hold kiya hai.\n"
            f"• **Notes:** {req.tpa_notes or 'Missing mandatory documents'}\n"
            + (f"• **Missing Docs:** {', '.join(missing)}\n" if missing else "")
            + "Kripya missing document yahin WhatsApp par upload karein taaki hum turant insurer ko forward kar sakein."
        )

    if req.tpa_notes:
        claim.tpa_notes = req.tpa_notes

    if claim.patient:
        claim.patient.current_stage = new_stage
        db.add(
            StatusEvent(
                patient_id=claim.patient_id,
                stage=new_stage,
                title=event_title,
                detail=req.tpa_notes or wa_msg.split("\n")[1],
                actor="Eye7 TPA Coordinator (HITL)",
            )
        )

    db.commit()

    # Push Real-Time WhatsApp status update to DB chat thread + Meta Cloud API
    if claim.patient:
        tid = claim.thread_id or f"sim_{claim.patient_id}"
        persist_chat_message(
            db,
            patient_id=claim.patient_id,
            thread_id=tid,
            sender="staff_push",
            channel="whatsapp_push",
            text=wa_msg,
            quick_replies=["Download Claim Dossier PDF", "View My 7-Stage Status"],
            dossier_url=f"/api/claims/{claim.id}/dossier.pdf",
        )
        await send_whatsapp_cloud_message(claim.patient.phone, wa_msg)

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
def download_claim_dossier_pdf(claim_id: int, db: Session = Depends(get_db)) -> Response:
    """Generate and return the ReportLab Claim Readiness & Reimbursement Packet PDF."""
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")

    patient = claim.patient
    branch_name = claim.branch.name if claim.branch else "Eye7 Chaudhary Eye Centre — Lajpat Nagar"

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
            "patient_code": patient.patient_code if patient else "EYE7-PT",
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
