# GridGuardian backend

Run the following from the repository root in PowerShell using Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:GRID_OPERATOR_KEY = .\.venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1
```

Use /docs and authorize with X-Operator-Key. Keep this shared local-development key out of client bundles. Run tests with `.\.venv\Scripts\python -m pytest -q backend/tests`.

## Real meter replay

1. GET /api/v1/datasets. Select mt156-v1 (15-minute average kW, Portugal local dataset clock). The metadata includes the supported analysis interval range.
2. GET /api/v1/datasets/mt156-v1/readings?offset=672&limit=96. Interval numbers are zero-based positions in the versioned cleaned CSV.
3. POST /api/v1/analyses with an Idempotency-Key header and body `{"dataset_id":"mt156-v1","interval":672}`. Only the preceding 672 readings enter the forecast. Member 1's predict_kw produces 96 quarter-hour estimates. Its anomaly_score compares the first estimate with the observed reading at the target interval. Analysis is synchronous.
4. GET /api/v1/analyses/{id}. report.model includes actual_kw, expected_kw, timestamp, anomaly_score, is_anomaly and forecast. A score strictly above 44 kW flags an observation. Agent diagnosis and recommendation still use labeled fixtures.
5. PUT /api/v1/analyses/{id}/decision with `{"choice":"approved"}` or `{"choice":"rejected"}` when a recommendation exists. Identical retries are safe. Conflicting decisions return HTTP 409.

The campus-demo-v1 hourly kWh fixture remains available. Its model fields and units differ from mt156-v1. The workflow PDF illustrates this initial synthetic demo.

## Database and handoff

SQLite is the default for a local operator. Alembic creates analysis_runs and decisions. A run stores its dataset, replay interval, model report and idempotency key. Decisions persist across restarts. The ML module reads the checked-in CSV and model artifact directly and needs no database credentials.

For a shared deployment provision PostgreSQL and set DATABASE_URL (postgresql+psycopg) privately before migrations and startup. PostgreSQL deployment, production identity, durable worker execution, Member 2's graph and later-reading verification remain pending. Liveness and readiness are available under /health/live and /health/ready.

Member 1's module resolves its joblib file against the working directory. The adapter invokes it in an isolated subprocess rooted at ML and uses the documented package versions. This avoids changing ML or the API server's working directory. The model loads per analysis; consider persistent workers if measured traffic warrants them.
