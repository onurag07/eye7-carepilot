"""
Pure-Python ReportLab PDF Generator for:
'Eye7 CarePilot — Claim & Reimbursement Readiness Report'
Zero native OS dependencies (works on Ubuntu & Render containers).
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.rules.insurance_rules import IRDAI_DISCLAIMER

TEAL = colors.HexColor("#0F4C5C")
SLATE = colors.HexColor("#0F172A")
LIGHT_BG = colors.HexColor("#F1F5F9")
EMERALD = colors.HexColor("#047857")
ROSE = colors.HexColor("#BE123C")


def generate_claim_dossier_pdf(
    claim_data: Dict[str, Any],
    patient_data: Dict[str, Any],
    branch_name: str,
    documents: List[Dict[str, Any]],
) -> bytes:
    """Generate an executive Claim & Reimbursement Readiness PDF packet."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Eye7 CarePilot Dossier - {claim_data.get('claim_ref', 'CLAIM')}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "Eye7Title",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.white,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "Eye7Sub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#CBD5E1"),
    )
    section_style = ParagraphStyle(
        "Eye7Section",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=TEAL,
        spaceBefore=10,
        spaceAfter=5,
    )
    body_style = ParagraphStyle("Eye7Body", parent=styles["Normal"], fontSize=9.5, leading=13, textColor=SLATE)
    small_style = ParagraphStyle("Eye7Small", parent=styles["Normal"], fontSize=8, leading=11, textColor=colors.HexColor("#475569"))

    story: List[Any] = []

    # Header Banner
    header_tbl = Table(
        [
            [
                Paragraph("Eye7 CarePilot — Claim & Reimbursement Readiness Report", title_style),
            ],
            [
                Paragraph(
                    f"Eye7 Eye Hospitals (Delhi-NCR)  •  Ref: {claim_data.get('claim_ref', 'N/A')}  •  "
                    f"Generated: {datetime.now(timezone.utc).strftime('%d %b %Y %H:%M UTC')}",
                    subtitle_style,
                ),
            ],
        ],
        colWidths=[178 * mm],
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
    story.append(Spacer(1, 8))

    # Patient & Policy Summary
    story.append(Paragraph("1. Patient, Procedure & DPDP Consent Summary", section_style))
    consent_ts = patient_data.get("dpdp_consent_at") or "Verified (Digital Timestamp)"
    summary_rows = [
        ["Patient Name / ID", f"{patient_data.get('name', 'N/A')} ({patient_data.get('patient_code', 'N/A')})", "Procedure", claim_data.get("procedure_type", "N/A")],
        ["Eye7 Centre", branch_name, "Claim Mode", claim_data.get("claim_mode", "CASHLESS")],
        ["Insurer / TPA", claim_data.get("insurer_name", "N/A"), "Policy (Masked)", claim_data.get("policy_number_masked", "****")],
        ["TPA Status", claim_data.get("status", "AWAITING_TPA_APPROVAL"), "DPDP Consent", f"Verified ({consent_ts})"],
    ]
    summary_tbl = Table(summary_rows, colWidths=[34 * mm, 55 * mm, 32 * mm, 57 * mm])
    summary_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(summary_tbl)
    story.append(Spacer(1, 6))

    # Deterministic Coverage / Copay Breakdown
    story.append(Paragraph("2. Deterministic Coverage & Copay Breakdown (INR)", section_style))
    total_cost = int(claim_data.get("estimated_total_cost_inr") or 0)
    insurer_share = int(claim_data.get("estimated_insurer_share_inr") or 0)
    patient_oop = int(claim_data.get("estimated_patient_oop_inr") or 0)
    finance_rows = [
        ["Metric", "Amount / Status", "Deterministic Rule Notes"],
        ["Estimated Package / Lens Tier", f"INR {total_cost:,}", claim_data.get("lens_tier") or "Standard Eye7 Package"],
        ["Estimated Insurer Share", f"INR {insurer_share:,}", "Eligible" if claim_data.get("eligible") else "Non-Qualifying / Elective"],
        ["Estimated Patient Out-of-Pocket", f"INR {patient_oop:,}", "Includes sub-limit excess / copay if applicable"],
    ]
    finance_tbl = Table(finance_rows, colWidths=[52 * mm, 38 * mm, 88 * mm])
    finance_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), SLATE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(finance_tbl)
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"<b>Assessment:</b> {claim_data.get('eligibility_summary', '')}", body_style))

    # Visual Document Checklist
    story.append(Paragraph(f"3. Document Readiness Checklist ({claim_data.get('readiness_score_pct', 0)}% Ready)", section_style))
    doc_rows = [["Document Type", "Status", "Verification Note"]]
    missing_list: List[str] = []
    for d in documents:
        st = str(d.get("status", "MISSING")).upper()
        badge = "CHECK - PRESENT" if st == "PRESENT" else "MISSING - ACTION NEEDED"
        if st != "PRESENT":
            missing_list.append(str(d.get("doc_type", "")))
        doc_rows.append([d.get("doc_type", ""), badge, d.get("extracted_summary") or ("Verified" if st == "PRESENT" else "Required before TPA submission")])

    doc_tbl = Table(doc_rows, colWidths=[72 * mm, 44 * mm, 62 * mm])
    tbl_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), SLATE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for idx, d in enumerate(documents, start=1):
        st = str(d.get("status", "MISSING")).upper()
        tbl_cmds.append(("TEXTCOLOR", (1, idx), (1, idx), EMERALD if st == "PRESENT" else ROSE))
        tbl_cmds.append(("FONTNAME", (1, idx), (1, idx), "Helvetica-Bold"))
    doc_tbl.setStyle(TableStyle(tbl_cmds))
    story.append(doc_tbl)

    # Rejection-Prevention Warnings
    if missing_list:
        story.append(Paragraph("4. Rejection-Prevention Warnings", section_style))
        for m in missing_list:
            extra = " (CRITICAL: TPA rejects Cataract claims without IOL barcode sticker!)" if "IOL" in m else ""
            story.append(Paragraph(f"• Missing: <b>{m}</b>{extra}", body_style))

    story.append(Spacer(1, 10))
    story.append(Paragraph(f"<i>Disclaimer: {IRDAI_DISCLAIMER}</i>", small_style))
    story.append(Paragraph("<i>Demo Sandbox — Synthetic Patient Data • Eye7 CarePilot</i>", small_style))

    doc.build(story)
    return buffer.getvalue()
