"""Generate 2 realistic synthetic sample PDFs in backend/sample_docs/ for instant demo uploads."""

from __future__ import annotations

from pathlib import Path
from typing import List

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

SAMPLE_DOCS_DIR = Path(__file__).resolve().parents[2] / "sample_docs"


def _write_simple_pdf(dest: Path, title: str, lines: List[str]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(dest), pagesize=A4)
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Heading1"]), Spacer(1, 10)]
    for line in lines:
        story.append(Paragraph(line, styles["Normal"]))
        story.append(Spacer(1, 6))
    doc.build(story)


def ensure_sample_docs() -> dict[str, Path]:
    """Create the 2 synthetic sample PDFs if they do not already exist."""
    lasik_pdf = SAMPLE_DOCS_DIR / "lasik_aarav_star_health.pdf"
    cataract_pdf = SAMPLE_DOCS_DIR / "cataract_ramesh_discharge.pdf"

    if not lasik_pdf.exists():
        _write_simple_pdf(
            lasik_pdf,
            "Eye7 Synthetic Sample — Refraction Rx & Star Health Policy",
            [
                "Patient: Aarav Mehta (Synthetic Demo Record)",
                "Diagnosis: High Myopia — Right Eye (OD): -8.50D, Left Eye (OS): -8.25D",
                "Recommended Procedure: WaveLight Plus InnovEyes / LASIK",
                "Insurer: Star Health & Allied Insurance | Policy No: STAR-DEL-2022-8842",
                "Policy Inception Date: 2022-05-15 (Active 3+ years)",
                "Attached Documents: Doctor Consultation & Prescription, Diagnostic Scans (Pentacam), TPA Claim Form Part A & B, Cancelled Cheque & KYC",
            ],
        )

    if not cataract_pdf.exists():
        _write_simple_pdf(
            cataract_pdf,
            "Eye7 Synthetic Sample — Cataract Discharge Summary (Missing IOL Sticker)",
            [
                "Patient: Ramesh Verma (Age 64, Synthetic Demo Record)",
                "Procedure: Right Eye AI-LenSx Cataract + Premium Multifocal IOL",
                "Insurer: CGHS / New India Mediclaim | Policy No: CGHS-DEL-2020-9921",
                "Policy Inception Date: 2020-04-10",
                "Attached Documents: Doctor Consultation & Prescription, Diagnostic Scans (A-Scan), Hospital Discharge Summary, Itemized Final Bill & Payment Receipts, TPA Claim Form Part A & B, Cancelled Cheque & KYC",
                "Note: Missing IOL Lens Sticker & Invoice in current packet.",
            ],
        )

    return {
        "lasik_aarav_star_health.pdf": lasik_pdf,
        "cataract_ramesh_discharge.pdf": cataract_pdf,
    }
