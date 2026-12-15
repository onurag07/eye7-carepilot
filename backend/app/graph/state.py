"""LangGraph CarePilotState TypedDict & Pydantic structured output schemas."""

from __future__ import annotations

from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class SupervisorRoute(BaseModel):
    """Structured intent classification from LLM fallback when keyword rules are ambiguous."""

    intent: Literal["triage_booking", "insurance_claim", "patient_status"] = Field(
        description="Target specialist agent for the patient query."
    )
    language: Literal["en", "hinglish"] = Field(default="hinglish")
    preferred_day: Optional[str] = Field(default=None)
    preferred_branch: Optional[str] = Field(default=None)
    procedure: Optional[str] = Field(default=None)


class CarePilotState(TypedDict, total=False):
    thread_id: str
    patient_id: int
    sender_phone: str
    channel: str
    user_text: str
    dpdp_consent: bool
    attachment_name: Optional[str]
    attachment_extracted: Optional[Dict[str, Any]]

    route: str  # clinical_escalation | triage_booking | insurance_claim | patient_status
    red_flag_detected: bool
    red_flag_terms: List[str]

    reply_text: str
    quick_replies: List[str]
    claim_id: Optional[int]
    dossier_url: Optional[str]
    escalation_id: Optional[int]
    appointment_id: Optional[int]
    hitl_status: Optional[str]  # AWAITING_TPA_APPROVAL | APPROVED | REJECTED

    messages: Annotated[List[BaseMessage], add_messages]
