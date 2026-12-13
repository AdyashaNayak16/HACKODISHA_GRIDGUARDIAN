# GridGuardian backend

Run the following from the repository root in PowerShell using Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:GRID_OPERATOR_KEY = .\.venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1
```

Use /account for personal access. The generated GRID_OPERATOR_KEY is optional and is only for testing the shared demo via /docs. Keep this shared local-development key out of client bundles. Run tests with `.\.venv\Scripts\python -m pytest -q backend/tests tests`.

## Real meter replay

1. GET /api/v1/datasets. Select mt156-v1 (15-minute average kW, Portugal local dataset clock). The metadata includes the supported analysis interval range.
2. GET /api/v1/datasets/mt156-v1/readings?offset=672&limit=96. Interval numbers are zero-based positions in the versioned cleaned CSV.
3. POST /api/v1/analyses with an Idempotency-Key header and body `{"dataset_id":"mt156-v1","interval":672}`. Only the preceding 672 readings enter the forecast. Member 1's predict_kw produces 96 quarter-hour estimates. Its anomaly_score compares the first estimate with the observed reading at the target interval. Analysis is synchronous.
4. GET /api/v1/analyses/{id}. report.model includes actual_kw, expected_kw, timestamp, anomaly_score, is_anomaly and forecast. A score strictly above 44 kW flags an observation. When the model flags a reading, Member 2’s graph returns evidence and recommendations for operator review.
5. PUT /api/v1/analyses/{id}/decision with `{"choice":"approved"}` or `{"choice":"rejected"}` when a recommendation exists. Identical retries are safe. Conflicting decisions return HTTP 409.

The campus-demo-v1 hourly kWh fixture remains available. Its model fields and units differ from mt156-v1. The workflow PDF illustrates this initial synthetic demo.

## Database and handoff

SQLite is the default for a local operator. Alembic creates analysis_runs and decisions. A run stores its dataset, replay interval, model report and idempotency key. Decisions persist across restarts. The ML module reads the checked-in CSV and model artifact directly and needs no database credentials.

For a shared deployment provision PostgreSQL and set DATABASE_URL (postgresql+psycopg) privately before migrations and startup. The server loads DATABASE_URL from the environment or .env.local. Run creation and verification are synchronous. Liveness and readiness are available under /health/live and /health/ready.

Member 1's module resolves its joblib file against the working directory. The adapter invokes it in an isolated subprocess rooted at ML and uses the documented package versions. This avoids changing ML or the API server's working directory. The model loads per analysis; consider persistent workers if measured traffic warrants them.

## Dashboard handoff

FastAPI serves the dashboard index.html at /, with /css and /js assets. Live Server on localhost or 127.0.0.1 port 5500 may also call /api/v1 on port 8000. The dashboard restores a same-origin account session automatically or starts with the offline sample. Live mode uses the versioned API.

For Member 4: use GET /api/v1/datasets/mt156-v1/readings?offset=N&limit=96 for a page of historical readings. POST /api/v1/analyses with dataset_id, interval (absolute dataset offset), and an Idempotency-Key header. GET /api/v1/analyses/{id} for report.model.forecast and the anomaly score for the first target interval. This contract scores one selected interval and returns its 24-hour forecast. Match timestamps before charting. PUT /api/v1/analyses/{id}/decision with {"choice":"approved"} or {"choice":"rejected"} to save the decision. Include recommendation_id to choose a specific option. Show success after the server confirms it. Keep injected readings and simulated verification labeled as demo data. For local testing accept X-Operator-Key from the operator at runtime; keep credentials out of JS source and persistent browser storage.

### Investigation, approval and verification

- Start an MT_156 replay at interval 105782 for a historical spike or use campus-demo-v1 at interval 3 for a synthetic spike. The model and graph receive the selected reading and past data. Later readings enter the workflow only after approval.
- Read report.workflow from GET /api/v1/analyses/{id}. Normal runs complete with approval_status NOT_REQUIRED. Anomalies pause with status PAUSED_FOR_APPROVAL. Display monitoring_result, evidence_refs, diagnosis_result and recommendations. The reasoning_source field in diagnosis_result identifies deterministic fallback or Featherless. The current agent package uses its offline fallback without a provider key. Treat causes as hypotheses.
- Send PUT /api/v1/analyses/{id}/decision with {"choice":"approved","recommendation_id":"<id from this run>"} or {"choice":"rejected"}. The dashboard sends the selected recommendation ID. Older clients that omit the ID default to the first option. Only one decision per run is accepted. A different decision or option returns 409. A rejected run has verdict SKIPPED.
- Display report.workflow.verification_result, including verdict, comparison_rule and contains_simulated_readings. MT_156 and uploaded buildings compare the next 16 quarter-hour readings. Campus uses four explicitly simulated hourly readings. Historical comparisons cannot establish that an action caused savings. No physical controls are connected.
- When status is AWAITING_READINGS, append the missing meter readings and POST /api/v1/analyses/{id}/verification. This returns the saved run and can be repeated. The API withholds verification until four hours are available. The backend checks recovery from unusually low demand in both directions around expected usage.
- The backend stores the graph output in the existing report JSON. It reconstructs the approval checkpoint from that state on resume, preserving recommendation IDs across restarts. Older records and private runs with insufficient calibration can lack report.workflow. Use their saved diagnosis and choice as available. A failed workflow returns 503; retry with the same idempotency key.
- The dashboard shows the saved workflow, alternatives and verification status. Use Check again after uploading additional readings. Swagger is available at /docs.

## Personal accounts and buildings (migration 002)

Apply Alembic through head before starting the updated server. The account flow at /account runs on the FastAPI origin. GRID_OPERATOR_KEY is optional for account users and only grants access to the original unowned demo workspace. Existing reports and decisions remain there. Accounts can also replay the two demonstration datasets under their own identity.

Register with a username and a password of 12 to 128 characters. Save the single-use recovery code outside the application. Password recovery rotates the code and revokes old sessions. The browser uses an HttpOnly, SameSite=Strict session cookie (12 hours, Secure on HTTPS and required away from loopback). Passwords are stored as salted PBKDF2-SHA256 hashes. The API stores session and recovery token digests. Serve the app over HTTPS for external users. The auth attempt limiter is local to a process; a multi-worker public deployment needs shared rate limits, resource quotas and operational monitoring.

1. Add a building with its meter time zone (IANA name).
2. Preview and save a UTF-8 CSV headed timestamp,kw or timestamp,kwh. Each row starts one 15-minute interval. kWh is interval energy; cumulative meter counters need conversion before import. Explicit offsets are accepted; naive timestamps use the building zone. Ambiguous/nonexistent local times require an offset. Rows must be consecutive and ordered. Additional uploads append to the existing history. Each batch allows 10,000 rows and 1 MiB.
3. View up to 96 recent readings immediately. With 1,345 or more readings, open Analyze building. For the selected interval, the first of two preceding weeks provides median kW per local quarter-hour; the next week provides absolute validation errors. WAPE at or below 30% enables a provisional flag when the target error exceeds the validation 95th percentile. Zero holdout usage or a failed quality check withholds the verdict. These are initial product thresholds, not site-specific performance guarantees. This is a single-interval historical comparison, separate from Member 1's MT_156 model.
4. Review saved decisions and reopen the latest 50 personal runs in My buildings.

## API route checklist

Open [the account page](http://127.0.0.1:8000/account) and sign in, then open [Swagger](http://127.0.0.1:8000/docs) in the same browser on the same host. Personal accounts use the session cookie. Leave the operator key empty. For auth POST operations send JSON, including `{}` for logout. A fresh registration or a password change returns a replacement recovery code once. Save it before navigating away.

All 22 operations below use the prefix `/api/v1`. The account owns its buildings, readings, reports and decisions. The shared demo key can access only the two demo datasets and unowned reports. Send one fresh `Idempotency-Key` for each analysis and reuse it only for retries with identical input.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/auth/register` | Create an account and start a session |
| POST | `/auth/login` | Sign in with username and password |
| GET | `/auth/me` | Read the current username |
| POST | `/auth/recover` | Reset with username, recovery_code and replacement password |
| POST | `/auth/change-password` | Supply current_password and new_password. Replaces the recovery code and revokes previous sessions |
| POST | `/auth/logout` | Sign out on this device |
| POST | `/auth/logout-all` | Sign out everywhere |
| POST | `/buildings` | Register a name and IANA timezone |
| GET | `/buildings` | List personal buildings and data requirements |
| GET | `/buildings/{building_id}` | Get the last reading, interval_count and remaining data needed |
| PATCH | `/buildings/{building_id}` | Rename with `{"name":"Main hall"}`. The meter zone stays fixed |
| POST | `/buildings/{building_id}/imports` | Send raw text/csv. Use `?preview=true` to validate without saving |
| PUT | `/buildings/{building_id}/readings/{interval}` | Append a single 15-minute average. Use interval_count as the next index |
| GET | `/buildings/{building_id}/export` | Download UTC timestamp,kw CSV with offset and limit up to 10,000 |
| GET | `/buildings/{building_id}/forecast` | Request the next 96 quarter-hour estimates |
| GET | `/datasets` | List accessible datasets including examples |
| GET | `/datasets/{dataset_id}/readings` | Get a window by offset and limit up to 672 |
| POST | `/analyses` | Supply dataset_id and absolute interval to create a report |
| GET | `/analyses` | Personal history with optional dataset_id, offset and limit (default 50, maximum 100). Includes decision choice |
| GET | `/analyses/{run_id}` | Read the saved model and investigation |
| PUT | `/analyses/{run_id}/decision` | Approve one option or reject the recommendation |
| POST | `/analyses/{run_id}/verification` | Refresh pending verification after more readings arrive |

