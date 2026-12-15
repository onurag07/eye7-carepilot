"""
Pure Python Deterministic Insurance & Reimbursement Rules Engine.
Zero LLM math or policy guesswork.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

IRDAI_DISCLAIMER = (
    "Indicative pre-check based on standard IRDAI guidelines; "
    "final adjudication depends on insurer policy wording."
)

LASIK_EMI_PACKAGES = [
    {
        "package": "Contoura Vision (Blade-Free)",
        "total_inr": 95000,
        "emi_12m_inr": 7917,
        "notes": "0% No-Cost EMI available over 12 months",
    },
    {
        "package": "SILK / Flapless Lenticule",
        "total_inr": 115000,
        "emi_12m_inr": 9584,
        "notes": "0% No-Cost EMI available over 12 months",
    },
    {
        "package": "WaveLight Plus InnovEyes",
        "total_inr": 125000,
        "emi_12m_inr": 10417,
        "notes": "Flagship Lajpat Nagar personalized ray-tracing specs removal",
    },
]

CATARACT_LENS_TIERS: Dict[str, Dict[str, Any]] = {
    "STANDARD_MONOFOCAL": {
        "label": "Standard Monofocal IOL",
        "min_inr": 35000,
        "max_inr": 45000,
        "typical_inr": 40000,
    },
    "TORIC": {
        "label": "Toric Astigmatism-Correcting IOL",
        "min_inr": 65000,
        "max_inr": 85000,
        "typical_inr": 75000,
    },
    "PREMIUM_MULTIFOCAL": {
        "label": "Premium Multifocal / Trifocal IOL (AI-LenSx)",
        "min_inr": 95000,
        "max_inr": 135000,
        "typical_inr": 115000,
    },
}

MANDATORY_OPHTHALMOLOGY_DOCS = [
    "Doctor Consultation & Prescription",
    "Diagnostic Scans (Pentacam / OCT / A-Scan)",
    "Hospital Discharge Summary",
    "Itemized Final Bill & Payment Receipts",
    "IOL Lens Sticker & Invoice",
    "TPA Claim Form Part A & B",
    "Cancelled Cheque & KYC",
]


def compute_spherical_equivalent(sphere: float, cylinder: float = 0.0) -> float:
    """Compute magnitude of spherical equivalent: |sphere| + 0.5 * |cylinder|."""
    return round(abs(sphere) + 0.5 * abs(cylinder), 2)


def _months_since(inception_date_str: Optional[str], reference_date: Optional[date] = None) -> int:
    if not inception_date_str:
        return 0
    try:
        inception = date.fromisoformat(inception_date_str[:10])
    except ValueError:
        return 0
    ref = reference_date or date.today()
    months = (ref.year - inception.year) * 12 + (ref.month - inception.month)
    if ref.day < inception.day:
        months -= 1
    return max(0, months)


def evaluate_lasik_eligibility(
    sphere_od: float = 0.0,
    cylinder_od: float = 0.0,
    sphere_os: float = 0.0,
    cylinder_os: float = 0.0,
    documented_se_od: Optional[float] = None,
    documented_se_os: Optional[float] = None,
    injury_or_accident: bool = False,
    prior_ophthalmic_surgery: bool = False,
    intolerance_glasses_and_contacts: bool = False,
    policy_inception_date: Optional[str] = None,
    waiting_period_months: int = 24,
    estimated_package_inr: int = 115000,
) -> Dict[str, Any]:
    """
    Deterministic IRDAI LASIK / Refractive Surgery eligibility screener.
    Qualifies if ANY of the 4 IRDAI medical-necessity criteria is met AND waiting period is cleared.
    """
    se_od = round(abs(documented_se_od), 2) if documented_se_od is not None else compute_spherical_equivalent(sphere_od, cylinder_od)
    se_os = round(abs(documented_se_os), 2) if documented_se_os is not None else compute_spherical_equivalent(sphere_os, cylinder_os)
    max_se = max(se_od, se_os)

    high_refractive_met = max_se >= 7.5
    medical_criteria_reasons: List[str] = []
    if high_refractive_met:
        medical_criteria_reasons.append(f"Refractive error {max_se:.2f}D meets IRDAI >= ±7.5D medical-necessity threshold")
    if injury_or_accident:
        medical_criteria_reasons.append("Refractive error caused by documented eye injury / accident")
    if prior_ophthalmic_surgery:
        medical_criteria_reasons.append("Refractive correction required following prior ophthalmic surgery")
    if intolerance_glasses_and_contacts:
        medical_criteria_reasons.append("Documented medical intolerance to both spectacles and contact lenses")

    policy_age_months = _months_since(policy_inception_date) if policy_inception_date else 36
    waiting_cleared = policy_age_months >= waiting_period_months

    eligible = len(medical_criteria_reasons) > 0 and waiting_cleared

    if eligible:
        insurer_share = int(round(estimated_package_inr * 0.85))
        patient_oop = estimated_package_inr - insurer_share
        explanation_en = (
            f"Qualifies for IRDAI medical-necessity refractive coverage ({'; '.join(medical_criteria_reasons)}). "
            f"Policy active {policy_age_months} months (waiting period {waiting_period_months}m cleared)."
        )
        explanation_hinglish = (
            f"Good news! Aapka eye power ({max_se:.2f}D) IRDAI ke >= ±7.5D medical-necessity rule ke under qualify karta hai "
            f"aur aapki policy ({policy_age_months} months) waiting period bhi clear kar chuki hai."
        )
        emi_options: List[Dict[str, Any]] = []
    else:
        insurer_share = 0
        patient_oop = estimated_package_inr
        if not medical_criteria_reasons:
            reason = f"Power {max_se:.2f}D is below IRDAI's ±7.5D threshold (treated as elective/cosmetic by insurers)"
            explanation_hinglish = (
                f"Aapka power ({max_se:.2f}D) standard IRDAI ±7.5D threshold se kam hai, isliye insurance isey cosmetic/elective maanta hai. "
                "Chinta mat kijiye — Eye7 par 0% No-Cost EMI (₹7,917/month se shuru) aur Self-Pay packages available hain!"
            )
        else:
            reason = f"Policy active {policy_age_months} months; {waiting_period_months}-month waiting period not yet completed"
            explanation_hinglish = (
                f"Medical criteria meet hota hai, lekin policy ka {waiting_period_months}-month waiting period abhi pending hai "
                f"({policy_age_months} months active). Aap Eye7 ke 0% No-Cost EMI option se bhi proceed kar sakte hain."
            )
        explanation_en = f"Not eligible for cashless/reimbursement: {reason}. Attached Eye7 Self-Pay / 0%-EMI options."
        emi_options = LASIK_EMI_PACKAGES

    return {
        "eligible": eligible,
        "claim_mode": "CASHLESS" if eligible else "SELF_PAY_EMI",
        "se_od": se_od,
        "se_os": se_os,
        "max_se": max_se,
        "policy_age_months": policy_age_months,
        "waiting_cleared": waiting_cleared,
        "reasons": medical_criteria_reasons,
        "estimated_total_cost_inr": estimated_package_inr,
        "estimated_insurer_share_inr": insurer_share,
        "estimated_patient_oop_inr": patient_oop,
        "emi_options": emi_options,
        "explanation_en": explanation_en,
        "explanation_hinglish": explanation_hinglish,
        "disclaimer": IRDAI_DISCLAIMER,
    }


def evaluate_cataract_estimate(
    policy_inception_date: Optional[str],
    lens_tier: str = "PREMIUM_MULTIFOCAL",
    insurer_sub_limit_inr: int = 50000,
    waiting_period_months: int = 24,
    copay_pct: float = 0.0,
    package_cost_override_inr: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Deterministic Cataract Waiting-Period, Sub-limit & Lens-Tier Copay Estimator.
    """
    tier_key = lens_tier.upper().strip()
    tier_info = CATARACT_LENS_TIERS.get(tier_key, CATARACT_LENS_TIERS["STANDARD_MONOFOCAL"])
    total_cost = package_cost_override_inr if package_cost_override_inr is not None else tier_info["typical_inr"]

    policy_age_months = _months_since(policy_inception_date) if policy_inception_date else 0
    waiting_cleared = policy_age_months >= waiting_period_months

    if not waiting_cleared:
        insurer_share = 0
        patient_oop = total_cost
        sub_limit_excess = 0
        copay_amount = 0
        summary = (
            f"24-month Cataract waiting period NOT cleared (policy age: {policy_age_months} months). "
            f"Estimated Patient Out-of-Pocket: ₹{patient_oop:,}."
        )
    else:
        capped_eligible = min(total_cost, insurer_sub_limit_inr)
        copay_amount = int(round(capped_eligible * (copay_pct / 100.0)))
        insurer_share = max(0, capped_eligible - copay_amount)
        sub_limit_excess = max(0, total_cost - insurer_sub_limit_inr)
        patient_oop = total_cost - insurer_share
        summary = (
            f"Waiting period cleared ({policy_age_months}m >= {waiting_period_months}m). "
            f"Insurer sub-limit ₹{insurer_sub_limit_inr:,} applied on {tier_info['label']} (₹{total_cost:,}): "
            f"Insurer Share ₹{insurer_share:,} | Patient Out-of-Pocket ₹{patient_oop:,}."
        )

    return {
        "eligible": waiting_cleared,
        "lens_tier": tier_key,
        "lens_label": tier_info["label"],
        "lens_range_inr": f"₹{tier_info['min_inr']:,}–₹{tier_info['max_inr']:,}",
        "policy_age_months": policy_age_months,
        "waiting_period_months": waiting_period_months,
        "waiting_cleared": waiting_cleared,
        "insurer_sub_limit_inr": insurer_sub_limit_inr,
        "estimated_total_cost_inr": total_cost,
        "sub_limit_excess_inr": sub_limit_excess,
        "copay_amount_inr": copay_amount,
        "estimated_insurer_share_inr": insurer_share,
        "estimated_patient_oop_inr": patient_oop,
        "summary": summary,
        "disclaimer": IRDAI_DISCLAIMER,
    }


