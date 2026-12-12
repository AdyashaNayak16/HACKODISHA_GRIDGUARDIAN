from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from backend.integrations import meter
from backend.integrations.demo import graph_fixture, model_fixture, reading
from backend.storage import decisions, runs


class Conflict(Exception):
    pass


def create_run(engine, dataset, interval, key):
    with engine.connect() as db:
        previous = db.execute(select(runs).where(runs.c.request_key == key)).mappings().one_or_none()
    if previous:
        if (previous["dataset_id"], previous["interval"]) != (dataset, interval):
            raise Conflict("Request key already used for different input")
        return previous["id"]
    if dataset == meter.DATASET_ID:
        model = meter.run_model(interval)
        report = {"provider": "member1/gridguardian_forecast_v1", "model": model,
                  "agent_provider": "demo-fixture",
                  **graph_fixture({"flagged": model["is_anomaly"]}, interval)}
    else:
        history = [reading(i) for i in range(interval + 1)]
        model = model_fixture(history)
        report = {"provider": "demo-fixture", "model": model, **graph_fixture(model, interval)}
    row = dict(id=str(uuid4()), request_key=key, dataset_id=dataset, interval=interval, report=report)
    try:
        with engine.begin() as db:
            db.execute(insert(runs).values(**row))
        return row["id"]
    except IntegrityError:
        with engine.connect() as db:
            previous = db.execute(select(runs).where(runs.c.request_key == key)).mappings().one()
        if (previous["dataset_id"], previous["interval"]) != (dataset, interval):
            raise Conflict("Request key already used for different input")
        return previous["id"]


def get_run(engine, run_id):
    query = select(runs, decisions.c.choice, decisions.c.recorded_at).select_from(
        runs.outerjoin(decisions)).where(runs.c.id == run_id)
    with engine.connect() as db:
        row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise KeyError(run_id)
    return {k: v for k, v in row.items() if k != "request_key"}


def decide(engine, run_id, choice):
    run = get_run(engine, run_id)
    if not run["report"]["recommendation"]:
        raise Conflict("No recommendation to decide")
    try:
        with engine.begin() as db:
            db.execute(insert(decisions).values(run_id=run_id, choice=choice,
                       recorded_at=datetime.now(UTC).isoformat()))
    except IntegrityError:
        if get_run(engine, run_id)["choice"] != choice:
            raise Conflict("A different decision was already recorded")
    return get_run(engine, run_id)
