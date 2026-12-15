"""LangGraph multi-turn slot-filling, clinical red-flag escalation, HITL autofill & WhatsApp push tests."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_carepilot.db")

from app.db import database as db_mod
from app.db.models import Base, ChatMessage, Claim, Escalation, Patient
from app.db.seed import seed_database
from app.graph import nodes as nodes_mod
from app.graph import workflow as wf_mod
from app.main import app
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

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[db_mod.get_db] = override_get_db
    db = TestingSession()
    try:
        seed_database(db)
    finally:
        db.close()

    wf_mod._compiled_graph = wf_mod.build_workflow(use_memory_checkpointer=True)
    yield TestingSession
    app.dependency_overrides.clear()


def test_greeting_and_multi_turn_missing_info_booking(isolated_test_db):
    Session = isolated_test_db
    db = Session()
    aarav = db.query(Patient).filter(Patient.name == "Aarav Mehta").first()
    db.close()

    # Turn 1: Greeting does NOT auto-book
    g = wf_mod.run_carepilot_turn(
        {
            "thread_id": "multi_turn_1",
            "patient_id": aarav.id,
            "sender_phone": aarav.phone,
            "channel": "web_sim",
            "user_text": "Hi",
            "dpdp_consent": True,
        },
        thread_id="multi_turn_1",
    )
    assert g["route"] == "greeting"
    assert g.get("appointment_id") is None

    # Turn 2: Partial request asks for missing day & branch
    partial = wf_mod.run_carepilot_turn(
        {
            "thread_id": "multi_turn_1",
            "patient_id": aarav.id,
            "sender_phone": aarav.phone,
            "channel": "web_sim",
            "user_text": "I want to book a LASIK checkup",
            "dpdp_consent": True,
        },
        thread_id="multi_turn_1",
    )
    assert partial["route"] == "triage_booking"
    assert partial.get("appointment_id") is None
    assert "missing details" in partial["reply_text"].lower()

    # Turn 3: Providing missing day + branch books slot AND asks about health insurance
    complete = wf_mod.run_carepilot_turn(
        {
            "thread_id": "multi_turn_1",
            "patient_id": aarav.id,
            "sender_phone": aarav.phone,
            "channel": "web_sim",
            "user_text": "Sunday at Indirapuram",
            "dpdp_consent": True,
        },
        thread_id="multi_turn_1",
    )
    assert complete["appointment_id"] is not None
    assert "Indirapuram" in complete["reply_text"]
    assert "Health Insurance" in complete["reply_text"]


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


def _staff_auth_headers(client: TestClient) -> dict[str, str]:
    login = client.post("/api/auth/login", json={"email": "tpa@eye7.in", "password": "Eye7@2026"})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_staff_auth_gate_and_doc_toggle(isolated_test_db):
    client = TestClient(app)

    # Unauthenticated staff endpoints must return 401
    assert client.get("/api/dashboard/summary").status_code == 401
    assert client.get("/api/claims/1/dossier.pdf").status_code == 401
    assert client.post("/api/claims/1/hitl", json={"decision": "FORWARD_TO_INSURER"}).status_code == 401

    # Public patient switcher & WhatsApp chat still work for frontend patients
    pub = client.get("/api/patients/public")
    assert pub.status_code == 200
    assert len(pub.json()["patients"]) == 4

    # Login as TPA Coordinator -> 200 OK
    headers = _staff_auth_headers(client)
    dash = client.get("/api/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    claims = dash.json()["claims"]
    ramesh_claim = next(c for c in claims if c["procedure_type"] == "CATARACT")
    missing_iol = next(d for d in ramesh_claim["documents"] if "IOL" in d["doc_type"])
    assert missing_iol["status"] == "MISSING"

    # Toggle missing IOL sticker to PRESENT -> readiness hits 100%
    tog = client.post(f"/api/claims/{ramesh_claim['id']}/docs/{missing_iol['id']}/toggle", headers=headers)
    assert tog.status_code == 200
    assert tog.json()["doc_status"] == "PRESENT"
    assert tog.json()["readiness_score_pct"] == 100


def test_insurance_claim_hitl_autofill_forward_and_whatsapp_push(isolated_test_db):
    Session = isolated_test_db
    db = Session()
    aarav = db.query(Patient).filter(Patient.name == "Aarav Mehta").first()
    claim = db.query(Claim).filter(Claim.patient_id == aarav.id).first()
    db.close()

    client = TestClient(app)
    headers = _staff_auth_headers(client)
    fwd = client.post(
        f"/api/claims/{claim.id}/hitl",
        headers=headers,
        json={
            "decision": "FORWARD_TO_INSURER",
            "insurer_portal": "STAR_HEALTH",
            "tpa_notes": "Verified & forwarded autofill.",
        },
    )
    assert fwd.status_code == 200
    body = fwd.json()
    assert body["status"] == "FORWARDED_TO_INSURER"
    assert body["autofill_payload"]["portal_code"] == "STAR_HEALTH"
    assert body["autofill_payload"]["form_fields"]["patient_name"] == "Aarav Mehta"

    settled = client.post(
        f"/api/claims/{claim.id}/hitl",
        headers=headers,
        json={"decision": "CLAIM_SETTLED", "insurer_portal": "STAR_HEALTH"},
    )
    assert settled.status_code == 200
    assert settled.json()["status"] == "CLAIM_SETTLED"

    hist = client.get(f"/api/chat/history/{aarav.id}").json()
    staff_msgs = [m for m in hist["messages"] if m["sender"] == "staff_push"]
    assert len(staff_msgs) == 2
    assert "auto-filled claim packet" in staff_msgs[0]["text"]
    assert "SETTLE" in staff_msgs[1]["text"]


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
