"""Comprehensive Super Admin Control Plane, Multi-Tenant Isolation, Quota & Security Tests."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_super_admin.db")

from app.config import get_settings
from app.db import database as db_mod
from app.db.models import Base, SuperAdminAuditLog, Tenant
from app.db.seed import EYE7_SEED_API_KEY, VISIONPLUS_SEED_API_KEY, seed_database
from app.graph import nodes as nodes_mod
from app.graph import workflow as wf_mod
from app.main import app


@pytest.fixture(autouse=True)
def isolated_sa_db(tmp_path, monkeypatch):
    test_db_path = tmp_path / "test_sa.db"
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


def _login_super_admin(client: TestClient) -> dict[str, str]:
    settings = get_settings()
    resp = client.post(
        "/api/super-admin/auth/login",
        json={"email": settings.SUPER_ADMIN_EMAIL, "password": settings.SUPER_ADMIN_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_super_admin_auth_isolation_and_overview():
    client = TestClient(app)

    # Unauthenticated requests rejected with 401
    assert client.get("/api/super-admin/tenants").status_code == 401
    assert client.get("/api/super-admin/overview").status_code == 401

    # Clinic staff token must NOT grant access to Super Admin endpoints
    staff_login = client.post("/api/auth/login", json={"email": "tpa@eye7.in", "password": "Eye7@2026"})
    assert staff_login.status_code == 200
    staff_tok = staff_login.json()["access_token"]
    assert client.get("/api/super-admin/tenants", headers={"Authorization": f"Bearer {staff_tok}"}).status_code == 401

    # Valid Super Admin login -> overview works
    sa_headers = _login_super_admin(client)
    me = client.get("/api/super-admin/auth/me", headers=sa_headers)
    assert me.status_code == 200
    assert me.json()["admin"]["role"] == "super_admin"

    ov = client.get("/api/super-admin/overview", headers=sa_headers)
    assert ov.status_code == 200
    assert ov.json()["metrics"]["total_tenants"] == 2


def test_onboard_tenant_one_time_key_and_audit_log(isolated_sa_db):
    client = TestClient(app)
    sa_headers = _login_super_admin(client)

    res = client.post(
        "/api/super-admin/tenants",
        headers=sa_headers,
        json={
            "name": "Apex Eye Hospital Jaipur",
            "slug": "apex-eye-jaipur",
            "city": "Jaipur",
            "helpline": "(0141) 27 00 900",
            "plan_tier": "GROWTH",
            "branches": [
                {"code": "MALVIYA_NAGAR", "name": "Apex Eye Malviya Nagar", "is_flagship": True}
            ],
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    raw_key = body["raw_api_key"]
    assert raw_key.startswith("cp_live_apex")
    assert body["demo_url"] == "/?clinic=apex-eye-jaipur"

    # Stored hash != raw key, and audit log recorded
    Session = isolated_sa_db
    db = Session()
    t = db.query(Tenant).filter(Tenant.slug == "apex-eye-jaipur").first()
    assert t is not None
    assert t.api_key_hash != raw_key
    assert len(t.api_key_hash) == 64
    audit = db.query(SuperAdminAuditLog).filter(SuperAdminAuditLog.action == "TENANT_CREATED").first()
    assert audit is not None
    assert audit.target_tenant_slug == "apex-eye-jaipur"
    db.close()

    # New tenant works immediately with X-API-Key & ?clinic=apex-eye-jaipur
    tpa = client.post(
        "/api/v1/tpa/evaluate-lasik",
        headers={"X-Tenant-Slug": "apex-eye-jaipur", "X-API-Key": raw_key},
        json={"sphere_od": -8.5, "policy_inception_date": "2022-01-01"},
    )
    assert tpa.status_code == 200
    assert tpa.json()["eligible"] is True

    branding = client.get("/api/tenant/branding?clinic=apex-eye-jaipur")
    assert branding.status_code == 200
    assert branding.json()["name"] == "Apex Eye Hospital Jaipur"


def test_suspend_reactivate_key_rotation_and_quota_enforcement():
    client = TestClient(app)
    sa_headers = _login_super_admin(client)

    tenants = client.get("/api/super-admin/tenants", headers=sa_headers).json()["tenants"]
    vp = next(t for t in tenants if t["slug"] == "vision-plus-noida")

    # 1. Suspend vision-plus-noida -> TPA & Chat return 403
    susp = client.post(
        f"/api/super-admin/tenants/{vp['id']}/status",
        headers=sa_headers,
        json={"status": "SUSPENDED", "reason": "Billing hold"},
    )
    assert susp.status_code == 200
    assert susp.json()["tenant"]["status"] == "SUSPENDED"

    tpa_403 = client.post(
        "/api/v1/tpa/evaluate-lasik",
        headers={"X-Tenant-Slug": "vision-plus-noida", "X-API-Key": VISIONPLUS_SEED_API_KEY},
        json={"sphere_od": -8.5},
    )
    assert tpa_403.status_code == 403
    assert tpa_403.json()["detail"] == "Tenant account is suspended"

    chat_403 = client.post(
        "/api/chat",
        headers={"X-Tenant-Slug": "vision-plus-noida"},
        json={"text": "Hi", "dpdp_consent": True},
    )
    assert chat_403.status_code == 403

    # 2. Reactivate -> returns 200
    act = client.post(
        f"/api/super-admin/tenants/{vp['id']}/status",
        headers=sa_headers,
        json={"status": "ACTIVE", "reason": "Payment cleared"},
    )
    assert act.status_code == 200
    tpa_200 = client.post(
        "/api/v1/tpa/evaluate-lasik",
        headers={"X-Tenant-Slug": "vision-plus-noida", "X-API-Key": VISIONPLUS_SEED_API_KEY},
        json={"sphere_od": -8.5, "policy_inception_date": "2022-01-01"},
    )
    assert tpa_200.status_code == 200

    # 3. Rotate API Key -> old key fails (401), new key succeeds (200)
    rot = client.post(f"/api/super-admin/tenants/{vp['id']}/rotate-api-key", headers=sa_headers)
    assert rot.status_code == 200
    new_key = rot.json()["raw_api_key"]

    old_fail = client.post(
        "/api/v1/tpa/evaluate-lasik",
        headers={"X-Tenant-Slug": "vision-plus-noida", "X-API-Key": VISIONPLUS_SEED_API_KEY},
        json={"sphere_od": -8.5},
    )
    assert old_fail.status_code == 401

    new_ok = client.post(
        "/api/v1/tpa/evaluate-lasik",
        headers={"X-Tenant-Slug": "vision-plus-noida", "X-API-Key": new_key},
        json={"sphere_od": -8.5, "policy_inception_date": "2022-01-01"},
    )
    assert new_ok.status_code == 200

    # 4. Exceed AI Quota -> returns 429; reset-quota restores 200
    client.patch(
        f"/api/super-admin/tenants/{vp['id']}",
        headers=sa_headers,
        json={"ai_calls_limit": 1},
    )
    # After previous calls, ai_calls_used >= 1 -> next call returns 429
    quota_429 = client.post(
        "/api/v1/tpa/evaluate-lasik",
        headers={"X-Tenant-Slug": "vision-plus-noida", "X-API-Key": new_key},
        json={"sphere_od": -8.5},
    )
    assert quota_429.status_code == 429

    client.post(f"/api/super-admin/tenants/{vp['id']}/reset-quota", headers=sa_headers)
    after_reset = client.post(
        "/api/v1/tpa/evaluate-lasik",
        headers={"X-Tenant-Slug": "vision-plus-noida", "X-API-Key": new_key},
        json={"sphere_od": -8.5, "policy_inception_date": "2022-01-01"},
    )
    assert after_reset.status_code == 200


def test_cross_tenant_isolation_eye7_vs_vision_plus():
    client = TestClient(app)

    eye7_pts = client.get("/api/patients/public?clinic=eye7").json()["patients"]
    vp_pts = client.get("/api/patients/public?clinic=vision-plus-noida").json()["patients"]

    assert any(p["name"] == "Aarav Mehta" for p in eye7_pts)
    assert all(p["name"] != "Aarav Mehta" for p in vp_pts)
    assert any(p["name"] == "Karan Malhotra" for p in vp_pts)

    # Eye7 API key works for eye7, fails for vision-plus-noida
    ok = client.post(
        "/api/v1/tpa/audit-docs",
        headers={"X-Tenant-Slug": "eye7", "X-API-Key": EYE7_SEED_API_KEY},
        json={"procedure_type": "CATARACT", "present_doc_types": ["Doctor Consultation & Prescription"]},
    )
    assert ok.status_code == 200
    bad = client.post(
        "/api/v1/tpa/audit-docs",
        headers={"X-Tenant-Slug": "vision-plus-noida", "X-API-Key": EYE7_SEED_API_KEY},
        json={"procedure_type": "CATARACT", "present_doc_types": ["Doctor Consultation & Prescription"]},
    )
    assert bad.status_code == 401
