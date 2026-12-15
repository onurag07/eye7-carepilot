"""SQLAlchemy 2.0 ORM models for Multi-Tenant CarePilot + Super Admin Control Plane."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


DEFAULT_FEATURE_FLAGS = {
    "enable_whatsapp_bot": True,
    "enable_tpa_api": True,
    "enable_ocr_vision": True,
    "enable_hms_webhooks": True,
}

DEFAULT_PRICING = {
    "lasik_packages": [
        {"name": "Contoura Vision (Blade-Free)", "total_inr": 95000, "emi_12m_inr": 7917},
        {"name": "SILK / Flapless Lenticule", "total_inr": 115000, "emi_12m_inr": 9584},
        {"name": "WaveLight Plus InnovEyes", "total_inr": 125000, "emi_12m_inr": 10417},
    ],
    "cataract_tiers": {
        "STANDARD_MONOFOCAL": {"min_inr": 35000, "max_inr": 45000, "typical_inr": 40000},
        "TORIC": {"min_inr": 65000, "max_inr": 85000, "typical_inr": 75000},
        "PREMIUM_MULTIFOCAL": {"min_inr": 95000, "max_inr": 135000, "typical_inr": 115000},
    },
}

PLAN_QUOTA_DEFAULTS = {
    "PILOT": 500,
    "GROWTH": 5000,
    "ENTERPRISE": 50000,
}


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    tagline: Mapped[str] = mapped_column(String(200), default="Ophthalmology Triage & IRDAI TPA Co-Pilot")
    helpline: Mapped[str] = mapped_column(String(40), default="(011) 40 40 40 70")
    city: Mapped[str] = mapped_column(String(80), default="Delhi-NCR")
    primary_color: Mapped[str] = mapped_column(String(20), default="#0F4C5C")
    accent_color: Mapped[str] = mapped_column(String(20), default="#0D9488")

    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")  # ACTIVE | TRIAL | SUSPENDED
    plan_tier: Mapped[str] = mapped_column(String(24), default="PILOT")  # PILOT | GROWTH | ENTERPRISE
    ai_calls_limit: Mapped[int] = mapped_column(Integer, default=500)
    ai_calls_used: Mapped[int] = mapped_column(Integer, default=0)
    feature_flags_json: Mapped[dict] = mapped_column(JSON, default=lambda: dict(DEFAULT_FEATURE_FLAGS))
    pricing_json: Mapped[dict] = mapped_column(JSON, default=lambda: dict(DEFAULT_PRICING))

    api_key_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    api_key_prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    hms_webhook_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    hms_webhook_secret: Mapped[str] = mapped_column(String(128), nullable=False)
    contact_email: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    branches: Mapped[List["Branch"]] = relationship("Branch", back_populates="tenant", cascade="all, delete-orphan")


class SuperAdmin(Base):
    __tablename__ = "super_admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), default="Platform Super Admin")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SuperAdminAuditLog(Base):
    __tablename__ = "super_admin_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admin_email: Mapped[str] = mapped_column(String(140), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_tenant_slug: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AIUsageLog(Base):
    __tablename__ = "ai_usage_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    endpoint_or_node: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_used: Mapped[str] = mapped_column(String(40), default="deterministic")
    model_used: Mapped[str] = mapped_column(String(80), default="rules-engine")
    est_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tenant: Mapped["Tenant"] = relationship("Tenant")


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_url: Mapped[str] = mapped_column(String(255), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    signature_hmac: Mapped[str] = mapped_column(String(128), nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(32), default="DELIVERED")  # DELIVERED | FAILED | PENDING
    http_status: Mapped[int] = mapped_column(Integer, default=200)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tenant: Mapped["Tenant"] = relationship("Tenant")


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_branch_tenant_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    city_zone: Mapped[str] = mapped_column(String(80), nullable=False)
    is_flagship: Mapped[bool] = mapped_column(Boolean, default=False)
    timings: Mapped[str] = mapped_column(String(120), nullable=False)
    open_days: Mapped[list] = mapped_column(JSON, default=list)
    closed_days: Mapped[list] = mapped_column(JSON, default=list)
    specialties: Mapped[list] = mapped_column(JSON, default=list)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    helpline: Mapped[str] = mapped_column(String(40), default="(011) 40 40 40 70")

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="branches")
    doctors: Mapped[List["Doctor"]] = relationship("Doctor", back_populates="branch", cascade="all, delete-orphan")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    designation: Mapped[str] = mapped_column(String(140), nullable=False)
    specialty: Mapped[str] = mapped_column(String(120), nullable=False)
    available_slots: Mapped[list] = mapped_column(JSON, default=list)

    branch: Mapped["Branch"] = relationship("Branch", back_populates="doctors")


class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = (UniqueConstraint("tenant_id", "phone", name="uq_patient_tenant_phone"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    age: Mapped[int] = mapped_column(Integer, default=35)
    preferred_language: Mapped[str] = mapped_column(String(20), default="hinglish")
    dpdp_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    dpdp_consent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    current_stage: Mapped[str] = mapped_column(String(64), default="Enquiry")
    clinical_summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    appointments: Mapped[List["Appointment"]] = relationship(
        "Appointment", back_populates="patient", cascade="all, delete-orphan"
    )
    claims: Mapped[List["Claim"]] = relationship("Claim", back_populates="patient", cascade="all, delete-orphan")
    status_events: Mapped[List["StatusEvent"]] = relationship(
        "StatusEvent", back_populates="patient", cascade="all, delete-orphan", order_by="StatusEvent.created_at"
    )
    escalations: Mapped[List["Escalation"]] = relationship(
        "Escalation", back_populates="patient", cascade="all, delete-orphan"
    )


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False)
    doctor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    procedure: Mapped[str] = mapped_column(String(120), nullable=False)
    scheduled_day: Mapped[str] = mapped_column(String(40), nullable=False)
    scheduled_slot: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="Scheduled")
    pre_op_instructions: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="appointments")
    branch: Mapped["Branch"] = relationship("Branch")
    doctor: Mapped[Optional["Doctor"]] = relationship("Doctor")


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    claim_ref: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True)
    procedure_type: Mapped[str] = mapped_column(String(64), nullable=False)
    claim_mode: Mapped[str] = mapped_column(String(32), default="CASHLESS")
    insurer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_number_masked: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_inception_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    spherical_eq_od: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    spherical_eq_os: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lens_tier: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    estimated_total_cost_inr: Mapped[int] = mapped_column(Integer, default=0)
    estimated_insurer_share_inr: Mapped[int] = mapped_column(Integer, default=0)
    estimated_patient_oop_inr: Mapped[int] = mapped_column(Integer, default=0)

    eligible: Mapped[bool] = mapped_column(Boolean, default=False)
    eligibility_summary: Mapped[str] = mapped_column(Text, default="")
    readiness_score_pct: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(40), default="AWAITING_TPA_APPROVAL")
    sla_type: Mapped[str] = mapped_column(String(40), default="INITIAL_CASHLESS_1H")
    sla_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    tpa_notes: Mapped[str] = mapped_column(Text, default="")
    insurer_portal_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    autofill_payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    forwarded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    settled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    thread_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="claims")
    branch: Mapped[Optional["Branch"]] = relationship("Branch")
    documents: Mapped[List["ClaimDoc"]] = relationship(
        "ClaimDoc", back_populates="claim", cascade="all, delete-orphan"
    )


class ClaimDoc(Base):
    __tablename__ = "claim_docs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="MISSING")
    extracted_summary: Mapped[str] = mapped_column(Text, default="")
    uploaded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    claim: Mapped["Claim"] = relationship("Claim", back_populates="documents")


class StatusEvent(Base):
    __tablename__ = "status_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(64), default="CarePilot AI")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="status_events")


class Escalation(Base):
    __tablename__ = "escalations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), default="CRITICAL")
    symptoms: Mapped[str] = mapped_column(Text, nullable=False)
    triage_summary: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_doctor: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="escalations")
    branch: Mapped[Optional["Branch"]] = relationship("Branch")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(80), nullable=False)
    sender: Mapped[str] = mapped_column(String(24), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="web_sim")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    quick_replies: Mapped[list] = mapped_column(JSON, default=list)
    dossier_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    red_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    attachment_label: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    template_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    template_params_json: Mapped[list] = mapped_column(JSON, default=list)
    delivery_status: Mapped[str] = mapped_column(String(24), default="DELIVERED")  # SENT | DELIVERED | READ
    wa_message_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    route: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WhatsAppTemplate(Base):
    __tablename__ = "whatsapp_templates"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_wa_tpl_tenant_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="UTILITY")  # UTILITY | MARKETING | AUTHENTICATION
    language: Mapped[str] = mapped_column(String(16), default="en")
    trigger_event: Mapped[str] = mapped_column(String(64), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    variables_json: Mapped[list] = mapped_column(JSON, default=list)
    buttons_json: Mapped[list] = mapped_column(JSON, default=list)
    sequence_order: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    meta_status: Mapped[str] = mapped_column(String(24), default="APPROVED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tenant: Mapped["Tenant"] = relationship("Tenant")


class StaffUser(Base):
    __tablename__ = "staff_users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_staff_tenant_email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(120), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    branch_code: Mapped[str] = mapped_column(String(40), default="LAJPAT_NAGAR")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