### Using a building's own readings

For a single reading, send `{"timestamp":"2026-01-01T05:30:00+05:30","kw":12.5}` to the PUT route. A retry at the same index with identical data returns the existing reading. A gap or changed reading returns 409. The caller needs an active account session. This supplies a data entry API. Automatic collection from a particular meter requires a separate connector.

The forecast uses the latest 1,344 readings, with 672 for fitting and 672 for validation. It uses the same local time-of-day medians and validation threshold as the analysis, independent of the MT_156 model. A short history returns 422. A failed validation returns `calibration_status=needs_review` and an empty forecast. Show the reason and avoid drawing a prediction line. A successful response includes `as_of` and a `forecast` array of UTC timestamp and expected_kw pairs. Scoring a new observation requires one more reading. Predictions and recommendations are advisory.

### Operation and release checks

- Outside the API prefix, `GET /health/live` checks the process and `GET /health/ready` checks access to the required tables. The new operations use migration 002. No new migration is needed on a database already at 002.
- Auth checks allow 12 attempts per client per minute. Building creation, imports, forecasts, exports and analyses share a 30-request budget per account per minute in one server process. Observe Retry-After on 429 or temporary model/database errors. The JSON limit is 16 KiB. CSV imports have their own limit.
- Before a public launch, configure HTTPS, trusted proxy settings, shared rate and storage limits, monitoring, restore testing and a retention/deletion policy. Keep the local operator key disabled for a public account-only deployment. Rotate any credentials previously shared in chat.
- The frontend includes controls for password change, sign-out everywhere, rename, manual readings, export, personal forecasts, history filters and the full approval/verification workflow. The API can be tested independently through Swagger.
- ArgosX status is pending. No score is available for the local server. The [ArgosX FAQ](https://getargosx.com/faq) says its hosted free check requires a reachable deployment and covers signed-out pages. Keep the authenticated integration test results separate from any external score.
