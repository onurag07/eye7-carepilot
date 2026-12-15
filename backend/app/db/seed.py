"""Idempotent database seed: 6 Eye7 Delhi-NCR centres, 8 doctors, and 4 synthetic patient journeys."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.db.models import (
    Appointment,
    Branch,
    Claim,
    ClaimDoc,
    Doctor,
    Patient,
    StaffUser,
    StatusEvent,
)
from app.services.auth import hash_password
from app.rules.insurance_rules import (
    MANDATORY_OPHTHALMOLOGY_DOCS,
    audit_claim_documents,
    evaluate_cataract_estimate,
    evaluate_lasik_eligibility,
)


def seed_staff_users(db: Session) -> None:
    """Idempotently seed synthetic Eye7 hospital/TPA staff accounts."""
    if db.query(StaffUser).count() > 0:
        return
    default_pw = hash_password("Eye7@2026")
    staff_rows = [
        StaffUser(
            email="tpa@eye7.in",
            full_name="Ananya Gupta",
            role="TPA_COORDINATOR",
            branch_code="LAJPAT_NAGAR",
            password_hash=default_pw,
        ),
        StaffUser(
            email="doctor@eye7.in",
            full_name="Dr. Rahil Chaudhary",
            role="ON_CALL_MD",
            branch_code="LAJPAT_NAGAR",
            password_hash=default_pw,
        ),
        StaffUser(
            email="admin@eye7.in",
            full_name="Vikram Malhotra",
            role="ADMIN",
            branch_code="ALL",
            password_hash=default_pw,
        ),
    ]
    for s in staff_rows:
        db.add(s)
    db.commit()


def seed_database(db: Session) -> None:
    """Seed Eye7 branches, doctors, synthetic patients, and staff accounts idempotently."""
    seed_staff_users(db)
    if db.query(Branch).count() > 0:
        return

    now = datetime.now(timezone.utc)

    branches_data = [
        {
            "code": "LAJPAT_NAGAR",
            "name": "Eye7 Chaudhary Eye Centre — Lajpat Nagar (Flagship)",
            "city_zone": "South Delhi",
            "is_flagship": True,
            "timings": "Mon–Sat 9:00 AM–7:00 PM",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": [
                "Specs Removal",
                "WaveLight Plus InnovEyes",
                "SILK",
                "Contoura",
                "AI-LenSx Cataract",
                "Retina",
                "Glaucoma",
            ],
            "address": "34, Lajpat Nagar IV, Ring Road, New Delhi 110024",
        },
        {
            "code": "DARYAGANJ",
            "name": "Eye7 Eye Hospital — Daryaganj",
            "city_zone": "Central Delhi",
            "is_flagship": False,
            "timings": "Mon–Sat 9:00 AM–6:30 PM",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": ["Cataract", "Retina", "Cornea", "General Ophthalmology"],
            "address": "4804/24, Ansari Road, Daryaganj, New Delhi 110002",
        },
        {
            "code": "JANAKPURI",
            "name": "Eye7 Eye Hospital — Janakpuri",
            "city_zone": "West Delhi",
            "is_flagship": False,
            "timings": "Mon–Sat 9:00 AM–7:00 PM",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": ["Specs Removal", "Cataract", "Pediatric/Squint"],
            "address": "B-1/612, Janakpuri, New Delhi 110058",
        },
        {
            "code": "PREET_VIHAR",
            "name": "Eye7 Eye Hospital — Preet Vihar",
            "city_zone": "East Delhi",
            "is_flagship": False,
            "timings": "Mon–Sat 9:00 AM–7:00 PM (Sunday Closed)",
            "open_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "closed_days": ["Sun"],
            "specialties": ["Specs Removal", "Cataract", "Retina", "General Ophthalmology"],
            "address": "C-60, Vikas Marg, Preet Vihar, New Delhi 110092",
        },
        {
            "code": "INDIRAPURAM",
            "name": "Eye7 Eye Hospital — Indirapuram (Ghaziabad)",
            "city_zone": "NCR / Ghaziabad",
            "is_flagship": False,
            "timings": "Open Sundays 9:30 AM–6:30 PM (Tue–Sun)",
            "open_days": ["Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            "closed_days": ["Mon"],
            "specialties": ["Specs Removal", "Cataract", "Glaucoma", "Pentacam Pre-Op"],
            "address": "Plot 12, Shakti Khand II, Indirapuram, Ghaziabad 201014",
        },
        {
            "code": "SHAHEEN_BAGH",
            "name": "Eye7 Eye Hospital — Shaheen Bagh",
            "city_zone": "South-East Delhi",
            "is_flagship": False,
            "timings": "Friday Closed, Open Sundays 9:30 AM–6:30 PM",
            "open_days": ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu"],
            "closed_days": ["Fri"],
            "specialties": ["Cataract", "Retina", "General Eye Care"],
            "address": "Main Kalindi Kunj Road, Shaheen Bagh, New Delhi 110025",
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
            branch_id=branch_map[b_code].id,
            name=name,
            designation=desig,
            specialty=spec,
            available_slots=slots,
        )
        db.add(doc)
        db.flush()
        doctor_map[name] = doc

    # 1. Aarav Mehta (-8.5D High Myopia, Star Health active 3 yrs)
    aarav = Patient(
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

    # 2. Priya Sharma (-3.5D Myopia, HDFC ERGO -> Non-qualifying -> 0%-EMI + Indirapuram Sunday)
    priya = Patient(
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

    # 3. Ramesh Verma (64 yrs, AI-LenSx Cataract + Multifocal IOL, CGHS/Mediclaim)
    ramesh = Patient(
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

    # 4. Sunita Kapoor (Post-Op Day 2 Cataract -> Pitch Red-Flag Escalation)
    sunita = Patient(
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

    db.commit()
