from __future__ import annotations

import os
from typing import Any

from agents.state import EvidenceRef, GridGuardianState, MLModelOutput


def _compute_is_anomaly(ml: MLModelOutput) -> bool:
    if ml.is_anomaly is not None:
        return ml.is_anomaly
    if ml.score_direction == "lower_is_anomalous":
        return ml.anomaly_score < ml.anomaly_threshold
    return ml.anomaly_score > ml.anomaly_threshold


def run_monitoring_agent(state: GridGuardianState) -> dict[str, Any]:
    """Evaluate incoming meter reading and ML output for demand anomalies."""
    raw_ml = state.get("ml_input")
    if not raw_ml:
        raise ValueError("Missing 'ml_input' in graph state.")

    ml = MLModelOutput(**raw_ml)
    is_anomaly = _compute_is_anomaly(ml)

    deviation_kw = round(ml.actual_consumption_kw - ml.expected_consumption_kw, 3)
    deviation_pct = (
        round((deviation_kw / ml.expected_consumption_kw) * 100.0, 2)
        if ml.expected_consumption_kw > 0
        else 0.0
    )

    if not is_anomaly:
        severity = "normal"
    elif abs(deviation_pct) >= 35.0:
        severity = "critical"
    else:
        severity = "warning"

    evidence = [
        EvidenceRef(
            evidence_id=f"ev_reading_{ml.meter_id}_{ml.timestamp}",
            source="meter_reading",
            timestamp=ml.timestamp,
            metric="actual_consumption_kw",
            value=ml.actual_consumption_kw,
            note=f"Measured load on {ml.meter_id} in kW (Portugal local time).",
        ).model_dump(),
        EvidenceRef(
            evidence_id=f"ev_baseline_{ml.meter_id}_{ml.timestamp}",
            source="forecast_baseline",
            timestamp=ml.timestamp,
            metric="expected_consumption_kw",
            value=ml.expected_consumption_kw,
            note=f"Expected load from {ml.model_version}; deviation is {deviation_kw:+.2f} kW ({deviation_pct:+.1f}%).",
        ).model_dump(),
        EvidenceRef(
            evidence_id=f"ev_score_{ml.meter_id}_{ml.timestamp}",
            source="ml_model",
            timestamp=ml.timestamp,
            metric="anomaly_score",
            value=ml.anomaly_score,
            note=(
                f"Direction={ml.score_direction}, threshold={ml.anomaly_threshold}, "
                f"is_anomaly={is_anomaly}."
            ),
        ).model_dump(),
    ]

    monitoring_result = {
        "meter_id": ml.meter_id,
        "timestamp": ml.timestamp,
        "actual_consumption_kw": ml.actual_consumption_kw,
        "expected_consumption_kw": ml.expected_consumption_kw,
        "deviation_kw": deviation_kw,
        "deviation_pct": deviation_pct,
        "anomaly_score": ml.anomaly_score,
        "is_anomaly": is_anomaly,
        "severity": severity,
        "summary": (
            f"Anomaly detected ({severity}) on {ml.meter_id}: {ml.actual_consumption_kw:.2f} kW "
            f"vs expected {ml.expected_consumption_kw:.2f} kW ({deviation_pct:+.1f}%)."
            if is_anomaly
            else f"Normal operation on {ml.meter_id}: {ml.actual_consumption_kw:.2f} kW "
            f"within expected range ({ml.expected_consumption_kw:.2f} kW)."
        ),
    }

    return {
        "meter_id": ml.meter_id,
        "unit": "kW",
        "timezone": os.getenv("GRIDGUARDIAN_TIMEZONE", "Europe/Lisbon"),
        "monitoring_result": monitoring_result,
        "evidence_refs": evidence,
        "approval_status": "PENDING" if is_anomaly else "NOT_REQUIRED",
    }
