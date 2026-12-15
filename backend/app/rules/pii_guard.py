"""DPDP Act 2023 readiness: PII regex masking before external LLM calls & consent helpers."""

from __future__ import annotations

import re
from typing import Tuple

AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b")
POLICY_RE = re.compile(
    r"\b(?:POL|STAR|HDFC|ICICI|CGHS|CARE|MED)[A-Z0-9/-]{5,18}\b",
    re.IGNORECASE,
)


def mask_pii(text: str) -> str:
    """Redact Aadhaar, PAN, Indian mobile numbers, and policy IDs before external LLM calls."""
    if not text:
        return ""
    masked = AADHAAR_RE.sub("[AADHAAR_REDACTED]", text)
    masked = PAN_RE.sub("[PAN_REDACTED]", masked)
    masked = PHONE_RE.sub("[PHONE_REDACTED]", masked)
    masked = POLICY_RE.sub("[POLICY_REDACTED]", masked)
    return masked


def mask_policy_number(policy_number: str) -> str:
    """Return last-4 visible policy identifier for staff UI and PDF dossiers."""
    cleaned = (policy_number or "").strip()
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * max(4, len(cleaned) - 4)}{cleaned[-4:]}"


def check_dpdp_consent(consent_given: bool) -> Tuple[bool, str]:
    """Enforce explicit DPDP Act consent before processing uploaded medical/policy files."""
    if consent_given:
        return True, "DPDP Act consent verified."
    return (
        False,
        "DPDP Privacy Notice: Prescription aur Insurance Policy scan karne se pehle aapki explicit consent zaroori hai. "
        "Please tap 'I Consent (DPDP Act)' to proceed.",
    )
