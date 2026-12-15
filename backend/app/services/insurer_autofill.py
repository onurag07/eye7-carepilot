"""
Insurer Company Portal Autofill Payload Generator.
Prepares structured, DPDP-safe claim submission packets for major Indian TPAs & Insurers
after Eye7 TPA Coordinator Human-in-the-Loop (HITL) verification.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

INSURER_PORTAL_DIRECTORY: Dict[str, Dict[str, str]] = {
    "STAR_HEALTH": {
        "portal_name": "Star Health & Allied Cashless Portal",
        "tpa_desk": "Star Health In-House TPA",
        "rohini_hospital_id": "8900080247101",
        "settlement_sla": "1h Initial / 3h Final (IRDAI)",
    },
    "HDFC_ERGO": {
        "portal_name": "HDFC ERGO Claims & Cashless Desk",
        "tpa_desk": "HDFC ERGO Health TPA",
        "rohini_hospital_id": "8900080247101",
        "settlement_sla": "1h Initial / 3h Final (IRDAI)",
    },
    "ICICI_LOMBARD": {
        "portal_name": "ICICI Lombard iHealthCare Portal",
        "tpa_desk": "ICICI Lombard Health Care",
        "rohini_hospital_id": "8900080247101",
        "settlement_sla": "1h Initial / 3h Final (IRDAI)",
    },
    "CGHS_NEW_INDIA": {
        "portal_name": "CGHS / NHA & New India Mediclaim TPA",
        "tpa_desk": "Medi Assist / MDIndia TPA",
        "rohini_hospital_id": "8900080247101",
        "settlement_sla": "Reimbursement / Cashless 3-7 Days",
    },
    "CARE_HEALTH": {
        "portal_name": "Care Health Insurance Provider Portal",
        "tpa_desk": "Care Health Claims Desk",
        "rohini_hospital_id": "8900080247101",
        "settlement_sla": "1h Initial / 3h Final (IRDAI)",
    },
}


def resolve_portal_code(insurer_name: str) -> str:
    lower = (insurer_name or "").lower()
    if "hdfc" in lower:
        return "HDFC_ERGO"
    if "icici" in lower:
        return "ICICI_LOMBARD"
    if "cghs" in lower or "new india" in lower or "mediclaim" in lower:
        return "CGHS_NEW_INDIA"
    if "care" in lower:
        return "CARE_HEALTH"
    return "STAR_HEALTH"


def generate_insurer_autofill_payload(
    *,
    portal_code: str,
    claim_ref: str,
    patient_name: str,
    patient_code: str,
    patient_age: int,
    branch_name: str,
    procedure_type: str,
    lens_tier: str,
    insurer_name: str,
    policy_number_masked: str,
    policy_inception_date: str,
    estimated_total_cost_inr: int,
    estimated_insurer_share_inr: int,
    estimated_patient_oop_inr: int,
    spherical_eq_od: float | None,
    spherical_eq_os: float | None,
    present_docs: List[str],
    missing_docs: List[str],
) -> Dict[str, Any]:
    """Build auto-filled Insurer/TPA portal submission payload ready for HITL forwarding."""
    portal_meta = INSURER_PORTAL_DIRECTORY.get(portal_code, INSURER_PORTAL_DIRECTORY["STAR_HEALTH"])
    is_cataract = "CATARACT" in (procedure_type or "").upper()

    icd10_code = "H25.9 (Age-related Cataract)" if is_cataract else "H52.1 (High Myopia >= ±7.5D)"
    procedure_code = "OPHTH-CAT-PHACO-IOL" if is_cataract else "OPHTH-REF-EXCIMER-7.5D"

    return {
        "portal_code": portal_code,
        "portal_name": portal_meta["portal_name"],
        "tpa_desk": portal_meta["tpa_desk"],
        "hospital_rohini_id": portal_meta["rohini_hospital_id"],
        "hospital_name": branch_name,
        "claim_ref": claim_ref,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "form_fields": {
            "patient_name": patient_name,
            "patient_uhid": patient_code,
            "patient_age_yrs": patient_age,
            "insurer_name": insurer_name,
            "policy_number_masked": policy_number_masked,
            "policy_inception_date": policy_inception_date or "N/A",
            "icd10_diagnosis_code": icd10_code,
            "procedure_package_code": procedure_code,
            "lens_or_platform": lens_tier or "Standard Eye7 Package",
            "spherical_eq_od": f"-{spherical_eq_od:.2f}D" if spherical_eq_od else "N/A",
            "spherical_eq_os": f"-{spherical_eq_os:.2f}D" if spherical_eq_os else "N/A",
            "claimed_total_inr": estimated_total_cost_inr,
            "requested_insurer_approval_inr": estimated_insurer_share_inr,
            "patient_copay_oop_inr": estimated_patient_oop_inr,
        },
        "attached_documents": present_docs,
        "pending_documents": missing_docs,
        "settlement_sla": portal_meta["settlement_sla"],
    }
