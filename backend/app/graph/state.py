"""LangGraph CarePilotState TypedDict & Pydantic structured NLU extraction schemas."""

from __future__ import annotations

from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class TurnNLUExtraction(BaseModel):
    """Structured NLU & slot extraction for multi-turn WhatsApp/Simulator conversations."""

    intent: Literal["greeting", "triage_booking", "insurance_claim", "patient_status"] = Field(
        default="greeting",
        description="Primary intent of the patient's latest message.",
    )
    language: Literal["en", "hinglish"] = Field(default="hinglish")
    procedure: Optional[Literal["LASIK", "CATARACT", "RETINA", "GENERAL"]] = Field(default=None)
    preferred_day: Optional[str] = Field(default=None)
    preferred_branch: Optional[
        Literal["LAJPAT_NAGAR", "DARYAGANJ", "JANAKPURI", "PREET_VIHAR", "INDIRAPURAM", "SHAHEEN_BAGH"]
    ] = Field(default=None)
    preferred_slot: Optional[str] = Field(default=None)
    patient_name: Optional[str] = Field(default=None)
    has_health_policy: Optional[bool] = Field(default=None)
    insurer_name: Optional[str] = Field(default=None)
    policy_number: Optional[str] = Field(default=None)
    policy_inception_date: Optional[str] = Field(default=None)
    eye_power_dioptres: Optional[float] = Field(default=None)
    lens_tier: Optional[Literal["STANDARD_MONOFOCAL", "TORIC", "PREMIUM_MULTIFOCAL"]] = Field(default=None)
    conversational_reply: Optional[str] = Field(
        default=None,
        description="Natural, empathetic Hinglish/English reply acknowledging the user's message.",
    )


class CarePilotState(TypedDict, total=False):
    thread_id: str
    tenant_id: int
    tenant_slug: str
    patient_id: int
    sender_phone: str
    channel: str
    user_text: str
    dpdp_consent: bool
    attachment_name: Optional[str]
    attachment_extracted: Optional[Dict[str, Any]]

    slots: Dict[str, Any]
    pending_stage: Optional[str]  # booking | insurance_policy | insurance_docs | none

    route: str  # clinical_escalation | greeting | triage_booking | insurance_claim | patient_status
    red_flag_detected: bool
    red_flag_terms: List[str]

    reply_text: str
    quick_replies: List[str]
    claim_id: Optional[int]
    dossier_url: Optional[str]
    escalation_id: Optional[int]
    appointment_id: Optional[int]
    hitl_status: Optional[str]

    messages: Annotated[List[BaseMessage], add_messages]
