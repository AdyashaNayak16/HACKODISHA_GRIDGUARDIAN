import secrets
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from backend.main import make_app
from backend.routes import auth


@pytest.fixture
def account_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'accounts.db'}")
    monkeypatch.delenv("GRID_OPERATOR_KEY", raising=False)
    monkeypatch.setattr(auth, "attempts", {})
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(make_app()) as client:
        yield client


def credentials(name):
    return {"username": name, "password": secrets.token_urlsafe(24)}


def post(client, path, data):
    return client.post("/api/v1/" + path, json=data)


def csv(start, values):
    epoch = datetime(2026, 1, 1, tzinfo=UTC)
    return "timestamp,kw\n" + "\n".join(
        f"{(epoch + timedelta(minutes=15*(start+i))).isoformat()},{v}" for i,v in enumerate(values))


def test_personal_accounts_and_building_isolation(account_client):
    c = account_client
    first, second = credentials("first"), credentials("second")
    assert post(c,"auth/register",first).status_code == 201
    site = post(c,"buildings",{"name":"Library","timezone":"Asia/Kolkata"}).json()["id"]
    path = "/api/v1/buildings/" + site + "/imports"
    upload = csv(0,[10]*1344+[35])
    assert c.post(path+"?preview=true",content=upload).json()["rows"] == 1345
    assert c.get("/api/v1/datasets").json()[0]["interval_count"] == 0
    assert c.post(path,content=upload).status_code == 200
    assert c.post(path,content=upload).status_code == 409
    headers = {"Idempotency-Key": "test"}
    request = {"dataset_id":site, "interval":1344}
    run = c.post("/api/v1/analyses",json=request,headers=headers)
    assert run.status_code == 201, run.text
    run_url = "/api/v1/analyses/" + run.json()["id"]
    report = c.get(run_url).json()["report"]
    assert report["model"]["expected_kw"] == 10
    assert report["model"]["actual_kw"] == 35
    assert report["model"]["is_anomaly"] is True
    assert c.get("/api/v1/analyses").json()[0]["id"] == run.json()["id"]
    assert c.post("/api/v1/analyses",json=request,headers=headers).json() == run.json()
    assert c.put(run_url+"/decision",json={"choice":"approved"}).status_code == 200
    assert post(c,"auth/logout",{}).status_code == 200
    assert c.get(run_url).status_code == 401
    assert post(c,"auth/register",second).status_code == 201
    assert site not in [d["id"] for d in c.get("/api/v1/datasets").json()]
    assert c.get("/api/v1/datasets/"+site+"/readings").status_code == 404
    assert c.post(path,content=csv(1345,[10])).status_code == 404
    assert c.post("/api/v1/analyses",json=request,headers=headers).status_code == 404
    assert c.get(run_url).status_code == 404
    assert c.put(run_url+"/decision",json={"choice":"rejected"}).status_code == 404
    assert c.get("/api/v1/analyses").json() == []
    demo = c.post("/api/v1/analyses",json={"dataset_id":"campus-demo-v1","interval":3},headers=headers)
    assert demo.status_code == 201 and demo.json() != run.json()
    c.app.state.key = secrets.token_hex(32).encode()
    operator = {"X-Operator-Key":c.app.state.key.decode()}
    assert c.get(run_url,headers=operator).status_code == 404
    assert c.get("/api/v1/datasets/"+site+"/readings",headers=operator).status_code == 404
    assert post(c,"auth/login",first).status_code == 200
    assert c.get(run_url).json()["choice"] == "approved"


def test_password_recovery_and_session_security(account_client):
    c = account_client
    person = credentials("operator2")
    result = post(c,"auth/register",person)
    code = result.json()["recovery_code"]
    assert "HttpOnly" in result.headers["set-cookie"]
    old_token = c.cookies.get(auth.COOKIE)
    assert post(c,"auth/register",person).status_code == 409
    assert c.post("/api/v1/auth/logout",json={},headers={"Origin":"https://example.invalid"}).status_code == 403
    updated = credentials(person["username"])
    body = dict(updated,recovery_code=code)
    assert post(c,"auth/recover",body).json()["recovery_code"] != code
    assert post(c,"auth/recover",body).status_code == 401
    assert post(c,"auth/login",person).status_code == 401
    assert post(c,"auth/login",updated).status_code == 200
    assert post(c,"auth/logout",{}).status_code == 200
    assert c.get("/api/v1/auth/me",headers={"Cookie":auth.COOKIE+"="+old_token}).status_code == 401
    assert c.post("/api/v1/auth/login",content=b"x"*20000,headers={"Content-Type":"application/json"}).status_code == 413


