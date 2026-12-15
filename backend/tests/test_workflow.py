"""LangGraph routing, clinical red-flag escalation, Sunday branch rule & HITL pause/resume tests."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Use isolated SQLite DB for fast unit tests when Postgres isn't targeted
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_carepilot.db")

from app.db import database as db_mod
from app.db.models import Base, Claim, Escalation, Patient
from app.db.seed import seed_database
from app.graph import nodes as nodes_mod
from app.graph import workflow as wf_mod
from app.services.pdf_dossier import generate_claim_dossier_pdf


@pytest.fixture(autouse=True)
def isolated_test_db(tmp_path, monkeypatch):
    test_db_path = tmp_path / "test_eye7.db"
    test_engine = create_engine(f"sqlite:///{test_db_path}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", TestingSession)
    monkeypatch.setattr(nodes_mod, "SessionLocal", TestingSession)

    db = TestingSession()
    try:
        seed_database(db)
    finally:
        db.close()

    # Use in-memory checkpointer for unit tests
    wf_mod._compiled_graph = wf_mod.build_workflow(use_memory_checkpointer=True)
    yield TestingSession


def test_clinical_red_flag_bypasses_booking_and_creates_escalation(isolated_test_db):
    Session = isolated_test_db
    db = Session()
    sunita = db.query(Patient).filter(Patient.name == "Sunita Kapoor").first()
    db.close()

    res = wf_mod.run_carepilot_turn(
        {
            "thread_id": "test_red_flag",
            "patient_id": sunita.id,
            "sender_phone": sunita.phone,
            "channel": "web_sim",
            "user_text": "Doctor saab, meri aankh mein bahut lal aur achanak dhundhla dikh raha hai, severe pain ho raha hai",
            "dpdp_consent": True,
        },
        thread_id="test_red_flag",
    )

    assert res["route"] == "clinical_escalation"
    assert res["red_flag_detected"] is True
    assert "(011) 40 40 40 70" in res["reply_text"]

    db = Session()
    esc = db.query(Escalation).filter(Escalation.patient_id == sunita.id).first()
    assert esc is not None
    assert esc.severity == "CRITICAL"
    assert esc.status == "OPEN"
    db.close()


def test_sunday_booking_routes_to_indirapuram_never_preet_vihar(isolated_test_db):
    Session = isolated_test_db
    db = Session()
    priya = db.query(Patient).filter(Patient.name == "Priya Sharma").first()
    db.close()

    res = wf_mod.run_carepilot_turn(
        {
            "thread_id": "test_sunday_booking",
            "patient_id": priya.id,
            "sender_phone": priya.phone,
            "channel": "web_sim",
            "user_text": "Mujhe Sunday ko LASIK Pentacam slot book karna hai, Preet Vihar ya Indirapuram?",
            "dpdp_consent": True,
        },
        thread_id="test_sunday_booking",
    )

    assert res["route"] == "triage_booking"
    assert "Indirapuram" in res["reply_text"]
    assert res["appointment_id"] is not None


def test_insurance_claim_hitl_pause_and_resume(isolated_test_db):
    Session = isolated_test_db
    db = Session()
    aarav = db.query(Patient).filter(Patient.name == "Aarav Mehta").first()
    db.close()

    res = wf_mod.run_carepilot_turn(
        {
            "thread_id": "test_hitl_thread",
            "patient_id": aarav.id,
            "sender_phone": aarav.phone,
            "channel": "web_sim",
            "user_text": "Check my -8.5D LASIK Star Health insurance eligibility",
            "dpdp_consent": True,
        },
        thread_id="test_hitl_thread",
    )

    assert res["route"] == "insurance_claim"
    assert res.get("interrupted") is True
    assert res["hitl_status"] == "AWAITING_TPA_APPROVAL"
    assert res["claim_id"] is not None

    resumed = wf_mod.resume_carepilot_hitl("test_hitl_thread", approved=True, notes="Verified by TPA Coordinator")
    assert resumed["resumed"] is True
    assert resumed["state"]["hitl_status"] == "APPROVED"


def test_pdf_dossier_generation(isolated_test_db):
    Session = isolated_test_db
    db = Session()
    claim = db.query(Claim).first()
    pdf_bytes = generate_claim_dossier_pdf(
        claim_data={
            "claim_ref": claim.claim_ref,
            "procedure_type": claim.procedure_type,
            "claim_mode": claim.claim_mode,
            "insurer_name": claim.insurer_name,
            "policy_number_masked": claim.policy_number_masked,
            "lens_tier": claim.lens_tier,
            "estimated_total_cost_inr": claim.estimated_total_cost_inr,
            "estimated_insurer_share_inr": claim.estimated_insurer_share_inr,
            "estimated_patient_oop_inr": claim.estimated_patient_oop_inr,
            "eligible": claim.eligible,
            "eligibility_summary": claim.eligibility_summary,
            "readiness_score_pct": claim.readiness_score_pct,
            "status": claim.status,
        },
        patient_data={"name": claim.patient.name, "patient_code": claim.patient.patient_code},
        branch_name="Eye7 Lajpat Nagar",
        documents=[{"doc_type": d.doc_type, "status": d.status, "extracted_summary": d.extracted_summary} for d in claim.documents],
    )
    db.close()
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 1000
