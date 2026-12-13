from __future__ import annotations

import os
from typing import Any, Literal, TypedDict
from pydantic import AliasChoices, BaseModel, Field


class MLModelOutput(BaseModel):
    """Normalized ML output passed from Member 1/3 into Member 2 agents."""

    meter_id: str = Field(default="MT_156", description="Meter identifier from dataset")
    timestamp: str = Field(..., description="Timestamp in Portugal local time (Europe/Lisbon)")
    actual_consumption_kw: float = Field(
        ...,
        validation_alias=AliasChoices("actual_kw", "actual_consumption_kw"),
        description="Measured electricity consumption in kW",
    )
    expected_consumption_kw: float = Field(
        ...,
        validation_alias=AliasChoices("expected_kw", "expected_consumption_kw"),
        description="Expected/baseline consumption in kW",
    )
    forecast_horizon_steps: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Upcoming forecast points [{timestamp, predicted_kw}]",
    )
    anomaly_score: float = Field(..., description="Raw anomaly score from ML model")
    anomaly_threshold: float = Field(
        default_factory=lambda: float(os.getenv("ANOMALY_THRESHOLD", "44.0")),
        description="Threshold from ML_README.md (44 kW)",
    )
    score_direction: Literal["lower_is_anomalous", "higher_is_anomalous"] = Field(
        default_factory=lambda: os.getenv("ANOMALY_SCORE_DIRECTION", "higher_is_anomalous"),
        description="Aligns with ML_README.md score direction (higher = more anomalous)",
    )
    is_anomaly: bool | None = Field(
        default=None,
        description="Optional pre-computed boolean; computed if omitted",
    )
    model_version: str = Field(default="gridguardian_forecast_v1", description="Artifact version")


class EvidenceRef(BaseModel):
    evidence_id: str
    source: Literal["ml_model", "meter_reading", "forecast_baseline", "historical_pattern"]
    timestamp: str
    metric: str
    value: Any
    note: str


class Recommendation(BaseModel):
    recommendation_id: str
    title: str
    action_type: Literal["load_shedding", "hvac_setpoint", "shift_flexible_load", "equipment_inspection"]
    target_reduction_kw: float
    estimated_cost_impact: str
    risk_level: Literal["low", "medium", "high"]
    requires_approval: bool = True
    rationale: str


class ApprovalDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    approved_recommendation_id: str | None = None
    operator_id: str = "operator_demo"
    operator_note: str = ""
    decided_at: str | None = None


class LaterReading(BaseModel):
    timestamp: str
    consumption_kw: float
    is_simulated: bool = True


class VerificationResult(BaseModel):
    verification_window_start: str
    verification_window_end: str
    comparison_rule: str
    baseline_expected_kw: float
    target_post_action_kw: float
    observed_avg_kw: float
    reduction_achieved_kw: float
    verdict: Literal["RESOLVED", "PARTIAL", "UNRESOLVED", "SKIPPED"]
    contains_simulated_readings: bool
    summary: str


class GridGuardianState(TypedDict, total=False):
    run_id: str
    meter_id: str
    unit: str
    timezone: str
    ml_input: dict[str, Any]
    monitoring_result: dict[str, Any]
    diagnosis_result: dict[str, Any]
    evidence_refs: list[dict[str, Any]]
    recommendations: list[dict[str, Any]]
    approval_status: Literal["NOT_REQUIRED", "PENDING", "APPROVED", "REJECTED"]
    approval_decision: dict[str, Any] | None
    later_readings: list[dict[str, Any]]
    verification_result: dict[str, Any] | None
    status: Literal["RUNNING", "PAUSED_FOR_APPROVAL", "COMPLETED", "FAILED"]
    error: str | None
    retry_count: int
