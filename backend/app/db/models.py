"""SQLAlchemy 2.0 ORM models for Eye7 CarePilot."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    city_zone: Mapped[str] = mapped_column(String(80), nullable=False)
    is_flagship: Mapped[bool] = mapped_column(Boolean, default=False)
    timings: Mapped[str] = mapped_column(String(120), nullable=False)
    open_days: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["Mon","Tue",...,"Sat"]
    closed_days: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["Sun"] or ["Fri"]
    specialties: Mapped[list] = mapped_column(JSON, default=list)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    helpline: Mapped[str] = mapped_column(String(40), default="(011) 40 40 40 70")

    doctors: Mapped[List["Doctor"]] = relationship("Doctor", back_populates="branch", cascade="all, delete-orphan")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    designation: Mapped[str] = mapped_column(String(140), nullable=False)
    specialty: Mapped[str] = mapped_column(String(120), nullable=False)
    available_slots: Mapped[list] = mapped_column(JSON, default=list)

    branch: Mapped["Branch"] = relationship("Branch", back_populates="doctors")


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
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
    claim_ref: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True)
    procedure_type: Mapped[str] = mapped_column(String(64), nullable=False)  # LASIK | CATARACT
    claim_mode: Mapped[str] = mapped_column(String(32), default="CASHLESS")  # CASHLESS | REIMBURSEMENT | SELF_PAY_EMI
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
    status: Mapped[str] = mapped_column(String(32), default="MISSING")  # PRESENT | MISSING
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
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), default="CRITICAL")
    symptoms: Mapped[str] = mapped_column(Text, nullable=False)
    triage_summary: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_doctor: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="OPEN")  # OPEN | ACKNOWLEDGED | RESOLVED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="escalations")
    branch: Mapped[Optional["Branch"]] = relationship("Branch")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(80), nullable=False)
    sender: Mapped[str] = mapped_column(String(24), nullable=False)  # patient | bot | staff_push
    channel: Mapped[str] = mapped_column(String(32), default="web_sim")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    quick_replies: Mapped[list] = mapped_column(JSON, default=list)
    dossier_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    red_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    attachment_label: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StaffUser(Base):
    __tablename__ = "staff_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)  # TPA_COORDINATOR | ON_CALL_MD | ADMIN
    branch_code: Mapped[str] = mapped_column(String(40), default="LAJPAT_NAGAR")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
