# GridGuardian

**Building energy monitoring, forecasting and human-reviewed recommendations** · HackOdisha 6.0

GridGuardian helps building operators answer three questions when electricity demand jumps. How unusual is the reading? What could explain it? Did demand return to the expected range afterward?

The dashboard compares a meter reading with a forecast, shows the evidence behind an alert and asks a person to review possible responses. It saves the decision and checks the next four hours of readings. **Approval records an operator’s choice. GridGuardian never switches equipment on or off.**

[Quick start](#quick-start) · [Demo walkthrough](#demo-walkthrough) · [Connect a building](#connect-a-building) · [Architecture](#architecture) · [API guide](backend/README.md) · [Tests](#tests)

![GridGuardian dashboard showing 124.0 kW observed against 62.8 kW expected, an anomaly alert and a 24-hour forecast](docs/gridguardian-dashboard.png)

*Historical replay of meter MT_156. The red marker identifies the reading scored in this run. The two lines show recorded and forecast power over the next 24 hours.*

## Quick start

Use Git and **Python 3.13**. The repository includes a trained model and sample readings. SQLite and rule-based agent responses work locally without cloud credentials. FastAPI serves both the API and the dashboard, so the app needs no frontend build step.

### Windows PowerShell

```powershell
git clone --branch member3/backend-integration https://github.com/P2THE28/HACKODISHA_GRIDGUARDIAN.git
cd HACKODISHA_GRIDGUARDIAN
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

<details>
<summary>macOS and Linux</summary>

```bash
git clone --branch member3/backend-integration https://github.com/P2THE28/HACKODISHA_GRIDGUARDIAN.git
cd HACKODISHA_GRIDGUARDIAN
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

</details>

Open [GridGuardian](http://127.0.0.1:8000/) in your browser. Use [My buildings](http://127.0.0.1:8000/account) for account access, [Swagger UI](http://127.0.0.1:8000/docs) to try the API and [readiness](http://127.0.0.1:8000/health/ready) to check the database connection.

## Demo walkthrough

**Fastest preview** — Open the dashboard while signed out, select **Inject anomaly**, then **Run analysis**. The sample week runs in the browser. Its readings, recommendations and verification illustrate the workflow without saving anything to an account.

**Full workflow** — Follow these steps to use the trained model and save a report.

1. Open **My buildings**, create an account and save the recovery code privately. You can use the included datasets immediately. Personal accounts do not need an operator key.
2. Open **Dashboard**, choose **MT_156 (real model)**, enter interval `105782` and select **Run analysis**.
3. In **Overview**, compare the measured **124.02 kW** with the expected **62.84 kW**. The absolute difference of **61.18 kW** exceeds the 44 kW threshold.
4. Open **Alerts** and **Investigation** to review severity, evidence and possible causes. In **Actions**, approve one option or reject all. The decision is final for that run.
5. Open **Verify** to inspect the comparison rule and later readings. Return to **My buildings → Saved analyses** to reopen the report.

| Try this data source | Interval | Expected result |
| --- | ---: | --- |
| MT_156 historical replay | `672` | Normal reading, 0.79 kW difference. No approval needed. |
| MT_156 historical replay | `105782` | Unusual demand. Approval triggers a comparison with 16 later recorded readings. |
| Campus synthetic demo | `3` | 140 kWh observed against 90 kWh expected. Verification uses four simulated hourly readings. |

A historical comparison can show that demand fell after an alert. It cannot prove a recommendation caused the change or establish actual savings.

## Connect a building

Create a building in **My buildings** and select its meter’s time zone, such as `Asia/Kolkata`. Enter one reading manually or upload a UTF-8 CSV. Preview the dates before saving.

```csv
timestamp,kw
2026-01-01T00:00:00,42
2026-01-01T00:15:00,44
2026-01-01T00:30:00,41.5
```

- Each row starts a consecutive 15-minute interval. Use `kw` for average power or `kwh` for energy consumed during that interval. Convert cumulative meter totals to interval differences first.
- Timestamps without offsets use the building’s time zone. Include an explicit UTC offset around daylight-saving changes.
- Each upload accepts up to 10,000 rows and 1 MiB. Subsequent uploads must start at the next interval. Users can export their readings in CSV format.
- The app supports CSV and individual readings through the dashboard or authenticated API. Automatic collection from a physical meter requires a separate connector.

| Available history | What becomes available |
| --- | --- |
| First reading onward | Recent power chart, peak, average and interval energy |
| 1,344 readings (14 days) | A 24-hour forecast if the baseline passes validation |
| 1,345 readings | Analysis of the first observation after the two-week history |
| 16 readings after an approved interval | Four-hour verification. If data was missing, reopen the report and choose **Check again**. |

### How forecasts differ

**Personal buildings** use their own history. The first week provides a median for each quarter-hour of the day. The second week measures the forecast error. If weighted absolute percentage error exceeds 30%, or validation usage totals zero, the app withholds forecasts and anomaly verdicts. Otherwise, it flags deviations above the 95th percentile of validation errors.

**MT_156** uses the included XGBoost model and the cleaned [UCI ElectricityLoadDiagrams20112014 data](ML/data_dictionary.md). Seven prior days feed a 96-point forecast. The backend scores only the first forecast point against its observed value. The 44 kW threshold applies to this meter.

## Architecture

```mermaid
flowchart TD
    UI[Browser dashboard] -->|Session and requests| API[FastAPI]
    UI -->|Offline sample| Demo[Browser simulation]
    API -->|Personal readings| Baseline[Building baseline and validation]
    API -->|Historical replay| ML[MT_156 XGBoost model]
    API -->|Campus example| Fixture[Synthetic hourly data]
    Baseline -->|Validated reading| Monitor[Monitoring agent]
    ML --> Monitor
    Fixture --> Monitor
    Monitor -->|Normal| Report[Saved report]
    Monitor -->|Anomaly| Diagnosis[Diagnosis and evidence]
    Diagnosis --> Options[Optimization recommendations]
    Options --> Choice{Human decision}
    Choice -->|Reject| Report
    Choice -->|Approve| Verify[Check four hours of later readings]
    Verify -->|Pending or complete| Report
    Report --> DB[(SQLite or PostgreSQL)]
    API <-->|Accounts, readings and reports| DB
```

FastAPI connects the forecasting code to the LangGraph workflow. The backend saves the agent output and reconstructs the approval step when a user returns. A run can wait for more readings without losing the selected recommendation. Each account has its own buildings, readings, analyses and decisions.

### Project map

| Component | Implementation | Documentation |
| --- | --- | --- |
| Machine learning | Python, pandas, XGBoost, model artifacts in [ML/](ML/) | [Model contract](ML/ML_README.md) |
| Agent workflow | LangGraph, optional Featherless AI and deterministic fallback in [agents/](agents/) | [Agent guide](MEMBER2_README.md) |
| Backend and storage | FastAPI, SQLAlchemy, Alembic and PostgreSQL or SQLite in [backend/](backend/) | [API and database guide](backend/README.md) |
| Dashboard | HTML, CSS, JavaScript and SVG charts in [js/](js/) and [css/](css/) | [Frontend guide](frontend.md) |

## Configuration

The quick start assumes a fresh checkout with no database or provider variables set. Keep secrets out of Git and browser code.

| Setting | When to use it |
| --- | --- |
| `DATABASE_URL` | Set in the server environment or `.env.local` for PostgreSQL, including Neon. Set it before running Alembic and starting the server. Otherwise the app uses `gridguardian.db` locally. |
| `FEATHERLESS_API_KEY` | Optional server environment variable or local `.env` entry for remote reasoning. Leave unset to use deterministic responses. See [.env.example](.env.example) for provider settings. |
| `GRID_OPERATOR_KEY` | Optional server environment variable for the shared demo. Use a random ASCII value of at least 32 characters. It does not grant access to personal buildings. |

### API essentials

The [API guide](backend/README.md#api-route-checklist) lists the 22 operations under `/api/v1`. Sign in on the same host as Swagger UI so the browser sends the session cookie.

| Operation | Request |
| --- | --- |
| List available data | `GET /api/v1/datasets` |
| Start a run | `POST /api/v1/analyses` with `{"dataset_id":"mt156-v1","interval":105782}` |
| Get a saved report | `GET /api/v1/analyses/{run_id}` |
| Record the decision | `PUT /api/v1/analyses/{run_id}/decision` |
| Recheck later readings | `POST /api/v1/analyses/{run_id}/verification` |

Send a new `Idempotency-Key` header for each analysis. Reuse the key when retrying the same input to avoid creating duplicate reports.

## Tests

Run these from the repository root in PowerShell. The first command exercises the backend and agent workflow. The second runs the dashboard in Chrome against a temporary SQLite database and requires Node.js with Playwright available.

```powershell
.\.venv\Scripts\python -m pytest -q backend/tests tests
.\.venv\Scripts\python frontend-tests/run_browser.py
```

On macOS or Linux, use `.venv/bin/python` in place of `.\.venv\Scripts\python`. See the [browser test guide](frontend.md#browser-regression-test) for details.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The dashboard shows an offline simulation | Sign in through **My buildings** on the FastAPI host and choose a connected data source. |
| The forecast is unavailable | Check the reading count and validation status. A failed accuracy check withholds predictions even after 14 days. |
| Verification is waiting | Append readings through the selected interval plus 16, reopen the saved run and press **Check again**. |
| Readiness returns HTTP 503 | Check the database connection and run `alembic upgrade head` with the same database configuration used by the server. |