def audit_claim_documents(
    procedure_type: str,
    present_doc_types: List[str],
) -> Dict[str, Any]:
    """
    Audit uploaded documents against the 7 mandatory Ophthalmology Reimbursement / Cashless docs.
    """
    present_set = {d.strip().lower() for d in present_doc_types}
    present_docs: List[str] = []
    missing_docs: List[str] = []

    for doc in MANDATORY_OPHTHALMOLOGY_DOCS:
        # Match either exact string or key prefix for flexibility
        doc_lower = doc.lower()
        matched = any(
            p == doc_lower or p in doc_lower or doc_lower.startswith(p)
            for p in present_set
            if p
        )
        if matched:
            present_docs.append(doc)
        else:
            missing_docs.append(doc)

    total = len(MANDATORY_OPHTHALMOLOGY_DOCS)
    readiness_score_pct = int(round((len(present_docs) / total) * 100))

    rejection_risk_alerts: List[str] = []
    proc = procedure_type.upper()
    if "IOL Lens Sticker & Invoice" in missing_docs and "CATARACT" in proc:
        rejection_risk_alerts.append(
            "CRITICAL REJECTION RISK: Missing 'IOL Lens Sticker & Invoice' — TPAs routinely hold or reject Cataract claims without the original IOL barcode sticker."
        )
    if "Diagnostic Scans (Pentacam / OCT / A-Scan)" in missing_docs:
        scan_name = "Pentacam / Topography" if "LASIK" in proc else "A-Scan Biometry"
        rejection_risk_alerts.append(
            f"HIGH RISK: Missing {scan_name} diagnostic report required to substantiate medical necessity."
        )
    if "Hospital Discharge Summary" in missing_docs and "CATARACT" in proc:
        rejection_risk_alerts.append("Missing Hospital Discharge Summary with OT notes & surgeon sign-off.")

    return {
        "readiness_score_pct": readiness_score_pct,
        "present_docs": present_docs,
        "missing_docs": missing_docs,
        "rejection_risk_alerts": rejection_risk_alerts,
        "disclaimer": IRDAI_DISCLAIMER,
    }


