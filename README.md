# GridGuardian

**Building energy monitoring, forecasting and human-reviewed recommendations** · HackOdisha 6.0

A meter reads **124 kW** at 9:45 pm. Is that normal for this building? On the historical meter shown below, GridGuardian expected **62.8 kW**. It flagged the difference and asked an operator to investigate.

GridGuardian brings the readings, forecast, possible causes and recommended actions into one dashboard. The operator chooses how to respond. GridGuardian records the decision and checks the next four hours of readings. **The system provides advice and never controls physical equipment.**

[Run the project](#run-the-project) · [Try the demo](#demo-walkthrough) · [Connect a building](#connect-a-building) · [Architecture](#architecture) · [Tests](#tests)

![GridGuardian dashboard showing 124.0 kW observed against 62.8 kW expected, an anomaly alert and a 24-hour forecast](docs/gridguardian-dashboard.png)

*MT_156 historical replay. The red marker identifies the reading under investigation. The lines compare recorded and forecast demand across 24 hours.*

## How the four components work together

| Component | What it does in a run | Code and guide |
| --- | --- | --- |
| Machine learning · Member 1 | Uses seven days of MT_156 history to forecast 96 quarter-hours with XGBoost and score the selected reading. | [ML code](ML/) · [Model contract](ML/ML_README.md) |
| AI agents · Member 2 | LangGraph checks the anomaly, collects evidence, suggests possible causes and proposes actions. It pauses for human approval before verification. | [Agents](agents/) · [Workflow guide](MEMBER2_README.md) |
| Backend and integration · Member 3 | FastAPI authenticates users, handles meter imports, calculates personal building baselines and connects the model to the agents. SQLAlchemy saves reports and decisions in SQLite or PostgreSQL. | [Backend](backend/) · [API and database guide](backend/README.md) |
| Frontend and visualization · Member 4 | The HTML, CSS and JavaScript dashboard displays forecasts and alerts, lets users review the evidence and records their choice. Users can reopen a saved investigation to check its outcome. | [Dashboard](index.html) · [My buildings](account.html) · [Frontend guide](frontend.md) |

## Run the project

### 1. Get the complete source

On GitHub, select the **main** branch and choose **Code → Download ZIP**. Extract the archive and open a terminal in the folder containing `index.html` and `requirements.txt`. If you already have the project, start from that folder.

To use Git instead, copy this repository’s HTTPS URL from **Code → Local → HTTPS**. Replace `REPOSITORY_URL` below with the copied URL. The same commands work for the team repository and for forks that contain the integrated project on `main`.

```sh
git clone --branch main "REPOSITORY_URL" GridGuardian
cd GridGuardian
```

### 2. Choose a mode

| Mode | How to start | What you can try |
| --- | --- | --- |
| Browser preview | Open `index.html` in your browser, then choose **Open dashboard**. | Explore the sample week, inject an anomaly and simulate decisions. Everything stays in the browser. |
| Full application | Follow step 3 with **Python 3.13**. | Use personal accounts, upload data, run the trained model and agent workflow, save decisions and verify results. |

### 3. Start the full application

Run one of the following command blocks from the project folder. The first two commands create the Python environment and install the dependencies for the model, agents and server. Alembic prepares the database. The final command starts the entire application.

**Why one server?** The name `backend.main:app` tells Uvicorn where the application starts. FastAPI serves the dashboard and account page, runs the trained model on demand and calls the LangGraph agents. The browser needs no separate frontend server. The included model is ready to use. SQLite and the agents’ rule-based fallback work without cloud credentials.

#### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

#### macOS and Linux

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 4. Open the dashboard

Keep the terminal running. Open [GridGuardian](http://127.0.0.1:8000/) and choose [My buildings](http://127.0.0.1:8000/account) to create a personal account. Use the same browser and hostname throughout the demo. Press `Ctrl+C` in the terminal to stop the local server.

## Demo walkthrough

For the browser preview, choose **Inject anomaly** and then **Run analysis**. For a complete run through all four components, start the full application and follow the steps below.

1. **Sign in.** Create an account in **My buildings** and save the recovery code privately. You can use the included datasets immediately without an operator key.
2. **Run the model.** Open **Dashboard**, choose **MT_156 (real model)**, enter interval `105782` and select **Run analysis**.
3. **Read the chart.** In **Overview**, compare the measured **124.02 kW** with the expected **62.84 kW**. The absolute difference of **61.18 kW** exceeds the 44 kW threshold.
4. **Investigate the alert.** Open **Alerts** and **Investigation** to see the severity, evidence and possible causes. A meter reading alone cannot identify a faulty device.
5. **Make a decision.** In **Actions**, approve one option or reject all. Approval starts verification. Rejection skips it. The decision is final for that run.
6. **Check the outcome.** Open **Verify** to inspect the comparison rule and later readings. Return to **My buildings → Saved analyses** to reopen the report.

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

## Configuration

The full application setup assumes a fresh checkout with no database or provider variables set. Keep secrets out of Git and browser code.

| Setting | When to use it |
| --- | --- |
| `DATABASE_URL` | Set in the server environment or `.env.local` for PostgreSQL, including Neon. Set it before running Alembic and starting the server. Otherwise the app uses `gridguardian.db` locally. |
| `FEATHERLESS_API_KEY` | Optional server environment variable or local `.env` entry for remote reasoning. Leave unset to use deterministic responses. See [.env.example](.env.example) for provider settings. |
| `GRID_OPERATOR_KEY` | Optional server environment variable for the shared demo. Use a random ASCII value of at least 32 characters. It does not grant access to personal buildings. |

### Developer tools

Open [Swagger UI](http://127.0.0.1:8000/docs) to try requests or check [database readiness](http://127.0.0.1:8000/health/ready).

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

Run these from the project folder in PowerShell.

| Check | What it covers |
| --- | --- |
| Python tests | Model inference, agent decisions, account isolation, CSV validation, forecasts and verification |
| Browser test | The dashboard journey from registration and meter entry through a saved decision, verification and sign-out. This test uses a temporary SQLite database and requires Chrome, Node.js and Playwright. |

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
