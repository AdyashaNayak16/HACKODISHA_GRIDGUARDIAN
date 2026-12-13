from __future__ import annotations

import json
from typing import Any

from agents.llm_client import FeatherlessReasoner
from agents.state import GridGuardianState

_reasoner = FeatherlessReasoner()


def run_diagnosis_agent(state: GridGuardianState) -> dict[str, Any]:
    """Investigate anomalous consumption patterns using Featherless AI + evidence."""
    monitoring = state.get("monitoring_result", {})
    evidence = list(state.get("evidence_refs", []))

    deviation_kw = monitoring.get("deviation_kw", 0.0)
    deviation_pct = monitoring.get("deviation_pct", 0.0)
    timestamp = monitoring.get("timestamp", "")
    meter_id = monitoring.get("meter_id", "MT_156")
    severity = monitoring.get("severity", "warning")

    direction_label = "demand spike" if deviation_kw >= 0 else "unexpected load drop"

    fallback_diagnosis = {
        "root_cause_category": "unscheduled_peak_load" if deviation_kw >= 0 else "sensor_or_equipment_trip",
        "probable_causes": [
            f"Significant {direction_label} of {deviation_kw:+.2f} kW ({deviation_pct:+.1f}%) at {timestamp}.",
            "Possible overlapping HVAC/chiller startup or unscheduled high-draw industrial cycle."
            if deviation_kw >= 0
            else "Possible circuit breaker trip, partial equipment outage, or meter telemetry dropout.",
        ],
        "confidence": 0.78 if severity == "critical" else 0.70,
        "supporting_evidence_ids": [ev["evidence_id"] for ev in evidence],
        "diagnosis_summary": (
            f"{meter_id} experienced a {severity} {direction_label} ({deviation_pct:+.1f}% vs baseline). "
            "Recommend targeted load adjustment or equipment check under operator approval."
        ),
    }

    system_prompt = (
        "You are GridGuardian's Diagnosis Agent for building/grid electricity telemetry (units: kW, "
        "timezone: Portugal local time). Respond ONLY with valid JSON containing keys: "
        "root_cause_category, probable_causes (list of strings), confidence (0..1 float), "
        "supporting_evidence_ids (list of strings), diagnosis_summary (string)."
    )
    user_prompt = json.dumps(
        {
            "monitoring_result": monitoring,
            "evidence_refs": evidence,
        },
        indent=2,
    )

    diagnosis = _reasoner.complete_json(system_prompt, user_prompt, fallback_diagnosis)
    return {"diagnosis_result": diagnosis}
