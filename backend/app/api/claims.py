"""TPA HITL Approval/Rejection & Claim Readiness PDF Dossier endpoints."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Claim, StatusEvent
from app.graph.workflow import resume_carepilot_hitl
from app.services.pdf_dossier import generate_claim_dossier_pdf

router = APIRouter(prefix="/api/claims", tags=["claims"])


class HitlDecisionRequest(BaseModel):
    decision: str  # APPROVED | REJECTED
    tpa_notes: str = ""


@router.post("/{claim_id}/hitl")
def submit_hitl_decision(
    claim_id: int,
    req: HitlDecisionRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Approve or Reject a TPA claim at the HITL gate and resume LangGraph thread if paused."""
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")

    decision = req.decision.upper().strip()
    if decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=400, detail="Decision must be APPROVED or REJECTED.")

    claim.status = decision
    if req.tpa_notes:
        claim.tpa_notes = req.tpa_notes

    if claim.patient:
        if decision == "APPROVED":
            claim.patient.current_stage = "Surgery Scheduled"
        db.add(
            StatusEvent(
                patient_id=claim.patient_id,
                stage=claim.patient.current_stage,
                title=f"TPA HITL {decision}: {claim.claim_ref}",
                detail=req.tpa_notes or f"Eye7 TPA Desk marked claim as {decision}.",
                actor="Eye7 TPA Coordinator (HITL)",
            )
        )

    db.commit()

    resumed = None
    if claim.thread_id:
        resumed = resume_carepilot_hitl(claim.thread_id, approved=(decision == "APPROVED"), notes=req.tpa_notes)

    return {
        "id": claim.id,
        "claim_ref": claim.claim_ref,
        "status": claim.status,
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
