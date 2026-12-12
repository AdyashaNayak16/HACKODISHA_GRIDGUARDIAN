from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.integrations import meter
from backend.integrations.demo import DATASET, VALUES, reading
from backend.services.analysis import create_run, decide, get_run

router = APIRouter(prefix="/api/v1")


def engine(request: Request):
    return request.app.state.engine


class AnalysisRequest(BaseModel):
    dataset_id: str = Field(max_length=64)
    interval: int = Field(ge=0, strict=True)


class Decision(BaseModel):
    choice: Literal["approved", "rejected"]


def check_dataset(dataset_id):
    if dataset_id not in (DATASET["id"], meter.DATASET_ID):
        raise HTTPException(404, "Unknown dataset")


@router.get("/datasets")
def datasets():
    return [DATASET, meter.metadata()]


@router.get("/datasets/{dataset_id}/readings")
def readings(dataset_id: str, offset: int = Query(0, ge=0), limit: int = Query(96, ge=1, le=672)):
    check_dataset(dataset_id)
    if dataset_id == meter.DATASET_ID:
        return meter.readings(offset, limit)
    return [reading(i) for i in range(offset, min(offset + limit, len(VALUES)))]


@router.post("/analyses", status_code=201)
def analyze(body: AnalysisRequest, idempotency_key: Annotated[str, Header(min_length=1, max_length=128)],
            db=Depends(engine)):
    check_dataset(body.dataset_id)
    if body.dataset_id == meter.DATASET_ID:
        if not meter.HISTORY <= body.interval <= len(meter.meter()) - meter.HORIZON:
            raise HTTPException(422, "Interval requires seven prior days and a full replay horizon")
    elif body.interval >= len(VALUES):
        raise HTTPException(422, "Interval outside dataset")
    return {"id": create_run(db, body.dataset_id, body.interval, idempotency_key)}


@router.get("/analyses/{run_id}")
def analysis(run_id: UUID, db=Depends(engine)):
    return get_run(db, str(run_id))


@router.put("/analyses/{run_id}/decision")
def decision(run_id: UUID, body: Decision, db=Depends(engine)):
    return decide(db, str(run_id), body.choice)
