"""Translate replay reports into Member 2's kW workflow and persist its outputs."""
from datetime import datetime, timedelta

from agents.agent_graph import GRAPH, resume_analysis_run, start_analysis_run
from backend.integrations import demo, meter
from backend.services.buildings import reading_window


class WorkflowError(Exception):
    pass


def investigate(run_id, dataset, interval, report):
    model = report["model"]
    if dataset == demo.DATASET["id"]:
        # A one-hour interval has the same numeric kWh and mean kW.
        model["timestamp"] = demo.reading(interval)["start"]
        inputs = dict(actual_kw=model["actual_kwh"], expected_kw=model["expected_kwh"],
                      anomaly_score=abs(model["actual_kwh"] - model["expected_kwh"]),
                      anomaly_threshold=25, is_anomaly=model["flagged"], meter_id="campus-main")
    else:
        if model["is_anomaly"] is None:
            return report
        inputs = dict(actual_kw=model["actual_kw"], expected_kw=model["expected_kw"],
                      anomaly_score=model["anomaly_score"], is_anomaly=model["is_anomaly"],
                      anomaly_threshold=model.get("threshold_kw", 44),
                      meter_id="MT_156" if dataset == meter.DATASET_ID else "private-meter")
    inputs.update(timestamp=model["timestamp"], model_version=report["provider"],
                  timezone="Europe/Lisbon" if dataset == meter.DATASET_ID else "UTC",
                  score_direction="higher_is_anomalous")
    try:
        workflow = start_analysis_run(inputs, run_id=run_id, max_retries=0)
    finally:
        GRAPH.checkpointer.delete_thread(run_id)
    if workflow["status"] == "FAILED":
        raise WorkflowError()
    workflow["timezone"] = inputs["timezone"]
    if inputs["timezone"] == "UTC":
        for item in workflow["evidence_refs"]:
            item["note"] = item["note"].replace("Portugal local time", "UTC")
    options = workflow["recommendations"]
    diagnosis = workflow["diagnosis_result"] or {}
    report.update(agent_provider="langgraph", workflow=workflow, evidence_interval=interval,
                  diagnosis=diagnosis.get("diagnosis_summary") or workflow["monitoring_result"]["summary"],
                  recommendation=options[0]["title"] if options else None)
    return report


def follow_up(db, run):
    start = run["interval"] + 1
    dataset = run["dataset_id"]
    if dataset == demo.DATASET["id"]:
        timestamp = datetime.fromisoformat(run["report"]["model"]["timestamp"])
        return [{"timestamp": (timestamp + timedelta(hours=i)).isoformat(),
                 "consumption_kw": value, "is_simulated": True}
                for i, value in enumerate([94, 92, 91, 90], start=1)]
    rows = (meter.readings(start, 16) if dataset == meter.DATASET_ID
            else reading_window(db, dataset, start, 16))
    if len(rows) < 16:
        return []
    return [{"timestamp": r["timestamp"], "consumption_kw": r["kw"], "is_simulated": False}
            for r in rows]


def resume_saved_run(saved, decision, readings):
    # MemorySaver is process-local. Rebuild only the approval boundary from the
    # saved report so a restart cannot change the proposed actions or their IDs.
    run_id = saved["run_id"]
    config = {"configurable": {"thread_id": run_id}}
    state = dict(saved, status="RUNNING", approval_status="PENDING",
                 approval_decision=None, later_readings=readings)
    try:
        GRAPH.update_state(config, state, as_node="optimize")
        GRAPH.invoke(None, config=config)
        result = resume_analysis_run(run_id, decision)
    finally:
        GRAPH.checkpointer.delete_thread(run_id)
    if result["status"] != "COMPLETED":
        raise WorkflowError()
    verification = result["verification_result"]
    monitoring = result["monitoring_result"]
    if decision["decision"] == "APPROVED" and monitoring["deviation_kw"] < 0:
        # The supplied verifier uses a reduction target, which would falsely
        # mark a persistent load drop as resolved. Report recovery separately.
        expected = monitoring["expected_consumption_kw"]
        gap = abs(verification["observed_avg_kw"] - expected)
        if gap <= expected * 0.05:
            verdict = "RESOLVED"
        elif gap < abs(monitoring["deviation_kw"]):
            verdict = "PARTIAL"
        else:
            verdict = "UNRESOLVED"
        verification.update(verdict=verdict,
            comparison_rule="A load drop resolves when the mean returns within 5% of expected.",
            summary=f"{verdict}: mean load was {gap:.2f} kW from the expected baseline.")
    result["later_readings"] = readings
    return result


def finish(db, run, choice, selected, owner, timestamp):
    report = run["report"]
    decision = {"decision": choice.upper(), "approved_recommendation_id": selected,
                "operator_id": owner or "demo", "decided_at": timestamp}
    readings = follow_up(db, run) if choice == "approved" else []
    if choice == "approved" and not readings:
        report["workflow"].update(status="AWAITING_READINGS", approval_status="APPROVED",
                                  approval_decision=decision)
        return
    report["workflow"] = resume_saved_run(report["workflow"], decision, readings)


def refresh_verification(db, run):
    workflow = run["report"]["workflow"]
    readings = follow_up(db, run)
    if readings:
        run["report"]["workflow"] = resume_saved_run(workflow, workflow["approval_decision"], readings)