def test_import_quality_and_calibration(account_client):
    c = account_client
    post(c,"auth/register",credentials("calibration"))
    site = post(c,"buildings",{"name":"Studio","timezone":"UTC"}).json()["id"]
    path = "/api/v1/buildings/"+site+"/imports"
    assert c.post(path,content="timestamp,kw\n2026-01-01T00:00:00,nan").status_code == 422
    assert c.post(path,content=csv(0,[10]).replace(",kw",",kwh")).status_code == 200
    assert c.get("/api/v1/datasets/"+site+"/readings").json()[0]["kw"] == 40
    request = {"dataset_id":site,"interval":0}
    headers = {"Idempotency-Key":"quality-test"}
    assert c.post("/api/v1/analyses",json=request,headers=headers).status_code == 422
    assert c.post(path,content=csv(1,[40]*671+[90]*672+[95])).status_code == 200
    request["interval"] = 1344
    run = c.post("/api/v1/analyses",json=request,headers=headers).json()
    report = c.get("/api/v1/analyses/"+run["id"]).json()["report"]
    assert report["model"]["calibration_status"] == "needs_review"
    assert report["model"]["is_anomaly"] is None and report["recommendation"] is None


def test_approved_building_waits_for_new_data(account_client):
    c = account_client
    post(c,"auth/register",credentials("later"))
    site = post(c,"buildings",{"name":"Hall","timezone":"UTC"}).json()["id"]
    imports = "/api/v1/buildings/"+site+"/imports"
    assert c.post(imports,content=csv(0,[60]*1344+[10])).status_code == 200
    run = c.post("/api/v1/analyses",json={"dataset_id":site,"interval":1344},
                 headers={"Idempotency-Key":"later"}).json()
    url = "/api/v1/analyses/"+run["id"]
    saved = c.put(url+"/decision",json={"choice":"approved"}).json()["report"]["workflow"]
    assert saved["status"] == "AWAITING_READINGS"
    assert saved["verification_result"] is None
    assert c.post(imports,content=csv(1345,[10]*16)).status_code == 200
    result = c.post(url+"/verification").json()
    workflow = result["report"]["workflow"]
    assert workflow["status"] == "COMPLETED"
    assert workflow["verification_result"]["verdict"] == "UNRESOLVED"
    assert workflow["verification_result"]["contains_simulated_readings"] is False
    assert c.get(url).json() == result


def test_password_change_and_sign_out_everywhere(account_client):
    c = account_client
    person = credentials("password-test")
    original = post(c, "auth/register", person)
    old_code = original.json()["recovery_code"]
    old_session = c.cookies.get(auth.COOKIE)
    c.cookies.clear()
    assert post(c, "auth/login", person).status_code == 200
    next_password = secrets.token_urlsafe(24)
    body = {"current_password": person["password"], "new_password": next_password}
    assert post(c, "auth/change-password", dict(body, current_password="wrong-password")).status_code == 401
    changed = post(c, "auth/change-password", body)
    assert changed.status_code == 200
    assert changed.json()["recovery_code"] != old_code
    assert c.get("/api/v1/auth/me").status_code == 200
    assert c.get("/api/v1/auth/me", headers={"Cookie": f"gg_session={old_session}"}).status_code == 401
    assert post(c, "auth/recover", dict(person, recovery_code=old_code)).status_code == 401
    assert post(c, "auth/login", person).status_code == 401
    other = c.cookies.get(auth.COOKIE)
    c.cookies.clear()
    assert post(c, "auth/login", dict(person, password=next_password)).status_code == 200
    assert post(c, "auth/logout-all", {}).status_code == 200
    assert c.get("/api/v1/auth/me").status_code == 401
    assert c.get("/api/v1/auth/me", headers={"Cookie": f"gg_session={other}"}).status_code == 401


