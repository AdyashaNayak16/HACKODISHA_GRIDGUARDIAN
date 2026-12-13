from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from sqlalchemy import select
from backend.account_tables import buildings, account_runs
from backend.storage import decisions, runs
from backend.routes.auth import principal, require_user, throttle
from backend.services.buildings import metadata, owned_building, reading_window
from backend.integrations import meter
from backend.integrations.demo import DATASET, VALUES, reading
from backend.services.analysis import create_run, decide, get_run, verify

router = APIRouter(prefix="/api/v1")


def engine(request: Request):
    return request.app.state.engine


class AnalysisRequest(BaseModel):
    dataset_id: str = Field(max_length=64)
    interval: int = Field(ge=0, le=2_147_483_647, strict=True)


class Decision(BaseModel):
    choice: Literal["approved", "rejected"]
    recommendation_id: str | None = Field(default=None, min_length=1, max_length=128)


@router.get("/datasets")
def datasets(owner=Depends(principal), db=Depends(engine)):
    private = []
    if owner:
        with db.connect() as conn:
            rows = conn.execute(select(buildings).where(buildings.c.owner == owner).order_by(buildings.c.name)).mappings()
            private = [metadata(row) for row in rows]
    return private + [DATASET, meter.metadata()]


@router.get("/datasets/{dataset_id}/readings")
def readings(dataset_id: str, offset: int = Query(0, ge=0, le=2_147_483_647), limit: int = Query(96, ge=1, le=672),
             owner=Depends(principal), db=Depends(engine)):
    if dataset_id not in (DATASET["id"], meter.DATASET_ID):
        with db.connect() as conn:
            owned_building(conn, dataset_id, owner)
            return reading_window(conn, dataset_id, offset, limit)
    if dataset_id == meter.DATASET_ID:
        return meter.readings(offset, limit)
    return [reading(i) for i in range(offset, min(offset + limit, len(VALUES)))]


@router.post("/analyses", status_code=201)
def analyze(body: AnalysisRequest, idempotency_key: Annotated[str, Header(min_length=1, max_length=128, pattern=r"^\S+$")],
            request: Request, db=Depends(engine), owner=Depends(principal)):
    throttle(request, account=owner or "demo")
    if body.dataset_id == meter.DATASET_ID:
        if not meter.HISTORY <= body.interval <= len(meter.meter()) - meter.HORIZON:
            raise HTTPException(422, "Interval requires seven prior days and a full replay horizon")
    elif body.dataset_id == DATASET["id"] and body.interval >= len(VALUES):
        raise HTTPException(422, "Interval outside dataset")
    elif body.dataset_id not in (meter.DATASET_ID, DATASET["id"]):
        with db.connect() as conn:
            owned_building(conn, body.dataset_id, owner)
    return {"id": create_run(db, body.dataset_id, body.interval, idempotency_key, owner)}


@router.get("/analyses")
def history(dataset_id: str | None = Query(None, min_length=1, max_length=64),
            offset: int = Query(0, ge=0, le=2_147_483_647), limit: int = Query(50, ge=1, le=100),
            user=Depends(require_user), db=Depends(engine)):
    query = (select(runs.c.id, runs.c.dataset_id, runs.c.interval, account_runs.c.created, decisions.c.choice)
             .select_from(runs.join(account_runs).outerjoin(decisions))
             .where(account_runs.c.owner == user["id"]))
    if dataset_id:
        query = query.where(runs.c.dataset_id == dataset_id)
    with db.connect() as conn:
        return conn.execute(query.order_by(account_runs.c.created.desc(), runs.c.id.desc())
                            .offset(offset).limit(limit)).mappings().all()


@router.get("/analyses/{run_id}")
def analysis(run_id: UUID, db=Depends(engine), owner=Depends(principal)):
    return get_run(db, str(run_id), owner)


@router.put("/analyses/{run_id}/decision")
def decision(run_id: UUID, body: Decision, db=Depends(engine), owner=Depends(principal)):
    return decide(db, str(run_id), body.choice, owner, body.recommendation_id)

@router.post("/analyses/{run_id}/verification")
def verification(run_id: UUID, db=Depends(engine), owner=Depends(principal)):
    return verify(db, str(run_id), owner)
