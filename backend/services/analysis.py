from datetime import UTC, datetime
from subprocess import TimeoutExpired
from threading import BoundedSemaphore
from time import time
from uuid import uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.account_tables import account_runs
from backend.integrations import meter
from backend.integrations.demo import DATASET, model_fixture, reading
from backend.services.buildings import building_report
from backend.storage import decisions, runs
from backend.integrations.workflow import finish, investigate, refresh_verification


model_slots = BoundedSemaphore(2)


class ModelBusy(Exception):
    pass


class UnknownRun(Exception):
    pass


class Conflict(Exception):
    pass


def scope(query, owner):
    if owner is None:
        return query.where(~select(account_runs.c.run_id).where(account_runs.c.run_id == runs.c.id).exists())
    return query.join(account_runs, account_runs.c.run_id == runs.c.id).where(account_runs.c.owner == owner)


def create_run(engine, dataset, interval, key, owner=None):
    lookup = scope(select(runs), owner)
    lookup = lookup.where((account_runs.c.client_key if owner else runs.c.request_key) == key)

    def previous_id():
        with engine.connect() as db:
            previous = db.execute(lookup).mappings().one_or_none()
        if previous and (previous["dataset_id"], previous["interval"]) != (dataset, interval):
            raise Conflict("Request key already used for different input")
        return previous["id"] if previous else None

    previous = previous_id()
    if previous:
        return previous
    if dataset == meter.DATASET_ID:
        if not model_slots.acquire(blocking=False):
            raise ModelBusy("Model is busy. Retry with the same request key.")
        try:
            model = meter.run_model(interval)
        except (OSError, TimeoutExpired, RuntimeError, ValueError) as exc:
            raise ModelBusy("Forecast unavailable. Retry with the same request key.") from exc
        finally:
            model_slots.release()
        report = {"provider": "member1/gridguardian_forecast_v1", "model": model}
    elif dataset == DATASET["id"]:
        history = [reading(i) for i in range(interval + 1)]
        model = model_fixture(history)
        report = {"provider": "demo-fixture", "model": model}
    else:
        report = building_report(engine, owner, dataset, interval)
    run_id = str(uuid4())
    report = investigate(run_id, dataset, interval, report)
    try:
        with engine.begin() as db:
            db.execute(insert(runs).values(id=run_id, dataset_id=dataset, interval=interval,
                request_key=str(uuid4()) if owner else key, report=report))
            if owner:
                db.execute(insert(account_runs).values(run_id=run_id, owner=owner, client_key=key, created=int(time())))
    except IntegrityError:
        previous = previous_id()
        if previous:
            return previous
        raise
    return run_id


def get_run(engine, run_id, owner=None):
    query = select(runs, decisions.c.choice, decisions.c.recorded_at).select_from(runs.outerjoin(decisions))
    with engine.connect() as db:
        row = db.execute(scope(query, owner).where(runs.c.id == run_id)).mappings().one_or_none()
    if row is None:
        raise UnknownRun(run_id)
    return {k: v for k, v in row.items() if k != "request_key"}


def decide(engine, run_id, choice, owner=None, recommendation_id=None):
    run = get_run(engine, run_id, owner)
    report = run["report"]
    if not report["recommendation"]:
        raise Conflict("No recommendation to decide")
    workflow = report.get("workflow")
    selected = None
    if recommendation_id is not None and (choice == "rejected" or not workflow):
        raise Conflict("This decision does not accept an option ID")
    if workflow and choice == "approved":
        ids = [r["recommendation_id"] for r in workflow["recommendations"]]
        selected = recommendation_id if recommendation_id is not None else ids[0]
        if selected not in ids:
            raise Conflict("Unknown recommendation for this run")
    recorded = datetime.now(UTC).isoformat()
    try:
        with engine.begin() as db:
            # The unique insert serializes competing decisions before any resume.
            db.execute(insert(decisions).values(run_id=run_id, choice=choice, recorded_at=recorded))
            if workflow:
                finish(db, run, choice, selected, owner, recorded)
                db.execute(update(runs).where(runs.c.id == run_id).values(report=report))
    except IntegrityError:
        saved = get_run(engine, run_id, owner)
        previous = saved["report"].get("workflow", {}).get("approval_decision") or {}
        if saved["choice"] != choice or previous.get("approved_recommendation_id") != selected:
            raise Conflict("A different decision was already recorded")
    return get_run(engine, run_id, owner)


def verify(engine, run_id, owner):
    run = get_run(engine, run_id, owner)
    report = run["report"]
    workflow = report.get("workflow")
    if not workflow or run["choice"] != "approved":
        raise Conflict("Verification requires an approved workflow")
    if workflow["status"] == "AWAITING_READINGS":
        with engine.begin() as db:
            refresh_verification(db, run)
            if report["workflow"]["status"] == "COMPLETED":
                db.execute(update(runs).where(runs.c.id == run_id).values(report=report))
    return get_run(engine, run_id, owner)
