"""LangGraph StateGraph + PostgresSaver checkpointer + HITL interrupt handling."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.db.database import get_pg_pool
from app.graph.nodes import (
    clinical_escalation_node,
    greeting_node,
    insurance_claim_agent,
    patient_status_agent,
    supervisor_node,
    triage_booking_agent,
)
from app.graph.state import CarePilotState

logger = logging.getLogger(__name__)

_compiled_graph = None
_checkpointer = None


def _route_from_supervisor(state: CarePilotState) -> str:
    return state.get("route", "triage_booking")


def build_workflow(use_memory_checkpointer: bool = False):
    """Build and compile the Eye7 CarePilot LangGraph StateGraph."""
    global _checkpointer

    builder = StateGraph(CarePilotState)
    builder.add_node("supervisor", supervisor_node)
    builder.add_node("greeting", greeting_node)
    builder.add_node("clinical_escalation", clinical_escalation_node)
    builder.add_node("triage_booking", triage_booking_agent)
    builder.add_node("insurance_claim", insurance_claim_agent)
    builder.add_node("patient_status", patient_status_agent)

    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {
            "greeting": "greeting",
            "clinical_escalation": "clinical_escalation",
            "triage_booking": "triage_booking",
            "insurance_claim": "insurance_claim",
            "patient_status": "patient_status",
        },
    )
    builder.add_edge("greeting", END)
    builder.add_edge("clinical_escalation", END)
    builder.add_edge("triage_booking", END)
    builder.add_edge("insurance_claim", END)
    builder.add_edge("patient_status", END)

    checkpointer = None
    if not use_memory_checkpointer:
        pool = get_pg_pool()
        if pool is not None:
            try:
                from langgraph.checkpoint.postgres import PostgresSaver

                pg_saver = PostgresSaver(pool)
                pg_saver.setup()
                checkpointer = pg_saver
            except Exception as exc:
                logger.warning("PostgresSaver setup failed (%s); using MemorySaver fallback.", exc)

    if checkpointer is None:
        checkpointer = MemorySaver()

    _checkpointer = checkpointer
    return builder.compile(checkpointer=checkpointer)


def get_carepilot_graph():
    """Return singleton compiled LangGraph instance."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_workflow()
    return _compiled_graph


def run_carepilot_turn(initial_state: Dict[str, Any], thread_id: str) -> Dict[str, Any]:
    """
    Execute one turn of CarePilotStateGraph.
    Gracefully handles LangGraph HITL interrupt() so the API returns the patient-facing
    acknowledgment & dossier URL while the graph stays paused at AWAITING_TPA_APPROVAL.
    """
    graph = get_carepilot_graph()
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke(initial_state, config=config)

    # When interrupt() fires inside insurance_claim_agent, read the latest checkpointed values
    if "__interrupt__" in result:
        snapshot = graph.get_state(config)
        values = dict(snapshot.values) if snapshot and snapshot.values else dict(result)
        # Ensure patient-facing reply is populated even if node paused mid-return
        if not values.get("reply_text"):
            intr = result["__interrupt__"][0].value if result["__interrupt__"] else {}
            claim_ref = intr.get("claim_ref", "CLM-EYE7")
            claim_id = intr.get("claim_id")
            readiness = intr.get("readiness_score_pct", 0)
            values["claim_id"] = claim_id
            if claim_id:
                from app.services.auth import create_dossier_access_token

                values["dossier_url"] = f"/api/claims/{claim_id}/dossier.pdf?access_token={create_dossier_access_token(claim_id)}"
            else:
                values["dossier_url"] = None
            values["hitl_status"] = "AWAITING_TPA_APPROVAL"
            values["reply_text"] = (
                f"**Insurance Pre-Check Complete ({claim_ref})**\n"
                f"• **Document Readiness:** {readiness}%\n"
                "• **Status:** Paused at HITL gate — awaiting **Eye7 TPA Coordinator** review & approval.\n"
                "• You can download your Claim Readiness PDF below."
            )
            values["quick_replies"] = ["Download Claim Dossier PDF", "View My 7-Stage Status"]
        values["interrupted"] = True
        return values

    return result


def resume_carepilot_hitl(
    thread_id: str,
    approved: bool,
    notes: str = "",
    decision: Optional[str] = None,
) -> Dict[str, Any]:
    """Resume an interrupted LangGraph thread after Staff TPA HITL decision."""
    graph = get_carepilot_graph()
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = graph.get_state(config)
    if not snapshot or not snapshot.next:
        return {"resumed": False, "reason": "No paused HITL checkpoint for thread."}
    result = graph.invoke(
        Command(resume={"approved": approved, "decision": decision, "notes": notes}),
        config=config,
    )
    return {"resumed": True, "state": result}
