from __future__ import annotations

import uuid
from typing import Any, Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from agents.diagnosis_agent import run_diagnosis_agent
from agents.monitoring_agent import run_monitoring_agent
from agents.optimization_agent import run_optimization_agent
from agents.state import ApprovalDecision, GridGuardianState
from agents.verification_agent import run_verification_agent

_CHECKPOINTER = MemorySaver()


def _route_after_monitoring(state: GridGuardianState) -> Literal["diagnose", "complete_normal"]:
    if state.get("monitoring_result", {}).get("is_anomaly"):
        return "diagnose"
    return "complete_normal"


def _complete_normal_node(state: GridGuardianState) -> dict[str, Any]:
    return {"status": "COMPLETED", "verification_result": None}


def _human_approval_node(state: GridGuardianState) -> dict[str, Any]:
    """Pause execution via LangGraph interrupt() until operator approves or rejects."""
    payload = {
        "run_id": state.get("run_id"),
        "meter_id": state.get("meter_id"),
        "monitoring_result": state.get("monitoring_result"),
        "diagnosis_result": state.get("diagnosis_result"),
        "recommendations": state.get("recommendations", []),
        "prompt": "Approve or reject a recommended load adjustment before verification.",
    }
    decision_raw = interrupt(payload)
    decision = ApprovalDecision(**decision_raw)
    return {
        "approval_status": decision.decision,
        "approval_decision": decision.model_dump(),
        "status": "RUNNING",
    }


def build_gridguardian_graph():
    builder = StateGraph(GridGuardianState)
    builder.add_node("monitor", run_monitoring_agent)
    builder.add_node("complete_normal", _complete_normal_node)
    builder.add_node("diagnose", run_diagnosis_agent)
    builder.add_node("optimize", run_optimization_agent)
    builder.add_node("human_approval", _human_approval_node)
    builder.add_node("verify", run_verification_agent)

    builder.add_edge(START, "monitor")
    builder.add_conditional_edges(
        "monitor",
        _route_after_monitoring,
        {
            "diagnose": "diagnose",
            "complete_normal": "complete_normal",
        },
    )
    builder.add_edge("complete_normal", END)
    builder.add_edge("diagnose", "optimize")
    builder.add_edge("optimize", "human_approval")
    builder.add_edge("human_approval", "verify")
    builder.add_edge("verify", END)

    return builder.compile(checkpointer=_CHECKPOINTER)


GRAPH = build_gridguardian_graph()


def _format_output(run_id: str, result: dict[str, Any]) -> dict[str, Any]:
    interrupted = "__interrupt__" in result and bool(result["__interrupt__"])
    status = "PAUSED_FOR_APPROVAL" if interrupted else result.get("status", "COMPLETED")
    return {
        "run_id": run_id,
        "status": status,
        "meter_id": result.get("meter_id"),
        "unit": result.get("unit", "kW"),
        "timezone": result.get("timezone", "Europe/Lisbon"),
        "monitoring_result": result.get("monitoring_result"),
        "diagnosis_result": result.get("diagnosis_result"),
        "evidence_refs": result.get("evidence_refs", []),
        "recommendations": result.get("recommendations", []),
        "approval_status": result.get("approval_status"),
        "approval_decision": result.get("approval_decision"),
        "verification_result": result.get("verification_result"),
        "error": result.get("error"),
        "retry_count": result.get("retry_count", 0),
    }


def start_analysis_run(
    ml_input: dict[str, Any],
    run_id: str | None = None,
    max_retries: int = 1,
) -> dict[str, Any]:
    """Entry point for Member 3 (Backend) to start a GridGuardian agent run."""
    assigned_run_id = run_id or f"run_{uuid.uuid4().hex[:10]}"
    config = {"configurable": {"thread_id": assigned_run_id}}

    attempts = 0
    last_error: str | None = None
    while attempts <= max_retries:
        try:
            initial_state: GridGuardianState = {
                "run_id": assigned_run_id,
                "ml_input": ml_input,
                "status": "RUNNING",
                "retry_count": attempts,
                "error": None,
            }
            result = GRAPH.invoke(initial_state, config=config)
            return _format_output(assigned_run_id, result)
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            attempts += 1

    return {
        "run_id": assigned_run_id,
        "status": "FAILED",
        "error": last_error or "Unknown graph execution error",
        "retry_count": attempts - 1,
    }


def resume_analysis_run(
    run_id: str,
    approval_decision: dict[str, Any],
    later_readings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Resume a paused run once with operator approval/rejection and optional later readings."""
    config = {"configurable": {"thread_id": run_id}}
    snapshot = GRAPH.get_state(config)
    if not snapshot or not snapshot.values:
        return {
            "run_id": run_id,
            "status": "FAILED",
            "error": f"RunNotFoundError: No checkpoint found for run_id={run_id}",
        }
    if not snapshot.next:
        return {
            "run_id": run_id,
            "status": "FAILED",
            "error": f"InvalidResumeError: Run {run_id} is not paused for approval.",
        }

    if later_readings is not None:
        GRAPH.update_state(config, {"later_readings": later_readings})

    try:
        result = GRAPH.invoke(Command(resume=approval_decision), config=config)
        return _format_output(run_id, result)
    except Exception as exc:
        return {
            "run_id": run_id,
            "status": "FAILED",
            "error": f"{type(exc).__name__}: {exc}",
        }


def get_run_state(run_id: str) -> dict[str, Any]:
    """Inspect current checkpointed state for a run_id."""
    config = {"configurable": {"thread_id": run_id}}
    snapshot = GRAPH.get_state(config)
    if not snapshot or not snapshot.values:
        return {"run_id": run_id, "status": "NOT_FOUND", "error": "Unknown run_id"}
    values = dict(snapshot.values)
    if snapshot.next:
        values["status"] = "PAUSED_FOR_APPROVAL"
    return _format_output(run_id, values)
