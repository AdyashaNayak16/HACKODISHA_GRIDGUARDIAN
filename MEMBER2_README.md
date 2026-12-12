# GridGuardian — Member 2 (Agentic AI)

LangGraph multi-agent workflow for **GridGuardian** (Monitoring -> Diagnosis -> Optimization -> Human Approval -> Verification), powered by **Featherless AI** (with deterministic fallback for offline/CI testing).

## Files Included
- `agents/state.py` — Typed state, ML input contract, evidence, recommendations, approval, and verification schemas.
- `agents/llm_client.py` — Featherless AI OpenAI-compatible client (`FEATHERLESS_API_KEY`).
- `agents/monitoring_agent.py` — Evaluates incoming meter reading + ML anomaly score & threshold.
- `agents/diagnosis_agent.py` — Investigates anomaly causes and attaches `evidence_refs`.
- `agents/optimization_agent.py` — Generates safe simulated load-adjustment recommendations with `recommendation_id`s.
- `agents/verification_agent.py` — Compares later readings (measured or `is_simulated=True`) against target load.
- `agents/agent_graph.py` — LangGraph `StateGraph` with `MemorySaver` checkpointing and `interrupt()` human-in-the-loop pause/resume.
- `specs/member2_api_spec.json` & `specs/examples/` — P0 contract and paused/completed/failed/verification examples for Member 3 & Member 1.
- `tests/test_agent_workflow.py` — End-to-end pytest suite.

## Quick Start
```bash
pip install -r requirements.txt
cp .env.example .env  # add your FEATHERLESS_API_KEY
pytest -v
```

## Integration with Member 1 & Member 3
1. After cloning the repo, check `ML_README.md` for the exact `anomaly_score` direction and `anomaly_threshold`, and update `.env` (`ANOMALY_SCORE_DIRECTION` / `ANOMALY_THRESHOLD`) or pass them directly in `ml_input`.
2. Member 3 (FastAPI) calls `start_analysis_run(ml_input)` when a reading arrives and `resume_analysis_run(run_id, approval_decision, later_readings)` when the operator clicks Approve/Reject in the frontend.
