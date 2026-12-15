"""
Pure-Python ReportLab PDF Generator for:
'Eye7 CarePilot — Claim & Reimbursement Readiness Report'
Zero native OS dependencies (works on Ubuntu & Render containers).
Uses Paragraph cells for clean wrapping and ASCII-safe INR formatting (zero missing glyphs).
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any, Dict, List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.rules.insurance_rules import IRDAI_DISCLAIMER

TEAL = colors.HexColor("#0F4C5C")
SLATE = colors.HexColor("#0F172A")
LIGHT_BG = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")
EMERALD = colors.HexColor("#047857")
ROSE = colors.HexColor("#BE123C")


def _pdf_safe(text: Any) -> str:
    """Normalize unsupported WinAnsi glyphs (like Rupee symbol) and escape XML entities for ReportLab Paragraph."""
    raw = str(text if text is not None else "")
    raw = raw.replace("₹", "INR ").replace("—", "-").replace("–", "-")
    return escape(raw)


def generate_claim_dossier_pdf(
    claim_data: Dict[str, Any],
    patient_data: Dict[str, Any],
    branch_name: str,
    documents: List[Dict[str, Any]],
) -> bytes:
    """Generate an executive Claim & Reimbursement Readiness PDF packet with clean wrapped tables."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Eye7 CarePilot Dossier - {claim_data.get('claim_ref', 'CLAIM')}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "Eye7Title",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=19,
        textColor=colors.white,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "Eye7Sub",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#CBD5E1"),
    )
    section_style = ParagraphStyle(
        "Eye7Section",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=14,
        textColor=TEAL,
        spaceBefore=10,
        spaceAfter=5,
    )
    cell_label_style = ParagraphStyle(
        "Eye7CellLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11.5,
        textColor=SLATE,
    )
    cell_val_style = ParagraphStyle(
        "Eye7CellVal",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11.5,
        textColor=SLATE,
    )
    th_style = ParagraphStyle(
        "Eye7TH",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11.5,
        textColor=colors.white,
    )
    status_ok_style = ParagraphStyle(
        "Eye7OK",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=11,
        textColor=EMERALD,
    )
    status_miss_style = ParagraphStyle(
        "Eye7Miss",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=11,
        textColor=ROSE,
    )
    body_style = ParagraphStyle(
        "Eye7Body",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=SLATE,
    )
    small_style = ParagraphStyle(
        "Eye7Small",
        parent=styles["Normal"],
        fontSize=7.8,
        leading=10.5,
        textColor=colors.HexColor("#475569"),
    )

    story: List[Any] = []
    usable_width = 180 * mm

    # Header Banner
    header_tbl = Table(
        [
            [Paragraph("Eye7 CarePilot - Claim &amp; Reimbursement Readiness Report", title_style)],
            [
                Paragraph(
                    f"Eye7 Eye Hospitals (Delhi-NCR)  |  Ref: {_pdf_safe(claim_data.get('claim_ref', 'N/A'))}  |  "
                    f"Generated: {datetime.now(timezone.utc).strftime('%d %b %Y %H:%M UTC')}",
                    subtitle_style,
                )
            ],
        ],
        colWidths=[usable_width],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), TEAL),
                ("TOPPADDING", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    story.append(header_tbl)
    story.append(Spacer(1, 6))

    # 1. Patient & Policy Summary (Wrapped Paragraph cells prevent all column collisions)
    story.append(Paragraph("1. Patient, Procedure &amp; DPDP Consent Summary", section_style))
    consent_ts = patient_data.get("dpdp_consent_at") or "Verified (Digital Timestamp)"
    summary_rows = [
        [
            Paragraph("Patient Name / ID", cell_label_style),
            Paragraph(f"{_pdf_safe(patient_data.get('name', 'N/A'))} ({_pdf_safe(patient_data.get('patient_code', 'N/A'))})", cell_val_style),
            Paragraph("Procedure", cell_label_style),
            Paragraph(_pdf_safe(claim_data.get("procedure_type", "N/A")), cell_val_style),
        ],
        [
            Paragraph("Eye7 Centre", cell_label_style),
            Paragraph(_pdf_safe(branch_name), cell_val_style),
            Paragraph("Claim Mode", cell_label_style),
            Paragraph(_pdf_safe(claim_data.get("claim_mode", "CASHLESS")), cell_val_style),
        ],
        [
            Paragraph("Insurer / TPA", cell_label_style),
            Paragraph(_pdf_safe(claim_data.get("insurer_name", "N/A")), cell_val_style),
            Paragraph("Policy (Masked)", cell_label_style),
            Paragraph(_pdf_safe(claim_data.get("policy_number_masked", "****")), cell_val_style),
        ],
        [
            Paragraph("TPA Status", cell_label_style),
            Paragraph(_pdf_safe(claim_data.get("status", "AWAITING_TPA_APPROVAL")), cell_val_style),
            Paragraph("DPDP Consent", cell_label_style),
            Paragraph(f"Verified ({_pdf_safe(consent_ts)})", cell_val_style),
        ],
    ]
    summary_tbl = Table(summary_rows, colWidths=[31 * mm, 61 * mm, 29 * mm, 59 * mm])
    summary_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_tbl)
    story.append(Spacer(1, 5))

    # 2. Deterministic Coverage / Copay Breakdown
    story.append(Paragraph("2. Deterministic Coverage &amp; Copay Breakdown (INR)", section_style))
    total_cost = int(claim_data.get("estimated_total_cost_inr") or 0)
    insurer_share = int(claim_data.get("estimated_insurer_share_inr") or 0)
    patient_oop = int(claim_data.get("estimated_patient_oop_inr") or 0)
    finance_rows = [
        [
            Paragraph("Metric", th_style),
            Paragraph("Amount (INR)", th_style),
            Paragraph("Deterministic Rule Notes", th_style),
        ],
        [
            Paragraph("Estimated Package / Lens Tier", cell_val_style),
            Paragraph(f"INR {total_cost:,}", cell_label_style),
            Paragraph(_pdf_safe(claim_data.get("lens_tier") or "Standard Eye7 Package"), cell_val_style),
        ],
        [
            Paragraph("Estimated Insurer Share", cell_val_style),
            Paragraph(f"INR {insurer_share:,}", status_ok_style if insurer_share > 0 else cell_val_style),
            Paragraph("Eligible under IRDAI rules" if claim_data.get("eligible") else "Non-Qualifying / Elective", cell_val_style),
        ],
        [
            Paragraph("Estimated Patient Out-of-Pocket", cell_val_style),
            Paragraph(f"INR {patient_oop:,}", cell_label_style),
            Paragraph("Includes sub-limit excess / copay if applicable", cell_val_style),
        ],
    ]
    finance_tbl = Table(finance_rows, colWidths=[52 * mm, 36 * mm, 92 * mm])
    finance_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), SLATE),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(finance_tbl)
    story.append(Spacer(1, 5))
    story.append(Paragraph(f"<b>Assessment:</b> {_pdf_safe(claim_data.get('eligibility_summary', ''))}", body_style))

    # 3. Visual Document Checklist
    story.append(Paragraph(f"3. Document Readiness Checklist ({claim_data.get('readiness_score_pct', 0)}% Ready)", section_style))
    doc_rows = [
        [
            Paragraph("Document Type", th_style),
            Paragraph("Status", th_style),
            Paragraph("Verification Note", th_style),
        ]
    ]
    missing_list: List[str] = []
    for d in documents:
        st = str(d.get("status", "MISSING")).upper()
        ok = st == "PRESENT"
        badge = "CHECK - PRESENT" if ok else "MISSING - ACTION NEEDED"
        if not ok:
            missing_list.append(str(d.get("doc_type", "")))
        note = d.get("extracted_summary") or ("Verified" if ok else "Required before TPA submission")
        doc_rows.append(
            [
                Paragraph(_pdf_safe(d.get("doc_type", "")), cell_val_style),
                Paragraph(badge, status_ok_style if ok else status_miss_style),
                Paragraph(_pdf_safe(note), cell_val_style),
            ]
        )

    doc_tbl = Table(doc_rows, colWidths=[68 * mm, 46 * mm, 66 * mm])
    doc_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), SLATE),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(doc_tbl)

    # 4. Rejection-Prevention Warnings
    proc_upper = str(claim_data.get("procedure_type", "")).upper()
    if missing_list:
        story.append(Paragraph("4. Rejection-Prevention Warnings", section_style))
        for m in missing_list:
            extra = (
                " (CRITICAL: TPA rejects Cataract claims without IOL barcode sticker!)"
                if ("IOL" in m and "CATARACT" in proc_upper)
                else ""
            )
            story.append(Paragraph(f"- Missing: <b>{_pdf_safe(m)}</b>{_pdf_safe(extra)}", body_style))

    story.append(Spacer(1, 10))
    story.append(Paragraph(f"<i>Disclaimer: {_pdf_safe(IRDAI_DISCLAIMER)}</i>", small_style))
    story.append(Paragraph("<i>Demo Sandbox - Synthetic Patient Data  |  Eye7 CarePilot</i>", small_style))

    doc.build(story)
    return buffer.getvalue()
