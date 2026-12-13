from __future__ import annotations

import json
import uuid
from typing import Any

from agents.llm_client import FeatherlessReasoner
from agents.state import GridGuardianState, Recommendation

_reasoner = FeatherlessReasoner()


def run_optimization_agent(state: GridGuardianState) -> dict[str, Any]:
    """Propose safe, simulated load or usage adjustments requiring human approval."""
    monitoring = state.get("monitoring_result", {})
    diagnosis = state.get("diagnosis_result", {})
    raw_deviation_kw = float(monitoring.get("deviation_kw", 0.0))
    deviation_kw = abs(raw_deviation_kw)
    meter_id = monitoring.get("meter_id", "MT_156")

    rec_1_kw = round(max(5.0, deviation_kw * 0.65), 2)
    rec_2_kw = round(max(3.0, deviation_kw * 0.35), 2)

    if raw_deviation_kw < 0:
        fallback_recs = [
            Recommendation(
                recommendation_id=f"rec_{uuid.uuid4().hex[:8]}",
                title=f"Inspect feeder/breaker & meter telemetry on {meter_id}",
                action_type="equipment_inspection",
                target_reduction_kw=0.0,
                estimated_cost_impact="Prevents unmonitored outage or billing/telemetry loss",
                risk_level="medium",
                requires_approval=True,
                rationale=(
                    f"{meter_id} dropped {deviation_kw:.2f} kW below expected baseline; "
                    "recommend operator-approved circuit & sensor health check."
                ),
            ).model_dump(),
            Recommendation(
                recommendation_id=f"rec_{uuid.uuid4().hex[:8]}",
                title=f"Verify backup power / transfer switch state for {meter_id}",
                action_type="equipment_inspection",
                target_reduction_kw=0.0,
                estimated_cost_impact="Reduces downtime risk",
                risk_level="low",
                requires_approval=True,
                rationale="Confirms whether load shifted to an alternate feed or tripped.",
            ).model_dump(),
        ]
    else:
        fallback_recs = [
            Recommendation(
                recommendation_id=f"rec_{uuid.uuid4().hex[:8]}",
                title=f"Temporarily shed non-critical HVAC/aux load on {meter_id}",
                action_type="load_shedding",
                target_reduction_kw=rec_1_kw,
                estimated_cost_impact="Saves ~12-18% peak demand charge during window",
                risk_level="low",
                requires_approval=True,
                rationale=(
                    f"Targets {rec_1_kw} kW reduction to bring {meter_id} back toward expected baseline "
                    "without interrupting critical circuits."
                ),
            ).model_dump(),
            Recommendation(
                recommendation_id=f"rec_{uuid.uuid4().hex[:8]}",
                title=f"Shift flexible batch/charging load on {meter_id} by 2 hours",
                action_type="shift_flexible_load",
                target_reduction_kw=rec_2_kw,
                estimated_cost_impact="Neutral energy volume; reduces peak tariff exposure",
                risk_level="low",
                requires_approval=True,
                rationale="Defers discretionary consumption until post-peak forecast window.",
            ).model_dump(),
        ]

    system_prompt = (
        "You are GridGuardian's Optimization Agent. Propose 2 safe simulated recommendations "
        "(no direct physical hardware control). Return JSON: {'recommendations': [...]}. "
        "Each item must have: recommendation_id, title, action_type "
        "(load_shedding|hvac_setpoint|shift_flexible_load|equipment_inspection), "
        "target_reduction_kw (float), estimated_cost_impact (str), risk_level (low|medium|high), "
        "requires_approval (true), rationale (str)."
    )
    user_prompt = json.dumps(
        {
            "monitoring_result": monitoring,
            "diagnosis_result": diagnosis,
        },
        indent=2,
    )

    llm_out = _reasoner.complete_json(
        system_prompt,
        user_prompt,
        {"recommendations": fallback_recs},
    )

    raw_recs = llm_out.get("recommendations", fallback_recs)
    validated_recs: list[dict[str, Any]] = []
    for item in raw_recs:
        try:
            item.setdefault("recommendation_id", f"rec_{uuid.uuid4().hex[:8]}")
            item["requires_approval"] = True
            validated_recs.append(Recommendation(**item).model_dump())
        except Exception:
            continue

    if not validated_recs:
        validated_recs = fallback_recs

    return {"recommendations": validated_recs}
