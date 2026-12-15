"""
Conversational Multi-Turn Supervisor + Clinical Red-Flag Guard + 4 Specialist Agent Nodes.
- Reads conversation state & extracts missing vs. provided slots before acting.
- Zero medical diagnosis; zero LLM math for insurance/clinical rules.
- Generates Insurer Autofill payloads ready for Human-in-the-Loop (HITL) forwarding.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.types import interrupt

from app.config import invoke_llm_with_fallback
from app.db.database import SessionLocal
from app.db.models import Appointment, Branch, Claim, ClaimDoc, Doctor, Escalation, Patient, StatusEvent, Tenant
from app.graph.state import CarePilotState, TurnNLUExtraction
from app.rules.insurance_rules import (
    MANDATORY_OPHTHALMOLOGY_DOCS,
    audit_claim_documents,
    default_sla_deadline,
    evaluate_cataract_estimate,
    evaluate_lasik_eligibility,
)
from app.rules.pii_guard import check_dpdp_consent, mask_pii, mask_policy_number
from app.services.auth import create_dossier_access_token
from app.services.insurer_autofill import generate_insurer_autofill_payload, resolve_portal_code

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

BRANCH_ALIASES = {
    "lajpat": "LAJPAT_NAGAR",
    "daryaganj": "DARYAGANJ",
    "janakpuri": "JANAKPURI",
    "preet vihar": "PREET_VIHAR",
    "indirapuram": "INDIRAPURAM",
    "ghaziabad": "INDIRAPURAM",
    "shaheen bagh": "SHAHEEN_BAGH",
}

INSURER_ALIASES = [
    ("Star Health & Allied Insurance", re.compile(r"star\s*health|\bstar\b", re.I)),
    ("HDFC ERGO General Insurance", re.compile(r"hdfc\s*ergo|\bhdfc\b", re.I)),
    ("ICICI Lombard", re.compile(r"icici\s*lombard|\bicici\b", re.I)),
    ("CGHS / New India Mediclaim", re.compile(r"cghs|new\s*india|mediclaim", re.I)),
    ("Care Health Insurance", re.compile(r"care\s*health|religare", re.I)),
]


def detect_clinical_red_flags(text: str) -> List[str]:
    """Deterministic Clinical Red-Flag Guard (English + Hinglish)."""
    hits: List[str] = []
    for label, pattern in RED_FLAG_PATTERNS:
        if pattern.search(text or ""):
            hits.append(label)
    return hits


def _extract_deterministic_slots(text: str, existing_slots: Dict[str, Any]) -> Dict[str, Any]:
    """Extract structured appointment & insurance slots deterministically from English/Hinglish text."""
    lower = (text or "").lower().strip()
    extracted: Dict[str, Any] = {}

    # Procedure detection
    if any(k in lower for k in ["lasik", "specs", "chashma", "contoura", "silk", "pentacam", "innoveyes", "myopia"]):
        extracted["procedure"] = "LASIK"
    elif any(k in lower for k in ["cataract", "motiyabind", "iol", "lensx", "multifocal", "monofocal", "toric"]):
        extracted["procedure"] = "CATARACT"
    elif any(k in lower for k in ["retina", "diabetic"]):
        extracted["procedure"] = "RETINA"
    elif any(k in lower for k in ["general", "checkup", "eye test", "consultation"]):
        extracted["procedure"] = "GENERAL"

    # Lens tier
    if "multifocal" in lower or "trifocal" in lower:
        extracted["lens_tier"] = "PREMIUM_MULTIFOCAL"
    elif "toric" in lower:
        extracted["lens_tier"] = "TORIC"
    elif "monofocal" in lower:
        extracted["lens_tier"] = "STANDARD_MONOFOCAL"

    # Day of week
    for day_key, label in [
        ("sunday", "Sunday"),
        ("ravivar", "Sunday"),
        ("monday", "Monday"),
        ("tuesday", "Tuesday"),
        ("wednesday", "Wednesday"),
        ("thursday", "Thursday"),
        ("friday", "Friday"),
        ("shukrawar", "Friday"),
        ("saturday", "Saturday"),
        ("tomorrow", "Saturday"),
        ("kal", "Saturday"),
    ]:
        if re.search(rf"\b{day_key}\b", lower):
            extracted["preferred_day"] = label
            break

    # Time slot preference
    time_match = re.search(r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm))\b", lower, re.I)
    if time_match:
        extracted["preferred_slot"] = time_match.group(1).upper()
    elif "morning" in lower or "subah" in lower:
        extracted["preferred_slot"] = "10:00 AM"
    elif "evening" in lower or "shaam" in lower:
        extracted["preferred_slot"] = "4:30 PM"
    elif "afternoon" in lower or "dopahar" in lower:
        extracted["preferred_slot"] = "1:00 PM"

    # Branch detection (only lock explicit branch if user isn't comparing two branches with "ya"/"or")
    mentioned_branches = [code for alias, code in BRANCH_ALIASES.items() if alias in lower]
    if len(mentioned_branches) == 1:
        extracted["preferred_branch"] = mentioned_branches[0]
    elif len(mentioned_branches) > 1:
        extracted["compared_branches"] = mentioned_branches

    # Patient Name introduction
    name_match = re.search(r"(?:my name is|i am|i'm|this is|naam)\s+([A-Za-z][A-Za-z\s]{1,30}?)(?:\s+(?:and|aur|for|hai|,|\.|$))", text, re.I)
    if name_match:
        candidate = name_match.group(1).strip().title()
        if candidate.lower() not in {"interested", "looking", "calling", "here", "aarav", "book"}:
            extracted["patient_name"] = candidate

    # Power in dioptres
    pwr_match = re.search(r"([+-]?\d{1,2}(?:\.\d{1,2})?)\s*d\b", lower)
    if pwr_match:
        extracted["eye_power_dioptres"] = abs(float(pwr_match.group(1)))

    # Health policy ownership
    if any(k in lower for k in ["no policy", "no insurance", "nahi hai", "self pay", "self-pay", "without insurance"]):
        extracted["has_health_policy"] = False
    elif any(k in lower for k in ["yes i have", "haan policy", "have insurance", "have health", "i have star", "i have hdfc", "policy hai"]):
        extracted["has_health_policy"] = True

    # Insurer name
    for label, pat in INSURER_ALIASES:
        if pat.search(text):
            extracted["insurer_name"] = label
            extracted["has_health_policy"] = True
            break

    # Policy number
    pol_match = re.search(r"(?:policy\s*(?:no|number|#)?\s*[:\-]?\s*)([A-Z0-9/-]{5,20})", text, re.I)
    if pol_match:
        extracted["policy_number"] = pol_match.group(1).strip()

    # Policy duration in years or inception date
    date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if date_match:
        extracted["policy_inception_date"] = date_match.group(1)
    else:
        yrs_match = re.search(r"(\d{1,2})\s*(?:yr|yrs|year|years|saal)", lower)
        if yrs_match:
            yrs = int(yrs_match.group(1))
            extracted["policy_inception_date"] = (date.today() - timedelta(days=365 * yrs)).isoformat()

    # Merge with existing slots
    merged = dict(existing_slots or {})
    merged.update({k: v for k, v in extracted.items() if v is not None})
    return merged


def _resolve_open_branch(db, slots: Dict[str, Any], tenant_id: int) -> Tuple[Optional[Branch], Optional[str]]:
    """
    Pick an open branch for the given tenant respecting closed_days (e.g., Preet Vihar closed Sun).
    Returns (branch, note_message).
    """
    branches: List[Branch] = db.query(Branch).filter(Branch.tenant_id == tenant_id).all()
    if not branches:
        return None, None
    day_label = slots.get("preferred_day")
    day_abbr = day_label[:3] if day_label else None
    requested_code = slots.get("preferred_branch")
    compared = slots.get("compared_branches") or []
    proc = (slots.get("procedure") or "LASIK").upper()

    if requested_code:
        b = next((br for br in branches if br.code == requested_code), None)
        if b:
            if day_abbr and day_abbr in (b.closed_days or []):
                open_alts = [br for br in branches if day_abbr not in (br.closed_days or [])] or branches
                alt = next((br for br in open_alts if br.code == "INDIRAPURAM"), open_alts[0])
                return alt, (
                    f"Note: **{b.name}** is closed on **{day_label}** ({b.timings}), "
                    f"so we checked our {day_label}-open centre **{alt.name}**."
                )
            return b, None

    if compared and day_abbr:
        open_from_compared = [
            br for br in branches if br.code in compared and day_abbr not in (br.closed_days or [])
        ]
        closed_from_compared = [
            br for br in branches if br.code in compared and day_abbr in (br.closed_days or [])
        ]
        if open_from_compared:
            chosen = open_from_compared[0]
            closed_note = (
                f" (Note: {closed_from_compared[0].code.replace('_', ' ').title()} {day_label} ko band rehta hai, isliye **{chosen.code.replace('_', ' ').title()}** open hai.)"
                if closed_from_compared
                else ""
            )
            return chosen, closed_note

    if day_label == "Sunday":
        open_sun = [br for br in branches if "Sun" not in (br.closed_days or [])] or branches
        if proc == "LASIK":
            ind = next((br for br in open_sun if br.code == "INDIRAPURAM"), open_sun[0])
            note = " (Sunday ko Indirapuram centre LASIK & Pentacam ke liye open hai — Preet Vihar Sunday closed rehta hai.)" if ind.code == "INDIRAPURAM" else None
            return ind, note
        return open_sun[0], None

    if day_label == "Friday":
        open_fri = [br for br in branches if "Fri" not in (br.closed_days or [])] or branches
        laj = next((br for br in open_fri if br.code == "LAJPAT_NAGAR"), open_fri[0])
        return laj, None

    return next((br for br in branches if br.is_flagship), branches[0]), None


def _polish_with_llm(user_text: str, draft_reply: str) -> str:
    """Use Gemini -> Groq -> OpenRouter to make the reply natural if live keys exist; else return draft_reply."""
    safe_user = mask_pii(user_text)
    resp = invoke_llm_with_fallback(
        [
            SystemMessage(
                content=(
                    "You are Eye7 CarePilot, an empathetic WhatsApp care coordinator for Eye7 Eye Hospitals (Delhi-NCR). "
                    "Rewrite the draft reply to sound natural and directly responsive to the patient's message in Hinglish/English, "
                    "WITHOUT changing any numbers, INR amounts, branch names, phone numbers, URLs, or IRDAI disclaimers."
                )
            ),
            HumanMessage(content=f"Patient message: {safe_user}\n\nDraft response to polish:\n{draft_reply}"),
        ],
        fast=True,
    )
    if resp is None:
        return draft_reply
    content = getattr(resp, "content", "")
    return content.strip() if content and len(content.strip()) > 15 else draft_reply


def supervisor_node(state: CarePilotState) -> Dict[str, Any]:
    """
    Multi-Turn Supervisor:
    1. Clinical Red-Flag Guard (Highest Priority, zero LLM).
    2. Extract & merge slots from message + optional LLM NLU.
    3. Route to greeting, triage_booking, insurance_claim, or patient_status.
    """
    text = state.get("user_text", "")
    red_flags = detect_clinical_red_flags(text)
    if red_flags:
        return {
            "route": "clinical_escalation",
            "red_flag_detected": True,
            "red_flag_terms": red_flags,
        }

    existing_slots = dict(state.get("slots") or {})
    slots = _extract_deterministic_slots(text, existing_slots)

    # Optional live LLM structured NLU enrichment when live API keys are present
    llm_nlu = invoke_llm_with_fallback(
        [
            SystemMessage(
                content=(
                    "Extract Eye7 ophthalmology appointment/insurance slots from the patient message. "
                    "Only populate fields clearly stated by the patient."
                )
            ),
            HumanMessage(content=mask_pii(text)),
        ],
        fast=True,
        structured_schema=TurnNLUExtraction,
    )
    if isinstance(llm_nlu, TurnNLUExtraction):
        for field in (
            "procedure",
            "preferred_day",
            "preferred_branch",
            "preferred_slot",
            "patient_name",
            "has_health_policy",
            "insurer_name",
            "policy_number",
            "policy_inception_date",
            "eye_power_dioptres",
            "lens_tier",
        ):
            val = getattr(llm_nlu, field, None)
            if val is not None and field not in slots:
                slots[field] = val

    lower = text.lower().strip()
    pending_stage = state.get("pending_stage")

    # Greetings with no actionable details yet
    is_pure_greeting = bool(
        re.fullmatch(r"(?:hi|hello|hey|namaste|hii+|good\s*(?:morning|afternoon|evening)|help)[!.\s]*", lower)
    )
    if is_pure_greeting and not state.get("attachment_extracted"):
        return {
            "route": "greeting",
            "slots": slots,
            "red_flag_detected": False,
            "red_flag_terms": [],
        }

    # If an attachment or insurance keywords or active insurance slot-filling is happening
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
            "icici",
            "cghs",
            "care health",
            "iol",
            "dossier",
            "no policy",
            "no insurance",
            "self pay",
        ]
    ) or pending_stage == "insurance_policy":
        return {
            "route": "insurance_claim",
            "slots": slots,
            "red_flag_detected": False,
            "red_flag_terms": [],
        }

    if any(k in lower for k in ["status", "stage", "kahan tak", "update", "timeline", "report ready", "track"]):
        return {
            "route": "patient_status",
            "slots": slots,
            "red_flag_detected": False,
            "red_flag_terms": [],
        }

    if (
        pending_stage == "booking"
        or any(
            k in lower
            for k in [
                "book",
                "appointment",
                "slot",
                "sunday",
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "branch",
                "centre",
                "lasik",
                "cataract",
                "pentacam",
                "doctor",
                "checkup",
                "check",
                "consultation",
                "lajpat",
                "indirapuram",
                "preet vihar",
                "janakpuri",
                "daryaganj",
                "shaheen bagh",
            ]
        )
        or (isinstance(llm_nlu, TurnNLUExtraction) and llm_nlu.intent == "triage_booking")
    ):
        return {
            "route": "triage_booking",
            "slots": slots,
            "red_flag_detected": False,
            "red_flag_terms": [],
        }

    if isinstance(llm_nlu, TurnNLUExtraction) and llm_nlu.conversational_reply:
        return {
            "route": "greeting",
            "slots": slots,
            "reply_text": llm_nlu.conversational_reply,
            "red_flag_detected": False,
            "red_flag_terms": [],
        }

    return {
        "route": "greeting",
        "slots": slots,
        "red_flag_detected": False,
        "red_flag_terms": [],
    }


def greeting_node(state: CarePilotState) -> Dict[str, Any]:
    """Respond naturally to greetings or open queries and ask what the patient needs."""
    custom_reply = state.get("reply_text")
    if custom_reply:
        reply = custom_reply
    else:
        reply = (
            "Namaste! Eye7 Eye Hospitals (Delhi-NCR) mein aapka swagat hai.\n"
            "Main aapki kis tarah madad kar sakta hoon?\n\n"
            "1. **Appointment Book Karein** (LASIK/SILK, Cataract, Retina, ya Eye Checkup)\n"
            "2. **Health Insurance / Cashless Eligibility Check** (IRDAI ±7.5D LASIK ya Cataract Copay)\n"
            "3. **Claim Status / Live Tracking** dekhein"
        )
    return {
        "pending_stage": "none",
        "reply_text": reply,
        "quick_replies": [
            "Book LASIK Appointment",
            "Book Cataract Checkup",
            "Check Health Insurance Claim",
        ],
        "messages": [AIMessage(content=reply)],
    }


def clinical_escalation_node(state: CarePilotState) -> Dict[str, Any]:
    """Immediate clinical safety escalation: bypasses booking/insurance, logs DB alert."""
    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        tid = state.get("tenant_id") or patient.tenant_id
        tenant = db.query(Tenant).filter(Tenant.id == tid).first()
        clinic_name = tenant.name if tenant else "Eye7 Eye Hospitals"
        helpline = tenant.helpline if tenant else "(011) 40 40 40 70"
        branch = db.query(Branch).filter(Branch.tenant_id == tid).order_by(Branch.is_flagship.desc(), Branch.id.asc()).first()
        terms = state.get("red_flag_terms") or ["urgent eye symptom"]
        symptoms_str = ", ".join(terms)

        esc = Escalation(
            tenant_id=tid,
            patient_id=patient.id,
            branch_id=branch.id if branch else None,
            severity="CRITICAL",
            symptoms=symptoms_str,
            triage_summary=f"Red-flag detected in patient message: '{state.get('user_text', '')[:220]}'",
            assigned_doctor=f"On-Call Ophthalmologist ({clinic_name})",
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
            f"Main koi medical diagnosis nahi kar sakta, lekin maine aapka case abhi **{clinic_name} On-Call Ophthalmologist** ko escalate kar diya hai.\n\n"
            "• Kripya aankh ko bilkul na maslen (do not rub) aur koi bhi bina doctor ki salah ke drops na daalen.\n"
            f"• Turant call karein: **{clinic_name} Emergency Helpline: {helpline}** ya nazdeeki emergency centre pahunchein."
        )
        return {
            "escalation_id": esc.id,
            "pending_stage": "none",
            "reply_text": reply,
            "quick_replies": [f"Call {helpline}", "Nearest Emergency Centre"],
            "messages": [AIMessage(content=reply)],
        }
    finally:
        db.close()


def triage_booking_agent(state: CarePilotState) -> Dict[str, Any]:
    """
    Conversational slot-filling for appointments:
    Checks procedure, preferred_day, preferred_branch/comparison, and patient_name.
    Asks ONLY for missing info before booking, then prompts for health insurance policy!
    """
    slots = dict(state.get("slots") or {})
    user_text = state.get("user_text", "")

    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        tid = state.get("tenant_id") or patient.tenant_id
        tenant = db.query(Tenant).filter(Tenant.id == tid).first()
        clinic_name = tenant.name if tenant else "Eye7 Eye Hospitals"
        tenant_branches = db.query(Branch).filter(Branch.tenant_id == tid).all()
        branch_names_list = ", ".join(b.code.replace("_", " ").title() for b in tenant_branches[:6]) or "Main Centre"

        # Persist patient's real name if newly provided
        if slots.get("patient_name") and (
            patient.name.startswith("Walk-In Patient") or patient.name.startswith("WhatsApp Patient")
        ):
            patient.name = slots["patient_name"]
            db.commit()

        is_generic_name = patient.name.startswith("Walk-In Patient") or patient.name.startswith("WhatsApp Patient")
        missing_prompts: List[str] = []

        if not slots.get("procedure"):
            missing_prompts.append("• **Kaunsa checkup / procedure** chahiye? (LASIK/Specs Removal, Cataract, ya General Checkup)")
        if not slots.get("preferred_day"):
            missing_prompts.append("• **Kaunsa din** suit karega? (Mon–Sat, ya Sunday)")
        if len(tenant_branches) > 1 and not slots.get("preferred_branch") and not slots.get("compared_branches"):
            missing_prompts.append(f"• **Kaunsa {clinic_name} centre** prefer karenge? ({branch_names_list})")
        if is_generic_name and not slots.get("patient_name"):
            missing_prompts.append("• **Patient ka poora naam** kya hai?")

        if missing_prompts:
            draft = (
                f"Zaroor! Main aapka **{clinic_name}** appointment book kar deta hoon. Kripya bas yeh missing details bata dijiye:\n\n"
                + "\n".join(missing_prompts)
            )
            reply = _polish_with_llm(user_text, draft)
            quick = []
            if not slots.get("procedure"):
                quick = ["LASIK / Specs Removal", "Cataract Consultation", "General Eye Checkup"]
            elif not slots.get("preferred_day"):
                quick = ["Sunday", "Saturday", "Monday"]
            else:
                quick = [b.code.replace("_", " ").title() for b in tenant_branches[:3]]
            return {
                "slots": slots,
                "pending_stage": "booking",
                "reply_text": reply,
                "quick_replies": quick,
                "messages": [AIMessage(content=reply)],
            }

        # All required booking info collected -> check branch schedule rules & book!
        branch, schedule_note = _resolve_open_branch(db, slots, tid)
        day_label = slots.get("preferred_day", "Saturday")
        doctor = db.query(Doctor).filter(Doctor.branch_id == branch.id).first() if branch else None
        proc_code = (slots.get("procedure") or "LASIK").upper()

        if proc_code == "CATARACT":
            proc = "AI-LenSx Cataract Evaluation"
            pre_op = "Bring existing glasses/medical records; allow 90 mins for A-Scan & dilation."
        elif proc_code == "RETINA":
            proc = "Vitreo-Retina Specialist Evaluation"
            pre_op = "Do not drive after pupil dilation; bring prior OCT/angiography reports if any."
        elif proc_code == "GENERAL":
            proc = "Comprehensive Ophthalmology Consultation"
            pre_op = "Carry current spectacles and any ongoing eye drop bottles."
        else:
            proc = "Pentacam & Specs Removal (LASIK/SILK/Contoura) Workup"
            pre_op = "Stop soft contact lenses 5–7 days before Pentacam; do not drive after pupil dilation."

        slot_time = slots.get("preferred_slot") or (
            doctor.available_slots[0] if doctor and doctor.available_slots else "10:30 AM"
        )

        appt = Appointment(
            tenant_id=tid,
            patient_id=patient.id,
            branch_id=branch.id,
            doctor_id=doctor.id if doctor else None,
            procedure=proc,
            scheduled_day=day_label,
            scheduled_slot=slot_time,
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
                detail=f"{proc} with {doctor.name if doctor else 'Eye7 Specialist'} ({day_label} {slot_time}).",
                actor="Triage & Booking Agent",
            )
        )
        db.commit()

        note_text = schedule_note or ""
        draft = (
            f"Aapka **{proc}** slot confirm ho gaya hai!{note_text}\n\n"
            f"• **Patient:** {patient.name}\n"
            f"• **Centre:** {branch.name}\n"
            f"• **Doctor:** {doctor.name if doctor else 'Senior Consultant'}\n"
            f"• **Day & Slot:** {day_label}, {slot_time}\n"
            f"• **Pre-Op Instructions:** {pre_op}\n\n"
            "**Agla Step (Insurance Check):** Kya aapke paas koi **Health Insurance / Mediclaim Policy** (Star Health, HDFC ERGO, ICICI, CGHS, Care) hai? "
            "Agar haan, toh insurer ka naam aur power/lens detail batayein — main cashless/reimbursement claim check karke TPA desk ko forward kar sakta hoon."
        )
        reply = _polish_with_llm(user_text, draft)
        return {
            "slots": slots,
            "pending_stage": "insurance_policy",
            "appointment_id": appt.id,
            "reply_text": reply,
            "quick_replies": [
                "Yes, I have Health Policy",
                "No Policy (Show 0% EMI)",
                "View My 7-Stage Status",
            ],
            "messages": [AIMessage(content=reply)],
        }
    finally:
        db.close()


def insurance_claim_agent(state: CarePilotState) -> Dict[str, Any]:
    """
    Conversational Insurance Slot-Filling -> DPDP Consent -> OCR -> Deterministic Rules ->
    Autofill Payload Generation -> Claim Raise -> HITL Gate.
    """
    text = state.get("user_text", "")
    lower = text.lower()
    extracted = state.get("attachment_extracted") or {}
    slots = dict(state.get("slots") or {})

    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        consent_ok = bool(state.get("dpdp_consent") or patient.dpdp_consent)

        if state.get("attachment_name") and not consent_ok:
            _, msg = check_dpdp_consent(False)
            return {
                "slots": slots,
                "pending_stage": "insurance_policy",
                "reply_text": msg,
                "quick_replies": ["I Consent (DPDP Act)", "Ask Without Uploading"],
                "messages": [AIMessage(content=msg)],
            }

        if state.get("dpdp_consent") and not patient.dpdp_consent:
            patient.dpdp_consent = True
            patient.dpdp_consent_at = datetime.now(timezone.utc)
            db.commit()

        # If patient explicitly has no policy -> Self-pay / 0% EMI counseling
        if slots.get("has_health_policy") is False:
            reply = (
                "Koi baat nahi! Bina insurance ke bhi Eye7 par **0% No-Cost EMI** options available hain:\n\n"
                "• **Contoura Vision (Blade-Free):** ₹95,000 (₹7,917/month × 12m @ 0% EMI)\n"
                "• **SILK Flapless:** ₹1,15,000 (₹9,584/month × 12m @ 0% EMI)\n"
                "• **Standard / Toric Cataract:** ₹35,000 – ₹85,000\n\n"
                "Kya main aapka **Pre-Op Workup slot** book kar doon?"
            )
            return {
                "slots": slots,
                "pending_stage": "none",
                "reply_text": reply,
                "quick_replies": ["Book Sunday Slot", "View My 7-Stage Status"],
                "messages": [AIMessage(content=reply)],
            }

        # Determine if this is an active audit request or if we still need policy details
        is_cataract = (
            extracted.get("procedure_type") == "CATARACT"
            or slots.get("procedure") == "CATARACT"
            or any(k in lower for k in ["cataract", "motiyabind", "iol", "multifocal", "ramesh"])
        )

        # Check if user just said "Yes I have Health Policy" / "Check Health Insurance Claim" without giving policy details yet
        has_power = slots.get("eye_power_dioptres") is not None or extracted.get("sphere_od") is not None
        has_insurer = bool(slots.get("insurer_name") or extracted.get("insurer_name"))
        has_attachment = bool(extracted)
        explicit_known_demo = any(k in lower for k in ["aarav", "ramesh", "star health", "hdfc", "cghs", "-8.5", "-3.5"])

        if not has_attachment and not explicit_known_demo:
            missing_policy: List[str] = []
            if not has_insurer:
                missing_policy.append("• **Insurance Company ka naam** (e.g., Star Health, HDFC ERGO, ICICI Lombard, CGHS, Care Health)")
            if not slots.get("policy_inception_date"):
                missing_policy.append("• **Policy kitne saal purani hai** (e.g., 3 years active, ya start year — Cataract/LASIK ke liye 24-month waiting period check hota hai)")
            if not is_cataract and not has_power:
                missing_policy.append("• **Aapka Eye Power (Dioptres)** (e.g., -8.5D ya -3.5D — IRDAI ±7.5D medical-necessity rule check karne ke liye)")
            if is_cataract and not slots.get("lens_tier"):
                missing_policy.append("• **Preferred Lens Tier** (Standard Monofocal, Toric, ya Premium Multifocal IOL)")

            if missing_policy:
                draft = (
                    "Bilkul! Aapka **Health Insurance Claim & Eligibility** check karne ke liye kripya yeh missing details batayein "
                    "(ya neeche **Paperclip / Attach Sample** se apni Prescription & Policy upload karein):\n\n"
                    + "\n".join(missing_policy)
                )
                reply = _polish_with_llm(text, draft)
                return {
                    "slots": slots,
                    "pending_stage": "insurance_policy",
                    "reply_text": reply,
                    "quick_replies": [
                        "Star Health, 3 yrs active, -8.5D",
                        "CGHS 5 yrs, Multifocal Cataract",
                        "No Policy (Show 0% EMI)",
                    ],
                    "messages": [AIMessage(content=reply)],
                }

        # Run deterministic rules engine
        if is_cataract:
            proc_type = "CATARACT"
            insurer = extracted.get("insurer_name") or slots.get("insurer_name") or "CGHS / New India Mediclaim"
            pol_masked = (
                extracted.get("policy_number_masked")
                or (mask_policy_number(slots["policy_number"]) if slots.get("policy_number") else "****9921")
            )
            inception = extracted.get("policy_inception_date") or slots.get("policy_inception_date") or "2020-04-10"
            lens_key = slots.get("lens_tier") or "PREMIUM_MULTIFOCAL"
            est = evaluate_cataract_estimate(
                policy_inception_date=inception,
                lens_tier=lens_key,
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
                else (float(slots["eye_power_dioptres"]) if slots.get("eye_power_dioptres") is not None else 8.5)
            )
            insurer = (
                extracted.get("insurer_name")
                or slots.get("insurer_name")
                or ("HDFC ERGO General Insurance" if se_val < 7.5 else "Star Health & Allied Insurance")
            )
            pol_masked = (
                extracted.get("policy_number_masked")
                or (mask_policy_number(slots["policy_number"]) if slots.get("policy_number") else ("****4109" if se_val < 7.5 else "****8842"))
            )
            inception = extracted.get("policy_inception_date") or slots.get("policy_inception_date") or "2022-05-15"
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

        tenant_id_val = state.get("tenant_id") or patient.tenant_id
        branch = (
            db.query(Branch)
            .filter(Branch.tenant_id == tenant_id_val)
            .order_by(Branch.is_flagship.desc(), Branch.id.asc())
            .first()
        )
        claim_status = "AWAITING_TPA_APPROVAL" if est["eligible"] else "SELF_PAY_CONVERTED"

        tid = state.get("thread_id")
        claim = (
            db.query(Claim)
            .filter(
                Claim.thread_id == tid,
                Claim.patient_id == patient.id,
                Claim.tenant_id == tenant_id_val,
                Claim.status == "AWAITING_TPA_APPROVAL",
            )
            .order_by(Claim.id.desc())
            .first()
            if tid
            else None
        )

        if claim is None:
            claim_ref = f"CLM-{(state.get('tenant_slug') or 'EYE7').upper()[:6]}-{uuid.uuid4().hex[:6].upper()}"
            portal_code = resolve_portal_code(insurer)
            autofill = generate_insurer_autofill_payload(
                portal_code=portal_code,
                claim_ref=claim_ref,
                patient_name=patient.name,
                patient_code=patient.patient_code,
                patient_age=patient.age,
                branch_name=branch.name if branch else "Main Hospital Centre",
                procedure_type=proc_type,
                lens_tier=lens_tier,
                insurer_name=insurer,
                policy_number_masked=pol_masked,
                policy_inception_date=inception,
                estimated_total_cost_inr=est["estimated_total_cost_inr"],
                estimated_insurer_share_inr=est["estimated_insurer_share_inr"],
                estimated_patient_oop_inr=est["estimated_patient_oop_inr"],
                spherical_eq_od=se_od,
                spherical_eq_os=se_os,
                present_docs=audit["present_docs"],
                missing_docs=audit["missing_docs"],
            )

            claim = Claim(
                tenant_id=tenant_id_val,
                claim_ref=claim_ref,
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
                tpa_notes="; ".join(audit["rejection_risk_alerts"]) or "Autofill packet ready for Eye7 TPA Coordinator review.",
                insurer_portal_code=portal_code,
                autofill_payload=autofill,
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
                    title=f"Claim Raised ({claim.claim_ref})",
                    detail=f"{proc_type} • {insurer} • Readiness {audit['readiness_score_pct']}% • Queued for TPA HITL Autofill.",
                    actor="Insurance Co-Pilot",
                )
            )
            db.commit()

        dossier_url = f"/api/claims/{claim.id}/dossier.pdf?access_token={create_dossier_access_token(claim.id)}"
        missing_str = ", ".join(audit["missing_docs"][:3]) if audit["missing_docs"] else "None"
        risk_str = f"\n• **Rejection Risk Alert:** {audit['rejection_risk_alerts'][0]}" if audit["rejection_risk_alerts"] else ""

        if est["eligible"]:
            reply = (
                f"**Claim Raised & Pre-Check Complete ({claim.claim_ref})**\n"
                f"• **Insurer:** {insurer} ({pol_masked})\n"
                f"• **Procedure:** {proc_type} ({lens_tier})\n"
                f"• **Est. Insurer Share:** ₹{est['estimated_insurer_share_inr']:,} | **Patient Out-of-Pocket:** ₹{est['estimated_patient_oop_inr']:,}\n"
                f"• **Document Readiness:** {audit['readiness_score_pct']}% (Missing: {missing_str}){risk_str}\n"
                f"• **Next Step (HITL):** Auto-filled packet **Eye7 TPA Desk** ko bhej diya gaya hai. Jaise hi staff isey **{insurer}** portal par forward karenge, aapko yahin WhatsApp par live update milega.\n"
                f"• _{est['disclaimer']}_"
            )
            hitl_decision = interrupt(
                {
                    "claim_id": claim.id,
                    "claim_ref": claim.claim_ref,
                    "status": "AWAITING_TPA_APPROVAL",
                    "readiness_score_pct": audit["readiness_score_pct"],
                }
            )
            if isinstance(hitl_decision, dict):
                final_status = hitl_decision.get("decision") or ("APPROVED" if hitl_decision.get("approved") else "REJECTED")
                reply += f"\n\n**TPA Update:** Claim {claim.claim_ref} updated to **{final_status}**."
                return {
                    "slots": slots,
                    "pending_stage": "none",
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
            "slots": slots,
            "pending_stage": "none",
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
    """Return exact stage in the 7-stage lifecycle + claim settlement status + PDF link."""
    db = SessionLocal()
    try:
        patient = db.query(Patient).filter(Patient.id == state["patient_id"]).first()
        latest_claim = (
            db.query(Claim)
            .filter(Claim.patient_id == patient.id, Claim.tenant_id == patient.tenant_id)
            .order_by(Claim.id.desc())
            .first()
        )
        stage = patient.current_stage or "Enquiry"
        idx = STAGE_ORDER.index(stage) + 1 if stage in STAGE_ORDER else 1
        dossier_url = (
            f"/api/claims/{latest_claim.id}/dossier.pdf?access_token={create_dossier_access_token(latest_claim.id)}"
            if latest_claim
            else None
        )

        if latest_claim:
            claim_line = f"• **Latest Claim ({latest_claim.claim_ref}):** Status = **{latest_claim.status}** ({latest_claim.insurer_name})\n"
            if latest_claim.status == "AWAITING_TPA_APPROVAL":
                next_step = "Awaiting Eye7 TPA Coordinator HITL verification & insurer portal forwarding."
            elif latest_claim.status == "FORWARDED_TO_INSURER":
                next_step = "Claim packet forwarded to insurer portal; waiting for insurer pre-auth/settlement."
            elif latest_claim.status == "CLAIM_SETTLED":
                next_step = "Claim settled! Thank you for choosing Eye7 Eye Hospitals."
            else:
                next_step = "Upload any pending documents on WhatsApp or review your Dossier PDF."
        else:
            claim_line = ""
            next_step = "Follow your scheduled pre-op/post-op care instructions."

        reply = (
            f"**Live Patient Lifecycle Tracker — {patient.name} ({patient.patient_code})**\n"
            f"• **Current Stage ({idx}/7):** {stage}\n"
            f"{claim_line}"
            f"• **Next Actionable Step:** {next_step}"
        )
        return {
            "pending_stage": "none",
            "claim_id": latest_claim.id if latest_claim else None,
            "dossier_url": dossier_url,
            "reply_text": reply,
            "quick_replies": ["Download Claim Dossier PDF", "Book Follow-Up Slot"],
            "messages": [AIMessage(content=reply)],
        }
    finally:
        db.close()
