"""Idempotent multi-tenant database seed:
- Super Admin from .env
- Tenant 1: eye7 (6 centres, 8 doctors, 4 synthetic patient journeys, 3 staff accounts)
- Tenant 2: vision-plus-noida (2 centres, 2 doctors, sample patient + claim, staff account)
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

import bcrypt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import (
    DEFAULT_FEATURE_FLAGS,
    DEFAULT_PRICING,
    AIUsageLog,
    Appointment,
    Branch,
    ChatMessage,
    Claim,
    ClaimDoc,
    Doctor,
    Patient,
    StaffUser,
    StatusEvent,
    SuperAdmin,
    SuperAdminAuditLog,
    Tenant,
    WebhookDelivery,
    WhatsAppTemplate,
)
from app.rules.insurance_rules import (
    MANDATORY_OPHTHALMOLOGY_DOCS,
    audit_claim_documents,
    evaluate_cataract_estimate,
    evaluate_lasik_eligibility,
)
from app.services.auth import hash_password

EYE7_SEED_API_KEY = "cp_live_eye7_pilot_key_2026"
VISIONPLUS_SEED_API_KEY = "cp_live_visionplus_trial_key_2026"


def sha256_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def seed_super_admin(db: Session) -> None:
    """Idempotently seed the initial Super Admin from .env."""
    settings = get_settings()
    email = settings.SUPER_ADMIN_EMAIL.strip().lower()
    if db.query(SuperAdmin).filter(SuperAdmin.email == email).first():
        return
    pw_hash = bcrypt.hashpw(settings.SUPER_ADMIN_PASSWORD.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    db.add(
        SuperAdmin(
            email=email,
            password_hash=pw_hash,
            full_name="CarePilot Platform Admin",
            is_active=True,
        )
    )
    db.commit()


def seed_staff_users(db: Session, eye7_tenant_id: int, vision_tenant_id: int) -> None:
    """Idempotently seed synthetic hospital/TPA staff accounts per tenant."""
    if db.query(StaffUser).count() > 0:
        return
    default_pw = hash_password("Eye7@2026")
    staff_rows = [
        StaffUser(
            tenant_id=eye7_tenant_id,
            email="tpa@eye7.in",
            full_name="Ananya Gupta",
            role="TPA_COORDINATOR",
            branch_code="LAJPAT_NAGAR",
            password_hash=default_pw,
        ),
        StaffUser(
            tenant_id=eye7_tenant_id,
            email="doctor@eye7.in",
            full_name="Dr. Rahil Chaudhary",
            role="ON_CALL_MD",
            branch_code="LAJPAT_NAGAR",
            password_hash=default_pw,
        ),
        StaffUser(
            tenant_id=eye7_tenant_id,
            email="admin@eye7.in",
            full_name="Vikram Malhotra",
            role="ADMIN",
            branch_code="ALL",
            password_hash=default_pw,
        ),
        StaffUser(
            tenant_id=vision_tenant_id,
            email="tpa@visionplus.in",
            full_name="Ritu Saxena",
            role="TPA_COORDINATOR",
            branch_code="SECTOR_18",
            password_hash=default_pw,
        ),
        StaffUser(
            tenant_id=vision_tenant_id,
            email="admin@visionplus.in",
            full_name="Dr. Siddharth Verma",
            role="ADMIN",
            branch_code="ALL",
            password_hash=default_pw,
        ),
    ]
    for s in staff_rows:
        db.add(s)
    db.commit()


DEFAULT_WHATSAPP_TEMPLATES = [
    {
        "name": "dpdp_consent_request",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "DPDP_CONSENT_GATE",
        "body_text": "Namaste {{1}}, under the DPDP Act 2023, {{2}} requests your consent to securely scan your uploaded prescription/policy for eligibility & TPA processing.",
        "variables_json": ["patient_name", "clinic_name"],
        "buttons_json": ["I Consent (DPDP Act)", "Ask Without Uploading"],
    },
    {
        "name": "appointment_confirmed",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "APPOINTMENT_BOOKED",
        "body_text": "Appointment Confirmed at {{1}}! Patient: {{2}} | Procedure: {{3}} | Centre: {{4}} | Doctor: {{5}} | Slot: {{6}}. Pre-Op: {{7}}",
        "variables_json": ["clinic_name", "patient_name", "procedure", "branch_name", "doctor_name", "slot", "pre_op_instructions"],
        "buttons_json": ["Yes, I have Health Policy", "No Policy (Show 0% EMI)", "View My 7-Stage Status"],
    },
    {
        "name": "missing_docs_reminder",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "DOCS_MISSING_ALERT",
        "body_text": "Action Needed for Claim {{1}} ({{2}}): Readiness is {{3}}%. Missing document(s): {{4}}. Please upload on WhatsApp to prevent TPA rejection.",
        "variables_json": ["claim_ref", "procedure", "readiness_pct", "missing_docs"],
        "buttons_json": ["Upload Document Now", "Download Claim Dossier PDF"],
    },
    {
        "name": "claim_forwarded_insurer",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "CLAIM_FORWARDED_TO_INSURER",
        "body_text": "Real-Time Claim Update ({{1}}): {{2}} TPA Coordinator verified & forwarded auto-filled claim packet to {{3}} (ROHINI: {{4}}). Est. Insurer Share: INR {{5}}.",
        "variables_json": ["claim_ref", "clinic_name", "portal_name", "rohini_id", "insurer_share"],
        "buttons_json": ["Download Claim Dossier PDF", "View My 7-Stage Status"],
    },
    {
        "name": "preauth_approved",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "CLAIM_PRE_AUTH_APPROVED",
        "body_text": "Good news {{1}}! Pre-Authorization for Claim {{2}} is APPROVED by {{3}}. Approved Share: INR {{4}} | Est. Copay/OOP: INR {{5}}.",
        "variables_json": ["patient_name", "claim_ref", "portal_name", "insurer_share", "patient_oop"],
        "buttons_json": ["Download Claim Dossier PDF", "View My 7-Stage Status"],
    },
    {
        "name": "claim_settled",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "CLAIM_SETTLED",
        "body_text": "Claim Settled! Claim {{1}} for {{2}} has been SETTLED by {{3}} (INR {{4}}). Lifecycle Stage 7/7: Reimbursement Settled.",
        "variables_json": ["claim_ref", "procedure", "portal_name", "settled_amount"],
        "buttons_json": ["Download Claim Dossier PDF"],
    },
    {
        "name": "postop_checkin",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "POST_OP_FOLLOWUP",
        "body_text": "Post-Op Day {{1}} Check-In ({{2}}): How is your vision comfort today? Tap an option so our care team can assist immediately.",
        "variables_json": ["postop_day", "patient_name"],
        "buttons_json": ["All Good / Comfortable", "Mild Irritation", "Severe Pain / Sudden Blur"],
    },
    {
        "name": "clinical_escalation_alert",
        "category": "UTILITY",
        "language": "en",
        "trigger_event": "CLINICAL_ESCALATION",
        "body_text": "URGENT Clinical Alert: {{1}}, your symptoms have been assigned to {{2}}. Do NOT rub your eye. Call Emergency Helpline {{3}} immediately.",
        "variables_json": ["patient_name", "assigned_doctor", "helpline"],
        "buttons_json": ["Call Emergency Helpline", "Nearest Emergency Centre"],
    },
]


def seed_whatsapp_templates_for_tenant(db: Session, tenant: Tenant) -> None:
    """Idempotently seed the 8 ordered Meta WhatsApp templates for a tenant."""
    if db.query(WhatsAppTemplate).filter(WhatsAppTemplate.tenant_id == tenant.id).count() > 0:
        return
    prefix = "eye7" if tenant.slug == "eye7" else tenant.slug.replace("-", "_")[:12]
    for idx, tpl in enumerate(DEFAULT_WHATSAPP_TEMPLATES, start=1):
        db.add(
            WhatsAppTemplate(
                tenant_id=tenant.id,
                name=f"{prefix}_{tpl['name']}",
                category=tpl["category"],
                language=tpl["language"],
                trigger_event=tpl["trigger_event"],
                body_text=tpl["body_text"],
                variables_json=tpl["variables_json"],
                buttons_json=tpl["buttons_json"],
                sequence_order=idx,
                is_active=True,
                meta_status="APPROVED",
            )
        )
    db.commit()


def seed_database(db: Session) -> None:
    """Seed Super Admin, multi-tenant Eye7 + VisionPlus Noida clinics, branches, doctors, and synthetic patients."""
    seed_super_admin(db)
    if db.query(Tenant).count() > 0:
        return

    now = datetime.now(timezone.utc)

    eye7_tenant = Tenant(
        slug="eye7",
        name="Eye7 Eye Hospitals",
        tagline="Delhi-NCR 6-Centre Ophthalmology Triage • IRDAI Deterministic TPA Co-Pilot",
        helpline="(011) 40 40 40 70",
        city="Delhi-NCR",
        primary_color="#0F4C5C",
        accent_color="#0D9488",
        status="ACTIVE",
        plan_tier="ENTERPRISE",
        ai_calls_limit=50000,
        ai_calls_used=142,
        feature_flags_json=dict(DEFAULT_FEATURE_FLAGS),
        pricing_json=dict(DEFAULT_PRICING),
        api_key_hash=sha256_key(EYE7_SEED_API_KEY),
        api_key_prefix=EYE7_SEED_API_KEY[:16],
        hms_webhook_url="https://hms.eye7.example.com/webhooks/carepilot",
        hms_webhook_secret="whsec_eye7_seed_secret_2026",
        contact_email="leadership@eye7.in",
    )
    vision_tenant = Tenant(
        slug="vision-plus-noida",
        name="VisionPlus Eye Institute — Noida",
        tagline="Noida & Greater Noida Cornea, Cataract & Refractive Care",
        helpline="(0120) 41 22 900",
        city="Noida",
        primary_color="#1E3A8A",
        accent_color="#2563EB",
        status="TRIAL",
        plan_tier="PILOT",
        ai_calls_limit=500,
        ai_calls_used=28,
        feature_flags_json=dict(DEFAULT_FEATURE_FLAGS),
        pricing_json=dict(DEFAULT_PRICING),
        api_key_hash=sha256_key(VISIONPLUS_SEED_API_KEY),
        api_key_prefix=VISIONPLUS_SEED_API_KEY[:16],
        hms_webhook_url="https://hms.visionplus.example.com/webhooks/carepilot",
        hms_webhook_secret="whsec_visionplus_seed_secret_2026",
        contact_email="ops@visionplus.in",
    )
    db.add(eye7_tenant)
    db.add(vision_tenant)
    db.flush()

    # Eye7 6 Delhi-NCR centres
    branches_data = [
        {
            "tenant_id": eye7_tenant.id,
            "code": "LAJPAT_NAGAR",
            "name": "Eye7 Chaudhary Eye Centre — Lajpat Nagar (Flagship)",
            "city_zone": "South Delhi",
            "is_flagship": True,
            "timings": "Mon–Sat 9:00 AM–7:00 PM",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": ["Specs Removal", "WaveLight Plus InnovEyes", "SILK", "Contoura", "AI-LenSx Cataract", "Retina", "Glaucoma"],
            "address": "34, Lajpat Nagar IV, Ring Road, New Delhi 110024",
            "helpline": "(011) 40 40 40 70",
        },
        {
            "tenant_id": eye7_tenant.id,
            "code": "DARYAGANJ",
            "name": "Eye7 Eye Hospital — Daryaganj",
            "city_zone": "Central Delhi",
            "is_flagship": False,
            "timings": "Mon–Sat 9:00 AM–6:30 PM",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": ["Cataract", "Retina", "Cornea", "General Ophthalmology"],
            "address": "4804/24, Ansari Road, Daryaganj, New Delhi 110002",
            "helpline": "(011) 40 40 40 70",
        },
        {
            "tenant_id": eye7_tenant.id,
            "code": "JANAKPURI",
            "name": "Eye7 Eye Hospital — Janakpuri",
            "city_zone": "West Delhi",
            "is_flagship": False,
            "timings": "Mon–Sat 9:00 AM–7:00 PM",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": ["Specs Removal", "Cataract", "Pediatric/Squint"],
            "address": "B-1/612, Janakpuri, New Delhi 110058",
            "helpline": "(011) 40 40 40 70",
        },
        {
            "tenant_id": eye7_tenant.id,
            "code": "PREET_VIHAR",
            "name": "Eye7 Eye Hospital — Preet Vihar",
            "city_zone": "East Delhi",
            "is_flagship": False,
            "timings": "Mon–Sat 9:00 AM–7:00 PM (Sunday Closed)",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": ["Specs Removal", "Cataract", "Retina", "General Ophthalmology"],
            "address": "C-60, Vikas Marg, Preet Vihar, New Delhi 110092",
            "helpline": "(011) 40 40 40 70",
        },
        {
            "tenant_id": eye7_tenant.id,
            "code": "INDIRAPURAM",
            "name": "Eye7 Eye Hospital — Indirapuram (Ghaziabad)",
            "city_zone": "NCR / Ghaziabad",
            "is_flagship": False,
            "timings": "Open Sundays 9:30 AM–6:30 PM (Tue–Sun)",
            "open_days": ["Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            "closed_days": ["Mon"],
            "specialties": ["Specs Removal", "Cataract", "Glaucoma", "Pentacam Pre-Op"],
            "address": "Plot 12, Shakti Khand II, Indirapuram, Ghaziabad 201014",
            "helpline": "(011) 40 40 40 70",
        },
        {
            "tenant_id": eye7_tenant.id,
            "code": "SHAHEEN_BAGH",
            "name": "Eye7 Eye Hospital — Shaheen Bagh",
            "city_zone": "South-East Delhi",
            "is_flagship": False,
            "timings": "Friday Closed, Open Sundays 9:30 AM–6:30 PM",
            "open_days": ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu"],
            "closed_days": ["Fri"],
            "specialties": ["Cataract", "Retina", "General Eye Care"],
            "address": "Main Kalindi Kunj Road, Shaheen Bagh, New Delhi 110025",
            "helpline": "(011) 40 40 40 70",
        },
    ]

    branch_map: dict[str, Branch] = {}
    for b in branches_data:
        branch = Branch(**b)
        db.add(branch)
        db.flush()
        branch_map[b["code"]] = branch

    doctors_data = [
        ("LAJPAT_NAGAR", "Dr. Rahil Chaudhary", "Managing Director & Refractive Surgeon", "WaveLight Plus InnovEyes / SILK / Contoura", ["10:00 AM", "12:30 PM", "4:00 PM"]),
        ("LAJPAT_NAGAR", "Dr. Sanjay Chaudhary", "Founder & Senior Cataract Surgeon", "AI-LenSx Cataract / Multifocal IOL", ["9:30 AM", "11:30 AM", "3:30 PM"]),
        ("LAJPAT_NAGAR", "Dr. Pawan Gupta", "Senior Vitreo-Retina Specialist", "Retina / Diabetic Retinopathy", ["11:00 AM", "2:30 PM", "5:00 PM"]),
        ("DARYAGANJ", "Dr. Anurag Wahi", "Senior Cornea & Cataract Consultant", "Cataract / Cornea", ["10:00 AM", "1:00 PM", "4:30 PM"]),
        ("JANAKPURI", "Dr. Deepa Sharma", "Senior Pediatric & Refractive Specialist", "Pediatric/Squint / Specs Removal", ["10:30 AM", "2:00 PM", "5:30 PM"]),
        ("PREET_VIHAR", "Dr. Vivek Garg", "Senior Anterior Segment & Cataract Surgeon", "Specs Removal / Cataract", ["10:00 AM", "1:30 PM", "5:00 PM"]),
        ("INDIRAPURAM", "Dr. Neha Midha", "Refractive & Glaucoma Consultant", "Specs Removal / Glaucoma / Cataract", ["10:00 AM (Sun)", "12:00 PM (Sun)", "4:00 PM"]),
        ("SHAHEEN_BAGH", "Dr. Farhan Khan", "Cataract & Retina Consultant", "Cataract / Retina / General Eye Care", ["10:30 AM (Sun)", "1:00 PM", "4:30 PM"]),
    ]

    doctor_map: dict[str, Doctor] = {}
    for b_code, name, desig, spec, slots in doctors_data:
        doc = Doctor(
            tenant_id=eye7_tenant.id,
            branch_id=branch_map[b_code].id,
            name=name,
            designation=desig,
            specialty=spec,
            available_slots=slots,
        )
        db.add(doc)
        db.flush()
        doctor_map[name] = doc

    # 1. Aarav Mehta
    aarav = Patient(
        tenant_id=eye7_tenant.id,
        patient_code="EYE7-PT-101",
        name="Aarav Mehta",
        phone="+919811001101",
        age=26,
        preferred_language="en",
        dpdp_consent=True,
        dpdp_consent_at=now - timedelta(hours=2),
        current_stage="Insurance Pre-Auth / Self-Pay",
        clinical_summary="OD -8.50D / OS -8.25D High Myopia; Star Health active 3 yrs.",
    )
    db.add(aarav)
    db.flush()

    lasik_res = evaluate_lasik_eligibility(
        sphere_od=-8.5,
        sphere_os=-8.25,
        policy_inception_date=(now.date() - timedelta(days=365 * 3)).isoformat(),
        estimated_package_inr=125000,
    )
    aarav_docs = [
        "Doctor Consultation & Prescription",
        "Diagnostic Scans (Pentacam / OCT / A-Scan)",
        "TPA Claim Form Part A & B",
        "Cancelled Cheque & KYC",
    ]
    aarav_audit = audit_claim_documents("LASIK", aarav_docs)
    aarav_claim = Claim(
        tenant_id=eye7_tenant.id,
        claim_ref="CLM-EYE7-2026-101",
        patient_id=aarav.id,
        branch_id=branch_map["LAJPAT_NAGAR"].id,
        procedure_type="LASIK",
        claim_mode="CASHLESS",
        insurer_name="Star Health & Allied Insurance",
        policy_number_masked="****8842",
        policy_inception_date=(now.date() - timedelta(days=365 * 3)).isoformat(),
        spherical_eq_od=8.5,
        spherical_eq_os=8.25,
        lens_tier="WaveLight Plus InnovEyes",
        estimated_total_cost_inr=lasik_res["estimated_total_cost_inr"],
        estimated_insurer_share_inr=lasik_res["estimated_insurer_share_inr"],
        estimated_patient_oop_inr=lasik_res["estimated_patient_oop_inr"],
        eligible=True,
        eligibility_summary=lasik_res["explanation_en"],
        readiness_score_pct=aarav_audit["readiness_score_pct"],
        status="AWAITING_TPA_APPROVAL",
        sla_type="INITIAL_CASHLESS_1H",
        sla_deadline=now + timedelta(minutes=18),
        tpa_notes="Eligible under IRDAI >= ±7.5D criteria. Awaiting Eye7 TPA Coordinator sign-off.",
    )
    db.add(aarav_claim)
    db.flush()
    for doc_name in MANDATORY_OPHTHALMOLOGY_DOCS:
        is_present = doc_name in aarav_audit["present_docs"]
        db.add(
            ClaimDoc(
                claim_id=aarav_claim.id,
                doc_type=doc_name,
                status="PRESENT" if is_present else "MISSING",
                extracted_summary="Verified via OCR" if is_present else "",
                uploaded_at=now if is_present else None,
            )
        )
    db.add(
        Appointment(
            tenant_id=eye7_tenant.id,
            patient_id=aarav.id,
            branch_id=branch_map["LAJPAT_NAGAR"].id,
            doctor_id=doctor_map["Dr. Rahil Chaudhary"].id,
            procedure="WaveLight Plus InnovEyes Workup",
            scheduled_day="Saturday",
            scheduled_slot="10:00 AM",
            status="Completed",
            pre_op_instructions="Stop soft contact lenses 7 days prior to Pentacam.",
        )
    )
    for stg, ttl, det in [
        ("Enquiry", "WhatsApp Triage Initiated", "High myopia (-8.5D) specs removal enquiry."),
        ("Pre-Op Workup", "Pentacam & Topography Completed", "Lajpat Nagar Flagship with Dr. Rahil Chaudhary."),
        ("Insurance Pre-Auth / Self-Pay", "IRDAI ±7.5D Pre-Check Passed", "Awaiting TPA Coordinator HITL approval."),
    ]:
        db.add(StatusEvent(patient_id=aarav.id, stage=stg, title=ttl, detail=det))

    # 2. Priya Sharma
    priya = Patient(
        tenant_id=eye7_tenant.id,
        patient_code="EYE7-PT-102",
        name="Priya Sharma",
        phone="+919811002202",
        age=24,
        preferred_language="hinglish",
        dpdp_consent=True,
        dpdp_consent_at=now - timedelta(days=1),
        current_stage="Pre-Op Workup",
        clinical_summary="OD -3.50D / OS -3.25D Myopia; HDFC ERGO. Elective 0%-EMI + Indirapuram Sunday Pentacam.",
    )
    db.add(priya)
    db.flush()
    priya_res = evaluate_lasik_eligibility(
        sphere_od=-3.5,
        sphere_os=-3.25,
        policy_inception_date=(now.date() - timedelta(days=365 * 2)).isoformat(),
        estimated_package_inr=95000,
    )
    db.add(
        Claim(
            tenant_id=eye7_tenant.id,
            claim_ref="CLM-EYE7-2026-102",
            patient_id=priya.id,
            branch_id=branch_map["INDIRAPURAM"].id,
            procedure_type="LASIK",
            claim_mode="SELF_PAY_EMI",
            insurer_name="HDFC ERGO General Insurance",
            policy_number_masked="****4109",
            policy_inception_date=(now.date() - timedelta(days=365 * 2)).isoformat(),
            spherical_eq_od=3.5,
            spherical_eq_os=3.25,
            lens_tier="Contoura Vision (0% EMI)",
            estimated_total_cost_inr=95000,
            estimated_insurer_share_inr=0,
            estimated_patient_oop_inr=95000,
            eligible=False,
            eligibility_summary=priya_res["explanation_en"],
            readiness_score_pct=100,
            status="SELF_PAY_CONVERTED",
            sla_type="INITIAL_CASHLESS_1H",
            tpa_notes="Converted to ₹7,917/mo 0%-EMI Self-Pay Contoura package.",
        )
    )
    db.add(
        Appointment(
            tenant_id=eye7_tenant.id,
            patient_id=priya.id,
            branch_id=branch_map["INDIRAPURAM"].id,
            doctor_id=doctor_map["Dr. Neha Midha"].id,
            procedure="Pentacam Pre-Op Evaluation (LASIK)",
            scheduled_day="Sunday",
            scheduled_slot="10:00 AM (Sun)",
            status="Scheduled",
            pre_op_instructions="Stop contact lenses 5–7 days prior; do not drive after pupil dilation.",
        )
    )
    for stg, ttl, det in [
        ("Enquiry", "Sunday LASIK Enquiry (Hinglish)", "Routed to Indirapuram (Open Sundays)."),
        ("Pre-Op Workup", "Pentacam Slot Booked", "Dr. Neha Midha • Sunday 10:00 AM • Indirapuram."),
        ("Insurance Pre-Auth / Self-Pay", "IRDAI ±7.5D Non-Qualifying -> 0% EMI", "Converted to Contoura ₹7,917/mo 0% EMI."),
    ]:
        db.add(StatusEvent(patient_id=priya.id, stage=stg, title=ttl, detail=det))

    # 3. Ramesh Verma
    ramesh = Patient(
        tenant_id=eye7_tenant.id,
        patient_code="EYE7-PT-103",
        name="Ramesh Verma",
        phone="+919811003303",
        age=64,
        preferred_language="hinglish",
        dpdp_consent=True,
        dpdp_consent_at=now - timedelta(days=3),
        current_stage="Discharged",
        clinical_summary="64 yrs, Right Eye AI-LenSx Cataract + Multifocal IOL; CGHS/Mediclaim reimbursement.",
    )
    db.add(ramesh)
    db.flush()
    cat_res = evaluate_cataract_estimate(
        policy_inception_date=(now.date() - timedelta(days=365 * 5)).isoformat(),
        lens_tier="PREMIUM_MULTIFOCAL",
        insurer_sub_limit_inr=50000,
    )
    ramesh_present = [
        "Doctor Consultation & Prescription",
        "Diagnostic Scans (Pentacam / OCT / A-Scan)",
        "Hospital Discharge Summary",
        "Itemized Final Bill & Payment Receipts",
        "TPA Claim Form Part A & B",
        "Cancelled Cheque & KYC",
    ]
    ramesh_audit = audit_claim_documents("CATARACT", ramesh_present)
    ramesh_claim = Claim(
        tenant_id=eye7_tenant.id,
        claim_ref="CLM-EYE7-2026-103",
        patient_id=ramesh.id,
        branch_id=branch_map["LAJPAT_NAGAR"].id,
        procedure_type="CATARACT",
        claim_mode="REIMBURSEMENT",
        insurer_name="CGHS / New India Mediclaim",
        policy_number_masked="****9921",
        policy_inception_date=(now.date() - timedelta(days=365 * 5)).isoformat(),
        lens_tier="Premium Multifocal / Trifocal IOL (AI-LenSx)",
        estimated_total_cost_inr=cat_res["estimated_total_cost_inr"],
        estimated_insurer_share_inr=cat_res["estimated_insurer_share_inr"],
        estimated_patient_oop_inr=cat_res["estimated_patient_oop_inr"],
        eligible=True,
        eligibility_summary=cat_res["summary"],
        readiness_score_pct=ramesh_audit["readiness_score_pct"],
        status="AWAITING_TPA_APPROVAL",
        sla_type="FINAL_DISCHARGE_3H",
        sla_deadline=now + timedelta(minutes=38),
        tpa_notes="REJECTION RISK: Missing IOL Lens Sticker & Invoice. Upload before TPA submission.",
    )
    db.add(ramesh_claim)
    db.flush()
    for doc_name in MANDATORY_OPHTHALMOLOGY_DOCS:
        is_present = doc_name in ramesh_audit["present_docs"]
        db.add(
            ClaimDoc(
                claim_id=ramesh_claim.id,
                doc_type=doc_name,
                status="PRESENT" if is_present else "MISSING",
                extracted_summary="Verified" if is_present else "FLAGGED MISSING: High TPA rejection risk",
                uploaded_at=now if is_present else None,
            )
        )
    db.add(
        Appointment(
            tenant_id=eye7_tenant.id,
            patient_id=ramesh.id,
            branch_id=branch_map["LAJPAT_NAGAR"].id,
            doctor_id=doctor_map["Dr. Sanjay Chaudhary"].id,
            procedure="AI-LenSx Cataract + Multifocal IOL",
            scheduled_day="Thursday",
            scheduled_slot="9:30 AM",
            status="Completed",
            pre_op_instructions="Completed surgery; Day-7 follow-up scheduled.",
        )
    )
    for stg, ttl, det in [
        ("Enquiry", "Cataract Evaluation Enquiry", "Senior citizen AI-LenSx Multifocal enquiry."),
        ("Pre-Op Workup", "A-Scan Biometry Completed", "Lajpat Nagar with Dr. Sanjay Chaudhary."),
        ("Insurance Pre-Auth / Self-Pay", "Reimbursement Estimate Generated", "Sub-limit ₹50k vs ₹1.15L Multifocal."),
        ("Surgery Scheduled", "OT Confirmed — AI-LenSx", "Right eye phacoemulsification."),
        ("Discharged", "Discharged — Missing IOL Sticker Flagged", "Reimbursement audit flagged missing IOL sticker."),
    ]:
        db.add(StatusEvent(patient_id=ramesh.id, stage=stg, title=ttl, detail=det))

    # 4. Sunita Kapoor
    sunita = Patient(
        tenant_id=eye7_tenant.id,
        patient_code="EYE7-PT-104",
        name="Sunita Kapoor",
        phone="+919811004404",
        age=61,
        preferred_language="hinglish",
        dpdp_consent=True,
        dpdp_consent_at=now - timedelta(days=4),
        current_stage="Post-Op Follow-Up",
        clinical_summary="Post-Op Day 2 Left Eye Cataract (Daryaganj). Monitoring recovery.",
    )
    db.add(sunita)
    db.flush()
    db.add(
        Appointment(
            tenant_id=eye7_tenant.id,
            patient_id=sunita.id,
            branch_id=branch_map["DARYAGANJ"].id,
            doctor_id=doctor_map["Dr. Anurag Wahi"].id,
            procedure="Post-Op Day 2 Cataract Follow-Up",
            scheduled_day="Wednesday",
            scheduled_slot="10:00 AM",
            status="Completed",
            pre_op_instructions="Use prescribed antibiotic & steroid drops; avoid splashing water.",
        )
    )
    for stg, ttl, det in [
        ("Enquiry", "Cataract Consultation", "Daryaganj centre."),
        ("Surgery Scheduled", "Left Eye Cataract Surgery", "Completed with Dr. Anurag Wahi."),
        ("Discharged", "Same-Day Discharge", "Post-op drop schedule shared on WhatsApp."),
        ("Post-Op Follow-Up", "Post-Op Day 2 Active Monitoring", "Patient enrolled in WhatsApp post-op check-in."),
    ]:
        db.add(StatusEvent(patient_id=sunita.id, stage=stg, title=ttl, detail=det))

    # Tenant 2: VisionPlus Eye Institute — Noida
    vp_sec18 = Branch(
        tenant_id=vision_tenant.id,
        code="SECTOR_18",
        name="VisionPlus Eye Institute — Sector 18 Noida",
        city_zone="Noida",
        is_flagship=True,
        timings="Mon–Sun 9:30 AM–7:00 PM",
        open_days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        closed_days=[],
        specialties=["Specs Removal", "Cataract", "Cornea", "Glaucoma"],
        address="J-14, Sector 18 Market, Noida 201301",
        helpline="(0120) 41 22 900",
    )
    vp_gn = Branch(
        tenant_id=vision_tenant.id,
        code="GREATER_NOIDA",
        name="VisionPlus Eye Clinic — Greater Noida",
        city_zone="Greater Noida",
        is_flagship=False,
        timings="Tue–Sun 10:00 AM–6:30 PM (Monday Closed)",
        open_days=["Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        closed_days=["Mon"],
        specialties=["Cataract", "General Ophthalmology"],
        address="Alpha II Commercial Belt, Greater Noida 201308",
        helpline="(0120) 41 22 900",
    )
    db.add(vp_sec18)
    db.add(vp_gn)
    db.flush()

    vp_doc = Doctor(
        tenant_id=vision_tenant.id,
        branch_id=vp_sec18.id,
        name="Dr. Siddharth Verma",
        designation="Medical Director & Cornea Specialist",
        specialty="Contoura LASIK / Cataract",
        available_slots=["10:00 AM", "1:00 PM", "5:00 PM"],
    )
    db.add(vp_doc)
    db.flush()

    vp_patient = Patient(
        tenant_id=vision_tenant.id,
        patient_code="VP-PT-201",
        name="Karan Malhotra",
        phone="+919899005501",
        age=29,
        preferred_language="en",
        dpdp_consent=True,
        dpdp_consent_at=now - timedelta(hours=4),
        current_stage="Insurance Pre-Auth / Self-Pay",
        clinical_summary="OD -8.00D Myopia; Care Health active 3 yrs (VisionPlus Noida).",
    )
    db.add(vp_patient)
    db.flush()
    db.add(
        Appointment(
            tenant_id=vision_tenant.id,
            patient_id=vp_patient.id,
            branch_id=vp_sec18.id,
            doctor_id=vp_doc.id,
            procedure="Contoura LASIK Evaluation",
            scheduled_day="Saturday",
            scheduled_slot="10:00 AM",
            status="Scheduled",
            pre_op_instructions="Remove contact lenses 7 days prior.",
        )
    )
    vp_claim = Claim(
        tenant_id=vision_tenant.id,
        claim_ref="CLM-VP-2026-201",
        patient_id=vp_patient.id,
        branch_id=vp_sec18.id,
        procedure_type="LASIK",
        claim_mode="CASHLESS",
        insurer_name="Care Health Insurance",
        policy_number_masked="****3318",
        policy_inception_date=(now.date() - timedelta(days=365 * 3)).isoformat(),
        spherical_eq_od=8.0,
        spherical_eq_os=7.75,
        lens_tier="Contoura Vision",
        estimated_total_cost_inr=95000,
        estimated_insurer_share_inr=80750,
        estimated_patient_oop_inr=14250,
        eligible=True,
        eligibility_summary="Meets IRDAI >= ±7.5D refractive threshold.",
        readiness_score_pct=71,
        status="AWAITING_TPA_APPROVAL",
        sla_type="INITIAL_CASHLESS_1H",
        sla_deadline=now + timedelta(minutes=25),
        tpa_notes="VisionPlus Sector 18 Noida pre-auth queued.",
    )
    db.add(vp_claim)
    db.flush()
    for doc_name in MANDATORY_OPHTHALMOLOGY_DOCS:
        ok = doc_name not in ("Hospital Discharge Summary", "IOL Lens Sticker & Invoice")
        db.add(
            ClaimDoc(
                claim_id=vp_claim.id,
                doc_type=doc_name,
                status="PRESENT" if ok else "MISSING",
                extracted_summary="Verified" if ok else "Missing",
                uploaded_at=now if ok else None,
            )
        )

    # Seed sample metering, webhook delivery & initial audit log
    db.add(
        AIUsageLog(
            tenant_id=eye7_tenant.id,
            endpoint_or_node="triage_booking_agent",
            provider_used="deterministic",
            model_used="rules-engine",
            est_tokens=320,
            latency_ms=42,
        )
    )
    db.add(
        WebhookDelivery(
            tenant_id=eye7_tenant.id,
            event_type="CLAIM_SUBMITTED",
            target_url=eye7_tenant.hms_webhook_url or "",
            payload_json={"claim_ref": "CLM-EYE7-2026-101", "status": "AWAITING_TPA_APPROVAL"},
            signature_hmac="sha256=seeded_demo_sig_eye7",
            delivery_status="DELIVERED",
            http_status=200,
            attempts=1,
        )
    )
    db.add(
        SuperAdminAuditLog(
            admin_email=get_settings().SUPER_ADMIN_EMAIL.lower(),
            action="PLATFORM_SEEDED",
            target_tenant_slug="eye7",
            metadata_json={"seeded_tenants": ["eye7", "vision-plus-noida"]},
        )
    )

    db.commit()
    seed_staff_users(db, eye7_tenant.id, vision_tenant.id)
    seed_whatsapp_templates_for_tenant(db, eye7_tenant)
    seed_whatsapp_templates_for_tenant(db, vision_tenant)

    # Seed rich multi-turn WhatsApp chat history with templates & delivery metadata
    seeded_chats = [
        # Aarav Mehta (-8.5D LASIK + Star Health)
        ChatMessage(
            tenant_id=eye7_tenant.id,
            patient_id=aarav.id,
            thread_id=f"sim_eye7_{aarav.id}",
            sender="patient",
            channel="whatsapp_cloud",
            text="Hi, I have -8.5D high myopia and Star Health policy active for 3 years. Can I get cashless WaveLight Plus InnovEyes LASIK?",
            delivery_status="READ",
            wa_message_id="wamid.seed.aarav.1",
            route="insurance_claim",
            metadata_json={"eye_power_dioptres": 8.5, "insurer": "Star Health & Allied Insurance"},
        ),
        ChatMessage(
            tenant_id=eye7_tenant.id,
            patient_id=aarav.id,
            thread_id=f"sim_eye7_{aarav.id}",
            sender="bot",
            channel="whatsapp_cloud",
            text="Namaste Aarav Mehta! Under the DPDP Act 2023, Eye7 Eye Hospitals has verified your consent. Your -8.50D power qualifies under IRDAI >= ±7.5D medical-necessity rules (Est. Insurer Share: INR 1,06,250 | Patient OOP: INR 18,750). Claim CLM-EYE7-2026-101 is queued for Eye7 TPA HITL verification.",
            quick_replies=["Download Claim Dossier PDF", "View My 7-Stage Status"],
            dossier_url=f"/api/claims/{aarav_claim.id}/dossier.pdf",
            template_name="eye7_dpdp_consent_request",
            template_params_json=["Aarav Mehta", "Eye7 Eye Hospitals"],
            delivery_status="DELIVERED",
            wa_message_id="wamid.seed.aarav.2",
            route="insurance_claim",
            metadata_json={"claim_ref": "CLM-EYE7-2026-101", "eligible": True, "readiness_pct": 57},
        ),
        # Priya Sharma (Sunday LASIK Indirapuram)
        ChatMessage(
            tenant_id=eye7_tenant.id,
            patient_id=priya.id,
            thread_id=f"sim_eye7_{priya.id}",
            sender="patient",
            channel="whatsapp_cloud",
            text="Namaste! Mujhe Sunday ko LASIK Pentacam evaluation book karni hai. Preet Vihar ya Indirapuram kaunsa open hoga?",
            delivery_status="READ",
            wa_message_id="wamid.seed.priya.1",
            route="triage_booking",
            metadata_json={"preferred_day": "Sunday", "compared_branches": ["PREET_VIHAR", "INDIRAPURAM"]},
        ),
        ChatMessage(
            tenant_id=eye7_tenant.id,
            patient_id=priya.id,
            thread_id=f"sim_eye7_{priya.id}",
            sender="bot",
            channel="whatsapp_cloud",
            text="Aapka Pentacam & Specs Removal Workup slot confirm ho gaya hai! (Preet Vihar Sunday ko band rehta hai, isliye Indirapuram open hai.)\n• Centre: Eye7 Indirapuram\n• Doctor: Dr. Neha Midha\n• Slot: Sunday, 10:00 AM (Sun)",
            quick_replies=["Yes, I have Health Policy", "No Policy (Show 0% EMI)"],
            template_name="eye7_appointment_confirmed",
            template_params_json=["Eye7 Eye Hospitals", "Priya Sharma", "Pentacam Pre-Op", "Indirapuram", "Dr. Neha Midha", "Sunday 10:00 AM", "Stop contact lenses 5-7 days prior"],
            delivery_status="DELIVERED",
            wa_message_id="wamid.seed.priya.2",
            route="triage_booking",
            metadata_json={"branch_code": "INDIRAPURAM", "slot": "Sunday 10:00 AM (Sun)"},
        ),
        # Ramesh Verma (Missing IOL Sticker)
        ChatMessage(
            tenant_id=eye7_tenant.id,
            patient_id=ramesh.id,
            thread_id=f"sim_eye7_{ramesh.id}",
            sender="bot",
            channel="whatsapp_cloud",
            text="Action Needed for Claim CLM-EYE7-2026-103 (CATARACT): Readiness is 86%. Missing document: IOL Lens Sticker & Invoice. Please upload on WhatsApp to prevent TPA rejection.",
            quick_replies=["Download Claim Dossier PDF", "View My 7-Stage Status"],
            dossier_url=f"/api/claims/{ramesh_claim.id}/dossier.pdf",
            template_name="eye7_missing_docs_reminder",
            template_params_json=["CLM-EYE7-2026-103", "CATARACT", "86", "IOL Lens Sticker & Invoice"],
            delivery_status="DELIVERED",
            wa_message_id="wamid.seed.ramesh.1",
            route="insurance_claim",
            metadata_json={"claim_ref": "CLM-EYE7-2026-103", "missing_docs": ["IOL Lens Sticker & Invoice"]},
        ),
        # Sunita Kapoor (Post-Op Day 2 Check-in)
        ChatMessage(
            tenant_id=eye7_tenant.id,
            patient_id=sunita.id,
            thread_id=f"sim_eye7_{sunita.id}",
            sender="bot",
            channel="whatsapp_cloud",
            text="Post-Op Day 2 Check-In (Sunita Kapoor): How is your vision comfort today after Left Eye Cataract surgery at Daryaganj? Tap an option below.",
            quick_replies=["All Good / Comfortable", "Mild Irritation", "Severe Pain / Sudden Blur"],
            template_name="eye7_postop_checkin",
            template_params_json=["2", "Sunita Kapoor"],
            delivery_status="DELIVERED",
            wa_message_id="wamid.seed.sunita.1",
            route="patient_status",
            metadata_json={"postop_day": 2, "branch": "DARYAGANJ"},
        ),
        # Karan Malhotra (VisionPlus Noida)
        ChatMessage(
            tenant_id=vision_tenant.id,
            patient_id=vp_patient.id,
            thread_id=f"sim_vision-plus-noida_{vp_patient.id}",
            sender="bot",
            channel="whatsapp_cloud",
            text="Welcome Karan Malhotra! Your Contoura LASIK Evaluation is booked at VisionPlus Sector 18 Noida with Dr. Siddharth Verma (Saturday 10:00 AM). Claim CLM-VP-2026-201 is awaiting TPA review.",
            quick_replies=["Download Claim Dossier PDF", "View My 7-Stage Status"],
            dossier_url=f"/api/claims/{vp_claim.id}/dossier.pdf",
            template_name="vision_plus__appointment_confirmed",
            template_params_json=["VisionPlus Eye Institute — Noida", "Karan Malhotra", "Contoura LASIK", "Sector 18 Noida", "Dr. Siddharth Verma", "Saturday 10:00 AM", "Remove lenses 7 days prior"],
            delivery_status="DELIVERED",
            wa_message_id="wamid.seed.karan.1",
            route="triage_booking",
            metadata_json={"claim_ref": "CLM-VP-2026-201", "branch": "SECTOR_18"},
        ),
    ]
    for cm in seeded_chats:
        db.add(cm)
    db.commit()
