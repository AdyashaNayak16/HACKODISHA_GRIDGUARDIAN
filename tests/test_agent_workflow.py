from __future__ import annotations

from agents import get_run_state, resume_analysis_run, start_analysis_run


def test_normal_flow_completes_without_pause():
    res = start_analysis_run(
        {
            "meter_id": "MT_156",
            "timestamp": "2014-03-11 12:00:00",
            "actual_kw": 125.9,
            "expected_kw": 117.0,
            "anomaly_score": 8.9,
            "is_anomaly": False,
        },
        run_id="test_normal_001",
    )
    assert res["status"] == "COMPLETED"
    assert res["monitoring_result"]["is_anomaly"] is False
    assert res["approval_status"] == "NOT_REQUIRED"


def test_anomaly_pauses_then_resumes_and_verifies():
    paused = start_analysis_run(
        {
            "meter_id": "MT_156",
            "timestamp": "2014-10-15T14:30:00+01:00",
            "actual_kw": 172.0,
            "expected_kw": 117.0,
            "anomaly_score": 55.0,
            "is_anomaly": True,
        },
        run_id="test_anom_001",
    )
    assert paused["status"] == "PAUSED_FOR_APPROVAL"
    assert len(paused["recommendations"]) >= 1
    rec_id = paused["recommendations"][0]["recommendation_id"]

    state_check = get_run_state("test_anom_001")
    assert state_check["status"] == "PAUSED_FOR_APPROVAL"

    completed = resume_analysis_run(
        run_id="test_anom_001",
        approval_decision={
            "decision": "APPROVED",
            "approved_recommendation_id": rec_id,
            "operator_id": "tester",
        },
        later_readings=[
            {"timestamp": "2014-10-15T14:45:00+01:00", "consumption_kw": 98.0, "is_simulated": True},
            {"timestamp": "2014-10-15T15:00:00+01:00", "consumption_kw": 93.0, "is_simulated": True},
        ],
    )
    assert completed["status"] == "COMPLETED"
    assert completed["verification_result"]["verdict"] == "RESOLVED"
    assert completed["verification_result"]["contains_simulated_readings"] is True

    # Single-resume guard: cannot resume an already completed run
    second_resume = resume_analysis_run(
        run_id="test_anom_001",
        approval_decision={"decision": "APPROVED"},
    )
    assert second_resume["status"] == "FAILED"


def test_failed_run_on_missing_input():
    failed = start_analysis_run({}, run_id="test_fail_001")
    assert failed["status"] == "FAILED"
    assert "Missing 'ml_input'" in failed["error"]
