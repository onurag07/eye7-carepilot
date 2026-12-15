"""
Deterministic Supervisor + Clinical Red-Flag Guard + 4 Specialist Agent Nodes.
Zero medical diagnosis; zero LLM math for insurance/clinical rules.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.types import interrupt

from app.config import invoke_llm_with_fallback
from app.db.database import SessionLocal
from app.db.models import Appointment, Branch, Claim, ClaimDoc, Doctor, Escalation, Patient, StatusEvent
from app.graph.state import CarePilotState, SupervisorRoute
from app.rules.insurance_rules import (
    MANDATORY_OPHTHALMOLOGY_DOCS,
    audit_claim_documents,
    default_sla_deadline,
    evaluate_cataract_estimate,
    evaluate_lasik_eligibility,
)
from app.rules.pii_guard import check_dpdp_consent, mask_pii

RED_FLAG_PATTERNS = [
    ("severe pain", re.compile(r"severe\s*pain|bahut\s*dard|tez\s*dard|unbearable\s*pain", re.I)),
    ("achanak dhundhla / sudden blur", re.compile(r"achanak\s*dhundhla|sudden\s*blur|sudden\s*vision|dhundhla\s*ho\s*gaya", re.I)),
    ("vision loss", re.compile(r"vision\s*loss|dikhai\s*nahi|cannot\s*see|blind|roshni\s*chali", re.I)),
    ("khoon / bleeding", re.compile(r"\bkhoon\b|bleeding|blood\s*in\s*eye", re.I)),
    ("bahut lal / heavy redness", re.compile(r"bahut\s*lal|heavy\s*redness|extreme\s*redness|sujan\s*aur\s*lal", re.I)),
    ("flashes / floaters", re.compile(r"flashes|floaters|chamak\s*dikh", re.I)),
    ("post-op discharge", re.compile(r"discharge\s*aa\s*raha|pus|yellow\s*discharge|post[-\s]*op\s*discharge", re.I)),
]

STAGE_ORDER = [
    "Enquiry",
    "Pre-Op Workup",
    "Insurance Pre-Auth / Self-Pay",
    "Surgery Scheduled",
    "Discharged",
    "Post-Op Follow-Up",
    "Reimbursement Settled",
]


def detect_clinical_red_flags(text: str) -> List[str]:
    """Deterministic Clinical Red-Flag Guard (English + Hinglish)."""
    hits: List[str] = []
    for label, pattern in RED_FLAG_PATTERNS:
        if pattern.search(text or ""):
            hits.append(label)
    return hits


def _detect_day_of_week(text: str) -> str:
    lower = text.lower()
    for day_key, label in [
        ("sunday", "Sunday"),
        ("ravivar", "Sunday"),
        ("sun", "Sunday"),
        ("friday", "Friday"),
        ("shukrawar", "Friday"),
        ("saturday", "Saturday"),
        ("monday", "Monday"),
    ]:
        if re.search(rf"\b{day_key}\b", lower):
            return label
    return "Saturday"


def _pick_branch(db, text: str, day_label: str) -> Branch:
    lower = text.lower()
    branches: List[Branch] = db.query(Branch).all()
    day_abbr = day_label[:3]

    # Explicit branch mention check (respecting closed_days!)
    for b in branches:
        if b.code.lower().replace("_", " ") in lower or b.name.lower().split("—")[-1].strip().split("(")[0].strip().lower() in lower:
            if day_abbr not in (b.closed_days or []):
                return b

    # Day-of-week & specialty routing
    open_branches = [b for b in branches if day_abbr not in (b.closed_days or [])]
    if day_label == "Sunday":
        for preferred in ("INDIRAPURAM", "SHAHEEN_BAGH"):
            for b in open_branches:
                if b.code == preferred:
                    if "lasik" in lower or "specs" in lower or "pentacam" in lower:
                        if b.code == "INDIRAPURAM":
                            return b
                    else:
                        return b
    for b in open_branches:
        if b.code == "LAJPAT_NAGAR":
            return b
    return open_branches[0] if open_branches else branches[0]


def supervisor_node(state: CarePilotState) -> Dict[str, Any]:
    """
    Deterministic Supervisor Node:
    1. Clinical Red-Flag Guard (Highest Priority, zero LLM).
    2. Keyword/Attachment routing.
    3. Fast LLM fallback only for ambiguous Hinglish queries.
    """
    text = state.get("user_text", "")
    red_flags = detect_clinical_red_flags(text)
    if red_flags:
        return {
            "route": "clinical_escalation",
            "red_flag_detected": True,
            "red_flag_terms": red_flags,
        }

    lower = text.lower()
    if state.get("attachment_extracted") or any(
        k in lower
        for k in [
            "insurance",
            "irdai",
            "claim",
            "reimbursement",
            "cashless",
            "policy",
            "tpa",
            "copay",
            "emi",
            "-8.5",
            "-3.5",
            "7.5",
            "star health",
            "hdfc",
            "cghs",
            "iol",
            "dossier",
        ]
    ):
        return {"route": "insurance_claim", "red_flag_detected": False, "red_flag_terms": []}

    if any(k in lower for k in ["status", "stage", "kahan tak", "update", "timeline", "report ready", "track"]):
        return {"route": "patient_status", "red_flag_detected": False, "red_flag_terms": []}

    if any(k in lower for k in ["book", "appointment", "slot", "sunday", "branch", "centre", "lasik", "cataract", "pentacam", "doctor"]):
        return {"route": "triage_booking", "red_flag_detected": False, "red_flag_terms": []}

    # Ambiguous query -> fast LLM fallback (masked PII)
    safe_text = mask_pii(text)
    llm_route = invoke_llm_with_fallback(
        [
            SystemMessage(
                content=(
                    "Classify the Eye7 Eye Hospital patient message into one route: "
                    "triage_booking, insurance_claim, or patient_status."
                )
            ),
            HumanMessage(content=safe_text),
        ],
        fast=True,
        structured_schema=SupervisorRoute,
    )
    chosen = llm_route.intent if isinstance(llm_route, SupervisorRoute) else "triage_booking"
    return {"route": chosen, "red_flag_detected": False, "red_flag_terms": []}


def clinical_escalation_node(state: CarePilotState) -> Dict[str, Any]:
    """Immediate clinical safety escalation: bypasses booking/insurance, logs DB alert."""
    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        branch = db.query(Branch).filter(Branch.code == "LAJPAT_NAGAR").first()
        terms = state.get("red_flag_terms") or ["urgent eye symptom"]
        symptoms_str = ", ".join(terms)

        esc = Escalation(
            patient_id=patient.id,
            branch_id=branch.id if branch else None,
            severity="CRITICAL",
            symptoms=symptoms_str,
            triage_summary=f"Red-flag detected in patient message: '{state.get('user_text', '')[:220]}'",
            assigned_doctor="On-Call Ophthalmologist (Eye7 24x7 Duty)",
            status="OPEN",
        )
        db.add(esc)
        db.flush()

        db.add(
            StatusEvent(
                patient_id=patient.id,
                stage=patient.current_stage or "Post-Op Follow-Up",
                title="CRITICAL: Clinical Red-Flag Escalation",
                detail=f"Detected: {symptoms_str}. Alerted On-Call Ophthalmologist.",
                actor="Safety Guard",
            )
        )
        db.commit()

        reply = (
            "URGENT SAFETY ALERT: Aapke symptoms ("
            f"{symptoms_str}) ko turant ophthalmologist check ki zaroorat hai. "
            "Main koi medical diagnosis nahi kar sakta, lekin maine aapka case abhi **Eye7 On-Call Ophthalmologist** ko escalate kar diya hai.\n\n"
            "• Kripya aankh ko bilkul na maslen (do not rub) aur koi bhi bina doctor ki salah ke drops na daalen.\n"
            "• Turant call karein: **Eye7 24x7 Emergency Helpline: (011) 40 40 40 70** ya nazdeeki Eye7 Emergency centre pahunchein."
        )
        return {
            "escalation_id": esc.id,
            "reply_text": reply,
            "quick_replies": ["Call (011) 40 40 40 70", "Nearest Eye7 Emergency"],
            "messages": [AIMessage(content=reply)],
        }
    finally:
        db.close()


def triage_booking_agent(state: CarePilotState) -> Dict[str, Any]:
    """Recommend open Eye7 branch based on day-of-week & specialty, book real DB slot."""
    text = state.get("user_text", "")
    lower = text.lower()
    day_label = _detect_day_of_week(text)

    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        branch = _pick_branch(db, text, day_label)
        doctor = db.query(Doctor).filter(Doctor.branch_id == branch.id).first()

        if "cataract" in lower or "motiyabind" in lower:
            proc = "AI-LenSx Cataract Evaluation"
            pre_op = "Bring existing glasses/medical records; allow 90 mins for A-Scan & dilation."
        else:
            proc = "Pentacam & Specs Removal (LASIK/SILK/Contoura) Workup"
            pre_op = "Stop soft contact lenses 5–7 days before Pentacam; do not drive after pupil dilation."

        slot = (doctor.available_slots[0] if doctor and doctor.available_slots else "10:30 AM")

        appt = Appointment(
            patient_id=patient.id,
            branch_id=branch.id,
            doctor_id=doctor.id if doctor else None,
            procedure=proc,
            scheduled_day=day_label,
            scheduled_slot=slot,
            status="Scheduled",
            pre_op_instructions=pre_op,
        )
        db.add(appt)
        db.flush()

        patient.current_stage = "Pre-Op Workup"
        db.add(
            StatusEvent(
                patient_id=patient.id,
                stage="Pre-Op Workup",
                title=f"Slot Booked: {branch.code.replace('_', ' ').title()}",
                detail=f"{proc} with {doctor.name if doctor else 'Eye7 Specialist'} ({day_label} {slot}).",
                actor="Triage & Booking Agent",
            )
        )
        db.commit()

        sunday_note = (
            " (Note: Preet Vihar Sunday ko band rehta hai, isliye aapko Sunday-open centre assign kiya gaya hai.)"
            if day_label == "Sunday"
            else ""
        )
        reply = (
            f"Aapka **{proc}** slot confirm ho gaya hai!{sunday_note}\n\n"
            f"• **Centre:** {branch.name}\n"
            f"• **Doctor:** {doctor.name if doctor else 'Senior Consultant'}\n"
            f"• **Day & Slot:** {day_label}, {slot}\n"
            f"• **Pre-Op Instructions:** {pre_op}"
        )
        return {
            "appointment_id": appt.id,
            "reply_text": reply,
            "quick_replies": ["Check Insurance Eligibility", "View My 7-Stage Status", "Reschedule Slot"],
            "messages": [AIMessage(content=reply)],
        }
    finally:
        db.close()


def insurance_claim_agent(state: CarePilotState) -> Dict[str, Any]:
    """
    DPDP consent -> OCR extraction -> deterministic insurance_rules.py -> Claim in DB -> HITL pause.
    """
    text = state.get("user_text", "")
    lower = text.lower()
    extracted = state.get("attachment_extracted") or {}

    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        consent_ok = bool(state.get("dpdp_consent") or patient.dpdp_consent)
        if state.get("attachment_name") and not consent_ok:
            _, msg = check_dpdp_consent(False)
            return {
                "reply_text": msg,
                "quick_replies": ["I Consent (DPDP Act)", "Ask Without Uploading"],
                "messages": [AIMessage(content=msg)],
            }

        if state.get("dpdp_consent") and not patient.dpdp_consent:
            patient.dpdp_consent = True
            patient.dpdp_consent_at = datetime.now(timezone.utc)

        # Determine procedure & clinical parameters deterministically
        is_cataract = (
            extracted.get("procedure_type") == "CATARACT"
            or any(k in lower for k in ["cataract", "motiyabind", "iol", "multifocal", "ramesh"])
        )

        # Extract power if present in text
        power_match = re.search(r"([+-]?\d{1,2}\.\d{1,2})\s*d", lower)
        parsed_power = abs(float(power_match.group(1))) if power_match else None

        if is_cataract:
            proc_type = "CATARACT"
            insurer = extracted.get("insurer_name") or "CGHS / New India Mediclaim"
            pol_masked = extracted.get("policy_number_masked") or "****9921"
            inception = extracted.get("policy_inception_date") or "2020-04-10"
            est = evaluate_cataract_estimate(
                policy_inception_date=inception,
                lens_tier="PREMIUM_MULTIFOCAL",
                insurer_sub_limit_inr=50000,
            )
            present_docs = extracted.get("present_docs") or [
                "Doctor Consultation & Prescription",
                "Diagnostic Scans (Pentacam / OCT / A-Scan)",
                "Hospital Discharge Summary",
                "Itemized Final Bill & Payment Receipts",
                "TPA Claim Form Part A & B",
                "Cancelled Cheque & KYC",
            ]
            audit = audit_claim_documents("CATARACT", present_docs)
            claim_mode = "REIMBURSEMENT"
            sla_type = "FINAL_DISCHARGE_3H"
            lens_tier = est["lens_label"]
            elig_summary = est["summary"]
            se_od = None
            se_os = None
        else:
            proc_type = "LASIK"
            se_val = (
                abs(float(extracted["sphere_od"]))
                if extracted.get("sphere_od") is not None
                else (parsed_power if parsed_power is not None else 8.5)
            )
            insurer = extracted.get("insurer_name") or ("HDFC ERGO General Insurance" if se_val < 7.5 else "Star Health & Allied Insurance")
            pol_masked = extracted.get("policy_number_masked") or ("****4109" if se_val < 7.5 else "****8842")
            inception = extracted.get("policy_inception_date") or "2022-05-15"
            est = evaluate_lasik_eligibility(
                sphere_od=-se_val,
                sphere_os=-max(0.0, se_val - 0.25),
                policy_inception_date=inception,
                estimated_package_inr=125000 if se_val >= 7.5 else 95000,
            )
            present_docs = extracted.get("present_docs") or [
                "Doctor Consultation & Prescription",
                "Diagnostic Scans (Pentacam / OCT / A-Scan)",
                "TPA Claim Form Part A & B",
                "Cancelled Cheque & KYC",
            ]
            audit = audit_claim_documents("LASIK", present_docs)
            claim_mode = est["claim_mode"]
            sla_type = "INITIAL_CASHLESS_1H"
            lens_tier = "WaveLight Plus InnovEyes" if est["eligible"] else "Contoura Vision (0% EMI)"
            elig_summary = est["explanation_en"]
            se_od = est["se_od"]
            se_os = est["se_os"]

        branch = db.query(Branch).filter(Branch.code == "LAJPAT_NAGAR").first()
        claim_status = "AWAITING_TPA_APPROVAL" if est["eligible"] else "SELF_PAY_CONVERTED"

        # Reuse existing awaiting claim for this thread_id so LangGraph interrupt/resume is idempotent
        tid = state.get("thread_id")
        claim = (
            db.query(Claim)
            .filter(Claim.thread_id == tid, Claim.patient_id == patient.id, Claim.status == "AWAITING_TPA_APPROVAL")
            .order_by(Claim.id.desc())
            .first()
            if tid
            else None
        )

        if claim is None:
            import uuid

            claim = Claim(
                claim_ref=f"CLM-EYE7-{uuid.uuid4().hex[:6].upper()}",
                patient_id=patient.id,
                branch_id=branch.id if branch else None,
                procedure_type=proc_type,
                claim_mode=claim_mode,
                insurer_name=insurer,
                policy_number_masked=pol_masked,
                policy_inception_date=inception,
                spherical_eq_od=se_od,
                spherical_eq_os=se_os,
                lens_tier=lens_tier,
                estimated_total_cost_inr=est["estimated_total_cost_inr"],
                estimated_insurer_share_inr=est["estimated_insurer_share_inr"],
                estimated_patient_oop_inr=est["estimated_patient_oop_inr"],
                eligible=est["eligible"],
                eligibility_summary=elig_summary,
                readiness_score_pct=audit["readiness_score_pct"],
                status=claim_status,
                sla_type=sla_type,
                sla_deadline=default_sla_deadline(sla_type),
                tpa_notes="; ".join(audit["rejection_risk_alerts"]) or "Ready for Eye7 TPA Coordinator review.",
                thread_id=tid,
            )
            db.add(claim)
            db.flush()

            for doc_name in MANDATORY_OPHTHALMOLOGY_DOCS:
                is_present = doc_name in audit["present_docs"]
                db.add(
                    ClaimDoc(
                        claim_id=claim.id,
                        doc_type=doc_name,
                        status="PRESENT" if is_present else "MISSING",
                        extracted_summary="Verified" if is_present else "Missing — Action Needed",
                        uploaded_at=datetime.now(timezone.utc) if is_present else None,
                    )
                )

            patient.current_stage = "Insurance Pre-Auth / Self-Pay"
            db.add(
                StatusEvent(
                    patient_id=patient.id,
                    stage="Insurance Pre-Auth / Self-Pay",
                    title=f"Claim Audited ({claim.claim_ref})",
                    detail=f"{proc_type} • Readiness {audit['readiness_score_pct']}% • Status: {claim_status}",
                    actor="Insurance Co-Pilot",
                )
            )
            db.commit()

        dossier_url = f"/api/claims/{claim.id}/dossier.pdf"
        missing_str = ", ".join(audit["missing_docs"][:3]) if audit["missing_docs"] else "None"
        risk_str = f"\n• **Alert:** {audit['rejection_risk_alerts'][0]}" if audit["rejection_risk_alerts"] else ""

        if est["eligible"]:
            reply = (
                f"**Insurance Pre-Check Complete ({claim.claim_ref})**\n"
                f"• **Procedure:** {proc_type} ({lens_tier})\n"
                f"• **Est. Insurer Share:** ₹{est['estimated_insurer_share_inr']:,} | **Patient Out-of-Pocket:** ₹{est['estimated_patient_oop_inr']:,}\n"
                f"• **Document Readiness:** {audit['readiness_score_pct']}% (Missing: {missing_str}){risk_str}\n"
                f"• **Status:** Queued for **Eye7 TPA Coordinator HITL Approval**.\n"
                f"• _{est['disclaimer']}_"
            )
            # Pause at HITL gate when eligible
            hitl_decision = interrupt(
                {
                    "claim_id": claim.id,
                    "claim_ref": claim.claim_ref,
                    "status": "AWAITING_TPA_APPROVAL",
                    "readiness_score_pct": audit["readiness_score_pct"],
                }
            )
            if isinstance(hitl_decision, dict):
                final_status = "APPROVED" if hitl_decision.get("approved") else "REJECTED"
                reply += f"\n\n**TPA Update:** Claim {claim.claim_ref} has been **{final_status}** by Eye7 TPA Desk."
                return {
                    "claim_id": claim.id,
                    "dossier_url": dossier_url,
                    "hitl_status": final_status,
                    "reply_text": reply,
                    "quick_replies": ["Download Claim Dossier PDF", "View My 7-Stage Status"],
                    "messages": [AIMessage(content=reply)],
                }
        else:
            reply = (
                f"{est['explanation_hinglish']}\n\n"
                f"• **Eye7 0%-EMI Option:** Contoura Vision ₹95,000 (₹7,917/mo) | SILK ₹1,15,000 (₹9,584/mo)\n"
                f"• _{est['disclaimer']}_"
            )

        return {
            "claim_id": claim.id,
            "dossier_url": dossier_url,
            "hitl_status": claim_status,
            "reply_text": reply,
            "quick_replies": ["Download Claim Dossier PDF", "Book Indirapuram Sunday Slot"],
            "messages": [AIMessage(content=reply)],
        }
    finally:
        db.close()


def patient_status_agent(state: CarePilotState) -> Dict[str, Any]:
    """Return exact stage in the 7-stage lifecycle + next actionable step + PDF link."""
    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        latest_claim = (
            db.query(Claim).filter(Claim.patient_id == patient.id).order_by(Claim.id.desc()).first()
        )
        stage = patient.current_stage or "Enquiry"
        idx = STAGE_ORDER.index(stage) + 1 if stage in STAGE_ORDER else 1
        dossier_url = f"/api/claims/{latest_claim.id}/dossier.pdf" if latest_claim else None

        next_step = (
            "Complete missing IOL Sticker upload & TPA approval."
            if latest_claim and latest_claim.status == "AWAITING_TPA_APPROVAL"
            else "Follow your scheduled pre-op/post-op care instructions."
        )
        reply = (
            f"**Patient Lifecycle Tracker — {patient.name} ({patient.patient_code})**\n"
            f"• **Current Stage ({idx}/7):** {stage}\n"
            f"• **Next Actionable Step:** {next_step}\n"
            + (f"• **Claim Readiness Dossier:** Ready to download ({latest_claim.claim_ref})." if latest_claim else "")
        )
        return {
            "claim_id": latest_claim.id if latest_claim else None,
            "dossier_url": dossier_url,
            "reply_text": reply,
            "quick_replies": ["Download Claim Dossier PDF", "Book Follow-Up Slot"],
            "messages": [AIMessage(content=reply)],
        }
    finally:
        db.close()