def test_building_management_forecast_and_ownership(account_client):
    c = account_client
    post(c, "auth/register", credentials("east"))
    site = post(c, "buildings", {"name": "Library", "timezone": "Asia/Kolkata"}).json()["id"]
    base = "/api/v1/buildings/" + site
    assert c.get(base).json()["last_reading"] is None
    assert c.patch(base, json={"name": "Science"}).json()["meter"] == "Science"
    assert c.get("/api/v1/buildings").json()[0]["meter"] == "Science"
    assert c.get(base + "/forecast").status_code == 422
    point = {"timestamp": "2026-01-01T05:30:00+05:30", "kw": 12.5}
    url = base + "/readings/0"
    first = c.put(url, json=point)
    assert first.json()["timestamp"] == "2026-01-01T00:00:00+00:00"
    assert c.put(url, json=point).json() == first.json()
    assert c.put(url, json=dict(point, kw=14)).status_code == 409
    assert c.put(base + "/readings/2", json=point).status_code == 409
    assert c.get(base).json()["interval_count"] == 1
    assert c.post(base + "/imports", content=csv(1, [12.5]*1343)).status_code == 200
    forecast = c.get(base + "/forecast").json()
    assert forecast["calibration_status"] == "ready"
    assert len(forecast["forecast"]) == 96
    assert forecast["forecast"][0] == {"timestamp":"2026-01-15T00:00:00+00:00", "expected_kw":12.5}
    result = c.get(base + "/export?offset=1&limit=1")
    assert result.headers["content-type"].startswith("text/csv")
    assert result.text.splitlines() == ["timestamp,kw", "2026-01-01T00:15:00+00:00,12.5"]
    assert c.get(base).json()["last_reading"]["interval"] == 1343
    assert c.post(base + "/imports", content=csv(1344, [40]*672)).status_code == 200
    forecast = c.get(base + "/forecast").json()
    assert forecast["calibration_status"] == "needs_review" and forecast["forecast"] == []
    post(c, "auth/register", credentials("west"))
    assert c.get("/api/v1/buildings").json() == []
    for path in ("", "/forecast", "/export"):
        assert c.get(base + path).status_code == 404
    assert c.patch(base, json={"name": "Other"}).status_code == 404
    assert c.put(url, json=point).status_code == 404


def test_paged_history(account_client):
    c = account_client
    post(c, "auth/register", credentials("history"))
    url = "/api/v1/analyses"
    for i in (0, 3):
        result = c.post(url, headers={"Idempotency-Key":str(i)}, json={"dataset_id":"campus-demo-v1","interval":i})
        assert result.status_code == 201
    c.put(url + "/" + result.json()["id"] + "/decision", json={"choice":"rejected"})
    pages = [c.get(url, params={"offset":i, "limit":1, "dataset_id":"campus-demo-v1"}).json()[0] for i in (0,1)]
    assert pages == c.get(url).json()
    assert next(p for p in pages if p["interval"] == 3)["choice"] == "rejected"
    assert c.get(url + "?dataset_id=mt156-v1").json() == []


def test_api_contract_and_browser_headers(account_client):
    c = account_client
    schema = c.get("/openapi.json").json()
    assert "APIKeyCookie" in schema["components"]["securitySchemes"]
    paths = schema["paths"]
    assert "text/csv" in paths["/api/v1/buildings/{building_id}/imports"]["post"]["requestBody"]["content"]
    for route, methods in paths.items():
        if route.startswith("/api/") and "/auth/" not in route:
            for verb in methods:
                path = route.replace("{interval}", "0")
                response = c.request(verb, path, json={}) if verb != "get" else c.get(path)
                assert response.status_code == 401, (verb, path, response.text)
                assert response.headers["cache-control"] == "no-store"
    assert c.get("/account").headers["x-frame-options"] == "DENY"
    blocked = c.patch("/api/v1/buildings/a", json={"name":"x"},
                      headers={"Origin":"https://example.invalid", "X-Operator-Key":"unused"})
    assert blocked.status_code == 403 and blocked.headers["cache-control"] == "no-store"
    assert c.patch("/api/v1/buildings/a", json={"name":"a"*20000}).status_code == 413
    assert c.post("/api/v1/auth/login", json={"password":"short"}).text.find("short") == -1


def test_account_resource_limit_is_separate_from_sign_in(account_client):
    c = account_client
    post(c, "auth/register", credentials("heavy"))
    building = {"name":"Hall", "timezone":"UTC"}
    site = post(c, "buildings", building).json()["id"]
    for _ in range(29):
        assert c.get("/api/v1/buildings/" + site + "/export").status_code == 200
    limited = c.get("/api/v1/buildings/" + site + "/export")
    assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"
    assert post(c, "auth/register", credentials("light")).status_code == 201
    assert post(c, "buildings", building).status_code == 201
