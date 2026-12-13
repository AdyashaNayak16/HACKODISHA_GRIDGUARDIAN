import secrets
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from backend.main import make_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    key = secrets.token_hex(32)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'demo.db'}")
    monkeypatch.setenv("GRID_OPERATOR_KEY", key)
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(make_app()) as api:
        api.headers.update({"X-Operator-Key": key, "Idempotency-Key": "test"})
        yield api


def test_anomaly_decision_and_retry(client):
    dataset = client.get("/api/v1/datasets").json()[0]["id"]
    readings = client.get(f"/api/v1/datasets/{dataset}/readings").json()
    body = {"dataset_id": dataset, "interval": 3}
    url = "/api/v1/analyses"
    response = client.post(url, json=body)
    assert response.status_code == 201
    assert client.post(url, json=body).json() == response.json()
    assert client.post(url, json={**body, "interval": 0}).status_code == 409
    run = url + "/" + response.json()["id"]
    assert client.get(run).json()["report"]["model"]["actual_kwh"] == readings[3]["kwh"]
    for _ in range(2):
        assert client.put(run + "/decision", json={"choice": "approved"}).status_code == 200
    assert client.put(run + "/decision", json={"choice": "rejected"}).status_code == 409


def test_normal_and_invalid(client):
    url = "/api/v1/analyses"
    body = {"dataset_id": "campus-demo-v1", "interval": 0}
    run = client.post(url, json=body).json()["id"]
    assert client.put(f"{url}/{run}/decision", json={"choice": "approved"}).status_code == 409
    assert client.post(url, json={**body, "interval": -1}).status_code == 422
    assert client.post(url, json={**body, "dataset_id": "missing"}).status_code == 404
    assert client.get("/health/ready").status_code == 200
    del client.headers["X-Operator-Key"]
    assert client.get(url + "/" + run).status_code == 401

def test_member1_meter_inference(client):
    datasets = client.get("/api/v1/datasets").json()
    meter = next(item for item in datasets if item["id"] == "mt156-v1")
    interval = meter["first_analysis_interval"]
    body = {"dataset_id": meter["id"], "interval": interval}
    assert client.post("/api/v1/analyses", json={**body, "interval": interval - 1}).status_code == 422
    point = client.get("/api/v1/datasets/mt156-v1/readings", params={"offset": interval, "limit": 1}).json()[0]
    response = client.post("/api/v1/analyses", json=body)
    assert response.status_code == 201, response.text
    result = client.get("/api/v1/analyses/" + response.json()["id"]).json()["report"]
    prediction = result["model"]
    assert result["provider"] == "member1/gridguardian_forecast_v1"
    assert len(prediction["forecast"]) == 96
    assert prediction["forecast"][0]["timestamp"] == point["timestamp"]
    assert prediction["actual_kw"] == point["kw"]
    delta = abs(point["kw"] - prediction["expected_kw"])
    assert prediction["anomaly_score"] == round(delta, 2)
    assert prediction["is_anomaly"] == (delta > 44)


def test_workflow_choice_and_verification(client):
    from agents import get_run_state
    body = {"dataset_id":"campus-demo-v1", "interval":3}
    base = "/api/v1/analyses"
    run_id = client.post(base, json=body).json()["id"]
    url = base + "/" + run_id
    workflow = client.get(url).json()["report"]["workflow"]
    assert workflow["status"] == "PAUSED_FOR_APPROVAL"
    assert workflow["monitoring_result"]["severity"] == "critical"
    assert len(workflow["evidence_refs"]) == 3
    assert get_run_state(run_id)["status"] == "NOT_FOUND"
    decision = {"choice":"approved", "recommendation_id":"missing"}
    assert client.put(url+"/decision", json=decision).status_code == 409
    decision["recommendation_id"] = workflow["recommendations"][-1]["recommendation_id"]
    saved = client.put(url+"/decision", json=decision).json()
    result = saved["report"]["workflow"]
    assert result["approval_decision"]["approved_recommendation_id"] == decision["recommendation_id"]
    assert result["verification_result"]["contains_simulated_readings"] is True
    assert result["verification_result"]["verdict"] == "RESOLVED"
    assert len(result["later_readings"]) == 4
    assert client.put(url+"/decision", json=decision).json() == saved
    assert client.get(url).json() == saved

    other = client.post(base, json=body, headers={"Idempotency-Key":"reject"}).json()["id"]
    rejected = client.put(base+"/"+other+"/decision", json={"choice":"rejected"}).json()
    assert rejected["report"]["workflow"]["verification_result"]["verdict"] == "SKIPPED"


def test_model_unavailable_can_retry(client, monkeypatch):
    from backend.integrations import meter
    from subprocess import TimeoutExpired

    def fail(interval):
        raise TimeoutExpired("private details", 60)

    monkeypatch.setattr(meter, "run_model", fail)
    request = {"dataset_id": "mt156-v1", "interval": 672}
    for _ in range(2):
        result = client.post("/api/v1/analyses", json=request)
        assert result.status_code == 503
        assert result.headers["retry-after"] == "5"
        assert "private details" not in result.text