def evaluate_sla_status(
    sla_deadline: Optional[datetime],
    sla_type: str = "INITIAL_CASHLESS_1H",
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    IRDAI Cashless SLA Watchdog:
    - INITIAL_CASHLESS_1H: 1-hour initial cashless authorization
    - FINAL_DISCHARGE_3H: 3-hour final discharge authorization
    """
    current = now or datetime.now(timezone.utc)
    if sla_deadline is None:
        return {
            "sla_type": sla_type,
            "status": "NO_DEADLINE",
            "minutes_remaining": None,
            "alert": False,
            "label": "No active SLA",
        }
    if sla_deadline.tzinfo is None:
        sla_deadline = sla_deadline.replace(tzinfo=timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)

    delta_min = int((sla_deadline - current).total_seconds() // 60)
    if delta_min <= 0:
        return {
            "sla_type": sla_type,
            "status": "BREACHED",
            "minutes_remaining": 0,
            "alert": True,
            "label": f"SLA BREACHED ({sla_type})",
        }
    approaching = (sla_type == "INITIAL_CASHLESS_1H" and delta_min <= 20) or (
        sla_type == "FINAL_DISCHARGE_3H" and delta_min <= 45
    )
    return {
        "sla_type": sla_type,
        "status": "APPROACHING" if approaching else "ON_TRACK",
        "minutes_remaining": delta_min,
        "alert": approaching,
        "label": f"{delta_min}m left ({'IRDAI SLA Alert' if approaching else 'On Track'})",
    }


def default_sla_deadline(sla_type: str = "INITIAL_CASHLESS_1H", now: Optional[datetime] = None) -> datetime:
    base = now or datetime.now(timezone.utc)
    hours = 3 if sla_type == "FINAL_DISCHARGE_3H" else 1
    return base + timedelta(hours=hours)
