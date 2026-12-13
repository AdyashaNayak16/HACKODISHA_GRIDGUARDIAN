# GridGuardian

GridGuardian replays building electricity readings, forecasts average power and helps an operator review a deviation. Open the dashboard at the FastAPI root. Users sign up at /account to add private buildings, upload meter CSVs and view their saved runs. The optional operator key opens the legacy shared demo. The browser-only sample is available immediately.

## Running architecture

```mermaid
flowchart TD
  UI[Dashboard] -->|Live replay or decision| API[FastAPI routes]
  UI -->|Sign in, manage buildings and save readings| Accounts[Account and meter APIs]
  Accounts -->|Personal forecast| Baseline
  Accounts --> Store
  API --> Service[Analysis and decision service]
  Service --> Baseline[Private building baseline and holdout check]
  Service --> Adapter[MT_156 adapter]
  Adapter -->|Seven days of history| Worker[Member 1 model subprocess]
  Worker -->|96 forecasts and one anomaly score| Adapter
  Service -->|Scored reading| Graph[Agent workflow]
  Graph -->|Evidence and options| Service
  Service -->|Approved option and later readings| Verification[Verification]
  Verification -->|Saved verdict| Service
  Service --> Store[(SQLAlchemy: Neon PostgreSQL or local SQLite)]
  API -->|Saved report and decision| UI
  UI -->|Offline sample week| Sim[Browser simulation]
```

| Mode | Model and units | Where the decision goes |
| --- | --- | --- |
| Private building | Uploaded 15-minute readings. A per-building time-of-day baseline is evaluated on a separate historical week before it can flag a selected interval. | Only its owner can upload, analyze, view the result or record a decision. |
| MT_156 live replay | The Python adapter reads the cleaned CSV. Member 1's saved model forecasts 96 quarter-hours in kW. Its anomaly function scores only the selected reading against the first forecast. | The backend stores the report in analysis_runs and any operator choice in decisions. |
| Campus API demo | A synthetic hourly fixture compares observed and expected energy in kWh. Interval 3 exercises the approval flow. | Uses the same API and database as the real meter. |
| Sample week | JavaScript calculates a sample forecast, injects a deviation on request and simulates later observations. | Decisions exist in browser memory and reset on reload. |

The browser sends authenticated requests to FastAPI and joins forecast timestamps to historical readings for the chart. Only the backend accesses database credentials. Alembic manages the schema. Connected runs show the saved agent evidence and recommendations. An operator can approve one option or reject all. Verification compares later readings and identifies simulated data. No equipment is actuated.

[Backend setup and API contracts](backend/README.md) · [Dashboard guide](frontend.md) · [Original workflow proposal (PDF)](docs/GridGuardian-workflow.pdf)
