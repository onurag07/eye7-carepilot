"""Unit tests for deterministic IRDAI LASIK, Cataract, 7-Doc Audit, SLA & PII Guard."""

from datetime import date, datetime, timedelta, timezone

from app.rules.insurance_rules import (
    IRDAI_DISCLAIMER,
    audit_claim_documents,
    compute_spherical_equivalent,
    evaluate_cataract_estimate,
    evaluate_lasik_eligibility,
    evaluate_sla_status,
)
from app.rules.pii_guard import check_dpdp_consent, mask_pii


def test_lasik_spherical_equivalent_boundary():
    assert compute_spherical_equivalent(-7.0, -1.0) == 7.5
    assert compute_spherical_equivalent(-3.5, 0.0) == 3.5

    # -8.5D Aarav Mehta -> Eligible
    elig = evaluate_lasik_eligibility(
        sphere_od=-8.5,
        sphere_os=-8.25,
        policy_inception_date=(date.today() - timedelta(days=365 * 3)).isoformat(),
    )
    assert elig["eligible"] is True
    assert elig["claim_mode"] == "CASHLESS"
    assert elig["estimated_insurer_share_inr"] > 0
    assert elig["disclaimer"] == IRDAI_DISCLAIMER

    # -3.5D Priya Sharma -> Non-qualifying -> 0% EMI fallback attached
    non_elig = evaluate_lasik_eligibility(
        sphere_od=-3.5,
        sphere_os=-3.25,
        policy_inception_date=(date.today() - timedelta(days=365 * 2)).isoformat(),
    )
    assert non_elig["eligible"] is False
    assert non_elig["claim_mode"] == "SELF_PAY_EMI"
    assert len(non_elig["emi_options"]) == 3


def test_lasik_alternative_qualifying_criteria():
    # Even with -4.0D, eye injury qualifies if waiting period cleared
    res = evaluate_lasik_eligibility(
        sphere_od=-4.0,
        injury_or_accident=True,
        policy_inception_date=(date.today() - timedelta(days=365 * 3)).isoformat(),
    )
    assert res["eligible"] is True


def test_cataract_waiting_period_and_sublimit_copay():
    # Waiting period NOT cleared (12 months < 24 months)
    wait_fail = evaluate_cataract_estimate(
        policy_inception_date=(date.today() - timedelta(days=365)).isoformat(),
        lens_tier="STANDARD_MONOFOCAL",
        insurer_sub_limit_inr=50000,
    )
    assert wait_fail["waiting_cleared"] is False
    assert wait_fail["estimated_insurer_share_inr"] == 0
    assert wait_fail["estimated_patient_oop_inr"] == 40000

    # Ramesh Verma: 5 yrs active, Multifocal ₹1,15,000 vs ₹50,000 sub-limit
    ramesh = evaluate_cataract_estimate(
        policy_inception_date=(date.today() - timedelta(days=365 * 5)).isoformat(),
        lens_tier="PREMIUM_MULTIFOCAL",
        insurer_sub_limit_inr=50000,
    )
    assert ramesh["waiting_cleared"] is True
    assert ramesh["estimated_insurer_share_inr"] == 50000
    assert ramesh["estimated_patient_oop_inr"] == 65000


def test_audit_claim_documents_missing_iol_sticker():
    present = [
        "Doctor Consultation & Prescription",
        "Diagnostic Scans (Pentacam / OCT / A-Scan)",
        "Hospital Discharge Summary",
        "Itemized Final Bill & Payment Receipts",
        "TPA Claim Form Part A & B",
        "Cancelled Cheque & KYC",
    ]
    audit = audit_claim_documents("CATARACT", present)
    assert audit["readiness_score_pct"] == 86
    assert "IOL Lens Sticker & Invoice" in audit["missing_docs"]
    assert any("IOL Lens Sticker" in alert for alert in audit["rejection_risk_alerts"])


def test_irdai_sla_watchdog_and_pii_guard():
    now = datetime.now(timezone.utc)
    approaching = evaluate_sla_status(now + timedelta(minutes=15), "INITIAL_CASHLESS_1H", now=now)
    assert approaching["status"] == "APPROACHING"
    assert approaching["alert"] is True

    masked = mask_pii("Aadhaar 1234 5678 9012, PAN ABCDE1234F, Phone +919811001101")
    assert "1234 5678 9012" not in masked
    assert "ABCDE1234F" not in masked
    assert "9811001101" not in masked

    ok, _ = check_dpdp_consent(False)
    assert ok is False
