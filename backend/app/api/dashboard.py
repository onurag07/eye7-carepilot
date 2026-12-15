"""Tenant-Scoped Staff Command Center Dashboard APIs (Protected by Staff Auth + Active Tenant)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.chat import persist_chat_message
from app.api.deps import enforce_tenant_active
from app.api.whatsapp_templates import render_active_template
from app.db.database import get_db
from app.db.models import Appointment, Branch, Claim, Escalation, Patient, StaffUser, Tenant
from app.rules.insurance_rules import evaluate_sla_status
from app.services.auth import create_dossier_access_token, get_current_staff
from app.services.insurer_autofill import (
    INSURER_PORTAL_DIRECTORY,
    generate_insurer_autofill_payload,
    resolve_portal_code,
)
from app.services.webhook_dispatcher import dispatch_hms_webhook
from app.services.whatsapp_service import send_whatsapp_cloud_message, send_whatsapp_template_message

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


class EscalationActionRequest(BaseModel):
    assigned_doctor: str = "Dr. Rahil Chaudhary (On-Call MD)"
    status: str = "ACKNOWLEDGED"


def _ensure_autofill_dict(c: Claim) -> Dict[str, Any]:
    if c.autofill_payload:
        return c.autofill_payload
    portal_code = c.insurer_portal_code or resolve_portal_code(c.insurer_name)
    present_docs = [d.doc_type for d in c.documents if d.status == "PRESENT"]
    missing_docs = [d.doc_type for d in c.documents if d.status != "PRESENT"]
    return generate_insurer_autofill_payload(
        portal_code=portal_code,
        claim_ref=c.claim_ref,
        patient_name=c.patient.name if c.patient else "Patient",
        patient_code=c.patient.patient_code if c.patient else "PT",
        patient_age=c.patient.age if c.patient else 35,
        branch_name=c.branch.name if c.branch else "Main Clinic Centre",
        procedure_type=c.procedure_type,
        lens_tier=c.lens_tier or "Standard Package",
        insurer_name=c.insurer_name,
        policy_number_masked=c.policy_number_masked,
        policy_inception_date=c.policy_inception_date or "N/A",
        estimated_total_cost_inr=c.estimated_total_cost_inr,
        estimated_insurer_share_inr=c.estimated_insurer_share_inr,
        estimated_patient_oop_inr=c.estimated_patient_oop_inr,
        spherical_eq_od=c.spherical_eq_od,
        spherical_eq_os=c.spherical_eq_os,
        present_docs=present_docs,
        missing_docs=missing_docs,
    )


@router.get("/summary")
def get_dashboard_summary(
    tenant: Tenant = Depends(enforce_tenant_active),
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return live KPIs and 4-tab Staff Command Center data strictly scoped to tenant."""
    if staff.tenant_id != tenant.id:
        raise HTTPException(status_code=403, detail="Staff token does not belong to this clinic tenant.")

    branches = db.query(Branch).filter(Branch.tenant_id == tenant.id).order_by(Branch.id).all()
    appointments = db.query(Appointment).filter(Appointment.tenant_id == tenant.id).order_by(Appointment.id.desc()).all()
    claims = db.query(Claim).filter(Claim.tenant_id == tenant.id).order_by(Claim.id.desc()).all()
    patients = db.query(Patient).filter(Patient.tenant_id == tenant.id).order_by(Patient.id).all()
    escalations = db.query(Escalation).filter(Escalation.tenant_id == tenant.id).order_by(Escalation.id.desc()).all()

    open_escalations = [e for e in escalations if e.status == "OPEN"]
    pending_tpa = [c for c in claims if c.status in ("AWAITING_TPA_APPROVAL", "FORWARDED_TO_INSURER")]

    return {
        "tenant_slug": tenant.slug,
        "kpis": {
            "avg_response_time": "<3s vs 12h Web Form",
            "active_appointments": len(appointments),
            "pending_tpa_reviews": len(pending_tpa),
            "clinical_alerts": len(open_escalations),
        },
        "insurer_portals": [{"code": code, **meta} for code, meta in INSURER_PORTAL_DIRECTORY.items()],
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
                "insurer_portal_code": c.insurer_portal_code or resolve_portal_code(c.insurer_name),
                "autofill_payload": _ensure_autofill_dict(c),
                "sla": evaluate_sla_status(c.sla_deadline, c.sla_type),
                "dossier_url": f"/api/claims/{c.id}/dossier.pdf?access_token={create_dossier_access_token(c.id)}",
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
                "branch_name": e.branch.name if e.branch else f"{tenant.name} Emergency",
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
async def resolve_escalation(
    escalation_id: int,
    req: EscalationActionRequest,
    tenant: Tenant = Depends(enforce_tenant_active),
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Acknowledge & assign On-Call Ophthalmologist + push WhatsApp + dispatch HMS webhook."""
    if staff.tenant_id != tenant.id:
        raise HTTPException(status_code=403, detail="Cross-tenant access denied.")
    esc = (
        db.query(Escalation)
        .filter(Escalation.id == escalation_id, Escalation.tenant_id == tenant.id)
        .first()
    )
    if not esc:
        raise HTTPException(status_code=404, detail="Escalation not found.")
    esc.assigned_doctor = req.assigned_doctor
    esc.status = req.status
    db.commit()

    if esc.patient:
        fallback_msg = (
            f"**Live Emergency Update ({esc.patient.name}):**\n"
            f"{tenant.name} On-Call Ophthalmologist **{req.assigned_doctor}** ne aapka urgent alert accept kar liya hai aur aapse abhi connect kar rahe hain. "
            f"Emergency Helpline: **{tenant.helpline}**."
        )
        esc_params = [esc.patient.name, req.assigned_doctor, tenant.helpline]
        tmpl_name, rendered_msg, tmpl_btns = render_active_template(
            db, tenant.id, "CLINICAL_ESCALATION", esc_params, fallback_msg
        )
        final_msg = rendered_msg if tmpl_name else fallback_msg
        if tmpl_name:
            sent = await send_whatsapp_template_message(esc.patient.phone, tmpl_name, esc_params)
        else:
            sent = await send_whatsapp_cloud_message(esc.patient.phone, final_msg)
        persist_chat_message(
            db,
            tenant_id=tenant.id,
            patient_id=esc.patient_id,
            thread_id=f"sim_{tenant.slug}_{esc.patient_id}",
            sender="staff_push",
            channel="whatsapp_push",
            text=final_msg,
            quick_replies=tmpl_btns or [],
            red_flag=True,
            template_name=tmpl_name,
            template_params_json=esc_params if tmpl_name else [],
            delivery_status="SENT" if sent else "DELIVERED",
            route="clinical_red_flag",
            metadata_json={"escalation_id": esc.id, "assigned_doctor": req.assigned_doctor},
        )

    await dispatch_hms_webhook(
        db,
        tenant,
        "CLINICAL_ESCALATION_ACKNOWLEDGED",
        {"escalation_id": esc.id, "assigned_doctor": esc.assigned_doctor, "status": esc.status},
    )

    return {"id": esc.id, "status": esc.status, "assigned_doctor": esc.assigned_doctor}
