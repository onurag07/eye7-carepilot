"""Staff Command Center Dashboard APIs: KPIs, Branches, Appointments, Claims, Lifecycle, Escalations."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Appointment, Branch, Claim, Escalation, Patient
from app.rules.insurance_rules import evaluate_sla_status

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


class EscalationActionRequest(BaseModel):
    assigned_doctor: str = "Dr. Rahil Chaudhary (On-Call MD)"
    status: str = "ACKNOWLEDGED"  # ACKNOWLEDGED | RESOLVED


@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return all live KPIs and 4-tab Staff Command Center data."""
    branches = db.query(Branch).order_by(Branch.id).all()
    appointments = db.query(Appointment).order_by(Appointment.id.desc()).all()
    claims = db.query(Claim).order_by(Claim.id.desc()).all()
    patients = db.query(Patient).order_by(Patient.id).all()
    escalations = db.query(Escalation).order_by(Escalation.id.desc()).all()

    open_escalations = [e for e in escalations if e.status == "OPEN"]
    pending_tpa = [c for c in claims if c.status == "AWAITING_TPA_APPROVAL"]

    return {
        "kpis": {
            "avg_response_time": "<3s vs 12h Web Form",
            "active_appointments": len(appointments),
            "pending_tpa_reviews": len(pending_tpa),
            "clinical_alerts": len(open_escalations),
        },
        "branches": [
            {
                "id": b.id,
                "code": b.code,
                "name": b.name,
                "city_zone": b.city_zone,
                "is_flagship": b.is_flagship,
                "timings": b.timings,
                "open_days": b.open_days,
                "closed_days": b.closed_days,
                "specialties": b.specialties,
            }
            for b in branches
        ],
        "appointments": [
            {
                "id": a.id,
                "patient_id": a.patient_id,
                "patient_name": a.patient.name if a.patient else "N/A",
                "patient_code": a.patient.patient_code if a.patient else "",
                "branch_id": a.branch_id,
                "branch_code": a.branch.code if a.branch else "",
                "branch_name": a.branch.name if a.branch else "",
                "branch_timings": a.branch.timings if a.branch else "",
                "doctor_name": a.doctor.name if a.doctor else "Senior Consultant",
                "procedure": a.procedure,
                "scheduled_day": a.scheduled_day,
                "scheduled_slot": a.scheduled_slot,
                "status": a.status,
                "pre_op_instructions": a.pre_op_instructions,
            }
            for a in appointments
        ],
        "claims": [
            {
                "id": c.id,
                "claim_ref": c.claim_ref,
                "patient_id": c.patient_id,
                "patient_name": c.patient.name if c.patient else "N/A",
                "patient_code": c.patient.patient_code if c.patient else "",
                "procedure_type": c.procedure_type,
                "claim_mode": c.claim_mode,
                "insurer_name": c.insurer_name,
                "policy_number_masked": c.policy_number_masked,
                "lens_tier": c.lens_tier,
                "estimated_total_cost_inr": c.estimated_total_cost_inr,
                "estimated_insurer_share_inr": c.estimated_insurer_share_inr,
                "estimated_patient_oop_inr": c.estimated_patient_oop_inr,
                "eligible": c.eligible,
                "eligibility_summary": c.eligibility_summary,
                "readiness_score_pct": c.readiness_score_pct,
                "status": c.status,
                "tpa_notes": c.tpa_notes,
                "sla": evaluate_sla_status(c.sla_deadline, c.sla_type),
                "dossier_url": f"/api/claims/{c.id}/dossier.pdf",
                "documents": [
                    {
                        "id": d.id,
                        "doc_type": d.doc_type,
                        "status": d.status,
                        "extracted_summary": d.extracted_summary,
                    }
                    for d in c.documents
                ],
            }
            for c in claims
        ],
        "patients": [
            {
                "id": p.id,
                "patient_code": p.patient_code,
                "name": p.name,
                "phone": p.phone,
                "age": p.age,
                "preferred_language": p.preferred_language,
                "dpdp_consent": p.dpdp_consent,
                "current_stage": p.current_stage,
                "clinical_summary": p.clinical_summary,
                "status_events": [
                    {
                        "id": ev.id,
                        "stage": ev.stage,
                        "title": ev.title,
                        "detail": ev.detail,
                        "actor": ev.actor,
                        "created_at": ev.created_at.isoformat() if ev.created_at else "",
                    }
                    for ev in p.status_events
                ],
            }
            for p in patients
        ],
        "escalations": [
            {
                "id": e.id,
                "patient_id": e.patient_id,
                "patient_name": e.patient.name if e.patient else "N/A",
                "patient_code": e.patient.patient_code if e.patient else "",
                "branch_name": e.branch.name if e.branch else "Eye7 Emergency",
                "severity": e.severity,
                "symptoms": e.symptoms,
                "triage_summary": e.triage_summary,
                "assigned_doctor": e.assigned_doctor,
                "status": e.status,
                "created_at": e.created_at.isoformat() if e.created_at else "",
            }
            for e in escalations
        ],
    }


@router.post("/escalations/{escalation_id}/resolve")
def resolve_escalation(
    escalation_id: int,
    req: EscalationActionRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Acknowledge & assign an On-Call Ophthalmologist to a clinical red-flag escalation."""
    esc = db.query(Escalation).filter(Escalation.id == escalation_id).first()
    if not esc:
        raise HTTPException(status_code=404, detail="Escalation not found.")
    esc.assigned_doctor = req.assigned_doctor
    esc.status = req.status
    db.commit()
    return {"id": esc.id, "status": esc.status, "assigned_doctor": esc.assigned_doctor}
