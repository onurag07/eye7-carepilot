"""Web Simulator chat, DPDP-gated file upload, and synthetic sample docs endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Patient
from app.graph.workflow import run_carepilot_turn
from app.rules.pii_guard import check_dpdp_consent
from app.services.ocr_extractor import extract_document_payload
from app.services.sample_docs_gen import ensure_sample_docs

router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    patient_id: Optional[int] = None
    sender_phone: str = "+919811009999"
    patient_name: Optional[str] = None
    text: str
    dpdp_consent: bool = False
    thread_id: Optional[str] = None
    sample_doc_name: Optional[str] = None


def _resolve_or_create_patient(db: Session, req_phone: str, patient_id: Optional[int], name: Optional[str]) -> Patient:
    if patient_id is not None:
        patient = db.query(Patient).filter(Patient.id == patient_id).first()
        if patient:
            return patient
    patient = db.query(Patient).filter(Patient.phone == req_phone).first()
    if patient:
        return patient

    count = db.query(Patient).count() + 101
    new_pt = Patient(
        patient_code=f"EYE7-PT-{count}",
        name=name or f"Walk-In Patient {count}",
        phone=req_phone,
        age=30,
        preferred_language="hinglish",
        dpdp_consent=False,
        current_stage="Enquiry",
        clinical_summary="New WhatsApp enquiry.",
    )
    db.add(new_pt)
    db.commit()
    db.refresh(new_pt)
    return new_pt


@router.post("/chat")
def chat_endpoint(req: ChatRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Run one turn through the CarePilot LangGraph workflow."""
    patient = _resolve_or_create_patient(db, req.sender_phone, req.patient_id, req.patient_name)
    thread_id = req.thread_id or f"sim_{patient.id}"

    attachment_extracted = None
    attachment_name = None
    if req.sample_doc_name:
        docs_map = ensure_sample_docs()
        sample_path = docs_map.get(req.sample_doc_name)
        if not sample_path:
            raise HTTPException(status_code=404, detail="Sample document not found.")
        ok, err_msg = check_dpdp_consent(req.dpdp_consent or patient.dpdp_consent)
        if not ok:
            return {
                "patient_id": patient.id,
                "thread_id": thread_id,
                "route": "dpdp_gate",
                "reply_text": err_msg,
                "quick_replies": ["I Consent (DPDP Act)"],
                "red_flag_detected": False,
            }
        attachment_name = req.sample_doc_name
        attachment_extracted = extract_document_payload(sample_path.read_bytes(), attachment_name, "application/pdf")

    if req.dpdp_consent and not patient.dpdp_consent:
        patient.dpdp_consent = True
        patient.dpdp_consent_at = datetime.now(timezone.utc)
        db.commit()

    result = run_carepilot_turn(
        {
            "thread_id": thread_id,
            "patient_id": patient.id,
            "sender_phone": patient.phone,
            "channel": "web_sim",
            "user_text": req.text,
            "dpdp_consent": bool(req.dpdp_consent or patient.dpdp_consent),
            "attachment_name": attachment_name,
            "attachment_extracted": attachment_extracted,
        },
        thread_id=thread_id,
    )

    return {
        "patient_id": patient.id,
        "patient_name": patient.name,
        "thread_id": thread_id,
        "route": result.get("route"),
        "red_flag_detected": bool(result.get("red_flag_detected")),
        "reply_text": result.get("reply_text", ""),
        "quick_replies": result.get("quick_replies", []),
        "claim_id": result.get("claim_id"),
        "dossier_url": result.get("dossier_url"),
        "escalation_id": result.get("escalation_id"),
        "appointment_id": result.get("appointment_id"),
        "hitl_status": result.get("hitl_status"),
    }


@router.post("/chat/upload")
async def chat_upload_endpoint(
    file: UploadFile = File(...),
    patient_id: Optional[int] = Form(None),
    sender_phone: str = Form("+919811009999"),
    dpdp_consent: bool = Form(False),
    text: str = Form("Please audit my uploaded prescription / insurance policy."),
    thread_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Upload a real PDF or image prescription/policy (enforces DPDP consent)."""
    patient = _resolve_or_create_patient(db, sender_phone, patient_id, None)
    tid = thread_id or f"sim_{patient.id}"

    ok, err_msg = check_dpdp_consent(dpdp_consent or patient.dpdp_consent)
    if not ok:
        return {
            "patient_id": patient.id,
            "thread_id": tid,
            "route": "dpdp_gate",
            "reply_text": err_msg,
            "quick_replies": ["I Consent (DPDP Act)"],
            "red_flag_detected": False,
        }

    file_bytes = await file.read()
    extracted = extract_document_payload(file_bytes, file.filename or "upload.pdf", file.content_type or "application/pdf")

    result = run_carepilot_turn(
        {
            "thread_id": tid,
            "patient_id": patient.id,
            "sender_phone": patient.phone,
            "channel": "web_sim",
            "user_text": text,
            "dpdp_consent": True,
            "attachment_name": file.filename,
            "attachment_extracted": extracted,
        },
        thread_id=tid,
    )
    return {
        "patient_id": patient.id,
        "patient_name": patient.name,
        "thread_id": tid,
        "route": result.get("route"),
        "red_flag_detected": bool(result.get("red_flag_detected")),
        "reply_text": result.get("reply_text", ""),
        "quick_replies": result.get("quick_replies", []),
        "claim_id": result.get("claim_id"),
        "dossier_url": result.get("dossier_url"),
        "extracted": extracted,
    }


@router.get("/sample-docs/{filename}")
def download_sample_doc(filename: str):
    """Download one of the 2 synthetic sample PDFs."""
    docs_map = ensure_sample_docs()
    path = docs_map.get(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Sample document not found.")
    return FileResponse(path, media_type="application/pdf", filename=filename)
