from __future__ import annotations

from typing import Any

from agents.state import GridGuardianState, LaterReading, VerificationResult


def run_verification_agent(state: GridGuardianState) -> dict[str, Any]:
    """Compare later readings (measured or simulated) against expected post-action outcome."""
    monitoring = state.get("monitoring_result", {})
    approval = state.get("approval_decision") or {}
    recommendations = state.get("recommendations", [])
    raw_later = state.get("later_readings", [])

    if state.get("approval_status") == "REJECTED":
        verdict = VerificationResult(
            verification_window_start=monitoring.get("timestamp", ""),
            verification_window_end=monitoring.get("timestamp", ""),
            comparison_rule="Operator rejected action; no post-action verification executed.",
            baseline_expected_kw=float(monitoring.get("expected_consumption_kw", 0.0)),
            target_post_action_kw=float(monitoring.get("expected_consumption_kw", 0.0)),
            observed_avg_kw=float(monitoring.get("actual_consumption_kw", 0.0)),
            reduction_achieved_kw=0.0,
            verdict="SKIPPED",
            contains_simulated_readings=False,
            summary="Recommended action was rejected by the operator; monitoring continues.",
        )
        return {"verification_result": verdict.model_dump(), "status": "COMPLETED"}

    selected_id = approval.get("approved_recommendation_id")
    selected_rec = next(
        (r for r in recommendations if r.get("recommendation_id") == selected_id),
        recommendations[0] if recommendations else {},
    )

    actual_at_anomaly = float(monitoring.get("actual_consumption_kw", 0.0))
    expected_baseline = float(monitoring.get("expected_consumption_kw", 0.0))
    target_reduction = float(selected_rec.get("target_reduction_kw", 0.0))
    target_post_action_kw = round(max(expected_baseline, actual_at_anomaly - target_reduction), 2)

    later_models = [LaterReading(**r) for r in raw_later] if raw_later else []
    if not later_models:
        # Safe simulated fallback when backend has not supplied later readings yet
        simulated_kw = round(expected_baseline * 1.03, 2)
        later_models = [
            LaterReading(
                timestamp=monitoring.get("timestamp", "") + "+15m",
                consumption_kw=simulated_kw,
                is_simulated=True,
            )
        ]

    observed_avg = round(sum(r.consumption_kw for r in later_models) / len(later_models), 2)
    reduction_achieved = round(actual_at_anomaly - observed_avg, 2)
    contains_sim = any(r.is_simulated for r in later_models)

    # Verification rule: RESOLVED if observed_avg <= target_post_action_kw * 1.05
    if observed_avg <= target_post_action_kw * 1.05:
        verdict_label = "RESOLVED"
    elif reduction_achieved > 0:
        verdict_label = "PARTIAL"
    else:
        verdict_label = "UNRESOLVED"

    result = VerificationResult(
        verification_window_start=later_models[0].timestamp,
        verification_window_end=later_models[-1].timestamp,
        comparison_rule="RESOLVED when mean(later_readings) <= target_post_action_kw * 1.05",
        baseline_expected_kw=expected_baseline,
        target_post_action_kw=target_post_action_kw,
        observed_avg_kw=observed_avg,
        reduction_achieved_kw=reduction_achieved,
        verdict=verdict_label,
        contains_simulated_readings=contains_sim,
        summary=(
            f"Verification {verdict_label}: post-action average {observed_avg:.2f} kW vs target "
            f"{target_post_action_kw:.2f} kW (achieved {reduction_achieved:+.2f} kW; "
            f"{'includes simulated readings' if contains_sim else 'measured readings only'})."
        ),
    )

    return {"verification_result": result.model_dump(), "status": "COMPLETED"}
