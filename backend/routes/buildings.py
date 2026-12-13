from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from backend.account_tables import buildings, points
from backend.routes.auth import require_user, throttle
from backend.services.buildings import forecast, metadata, normalize_reading, owned_building, parse_csv, reading_window

router = APIRouter(prefix="/api/v1/buildings")


class BuildingName(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$")


class Building(BuildingName):
    timezone: str = Field(min_length=1, max_length=80)


@router.post("", status_code=201)
def add_building(body: Building, request: Request, user=Depends(require_user)):
    throttle(request, account=user["id"])
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter a building name")
    try:
        ZoneInfo(body.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Use an IANA time zone such as Asia/Kolkata")
    row = dict(id=str(uuid4()), owner=user["id"], name=name, timezone=body.timezone, count=0)
    try:
        with request.app.state.engine.begin() as db:
            db.execute(insert(buildings).values(**row))
    except IntegrityError:
        raise HTTPException(409, "You already have a building with this name")
    return metadata(row)


@router.get("")
def list_buildings(request: Request, user=Depends(require_user)):
    with request.app.state.engine.connect() as db:
        rows = db.execute(select(buildings).where(buildings.c.owner == user["id"])
                          .order_by(buildings.c.name)).mappings()
        return [metadata(row) for row in rows]


@router.get("/{building_id}")
def get_building(building_id: str, request: Request, user=Depends(require_user)):
    with request.app.state.engine.connect() as db:
        row = owned_building(db, building_id, user["id"])
        recent = reading_window(db, building_id, max(0, row["count"] - 1), 1)
        return {**metadata(row), "last_reading": recent[0] if recent else None}


@router.patch("/{building_id}")
def rename_building(building_id: str, body: BuildingName, request: Request, user=Depends(require_user)):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter a building name")
    try:
        with request.app.state.engine.begin() as db:
            owned_building(db, building_id, user["id"])
            db.execute(update(buildings).where(buildings.c.id == building_id,
                       buildings.c.owner == user["id"]).values(name=name))
            return metadata(owned_building(db, building_id, user["id"]))
    except IntegrityError:
        raise HTTPException(409, "You already have a building with this name")


@router.get("/{building_id}/forecast")
def building_forecast(building_id: str, request: Request, user=Depends(require_user)):
    throttle(request, account=user["id"])
    with request.app.state.engine.connect() as db:
        return forecast(db, owned_building(db, building_id, user["id"]))


@router.get("/{building_id}/export", responses={200: {"content": {"text/csv": {}}}}, response_class=Response)
def export_csv(building_id: str, request: Request, offset: int = Query(0, ge=0, le=2_147_483_647),
               limit: int = Query(10000, ge=1, le=10000), user=Depends(require_user)):
    """Download one page of the account's meter readings as UTC timestamps and average kW."""
    throttle(request, account=user["id"])
    with request.app.state.engine.connect() as db:
        owned_building(db, building_id, user["id"])
        rows = reading_window(db, building_id, offset, limit)
    data = "timestamp,kw\r\n" + "".join(f"{r['timestamp']},{r['kw']}\r\n" for r in rows)
    return Response(data, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="readings.csv"'})


def save_readings(engine, owner, building_id, data, preview, interval=None):
    with engine.begin() as db:
        row = owned_building(db, building_id, owner)
        if interval is None:
            values = parse_csv(data, row["timezone"])
        else:
            try:
                timestamp, value = normalize_reading(data.timestamp, data.kw, ZoneInfo(row["timezone"]))
            except (ValueError, OverflowError) as exc:
                raise HTTPException(422, "Invalid reading. Use a valid 15-minute timestamp and kW value") from exc
            values = [{"timestamp": timestamp.isoformat(), "kw": value}]
        start = row["count"]
        if interval is not None and interval != start:
            existing = reading_window(db, building_id, interval, 1)
            if existing and all(existing[0][k] == v for k, v in values[0].items()):
                return existing[0]
            raise HTTPException(409, "Use the next interval. Existing readings cannot be overwritten")
        if start:
            last = db.scalar(select(points.c.timestamp).where(points.c.building == building_id,
                                                               points.c.interval == start - 1))
            if datetime.fromisoformat(last) + timedelta(minutes=15) != datetime.fromisoformat(values[0]["timestamp"]):
                raise HTTPException(409, "The upload must continue directly after the last saved reading")
        if not preview:
            updated = db.execute(update(buildings).where(buildings.c.id == building_id, buildings.c.owner == owner,
                buildings.c.count == start).values(count=start + len(values)))
            if updated.rowcount != 1:
                raise HTTPException(409, "Another upload changed this building. Preview again")
            db.execute(insert(points), [dict(v, building=building_id, interval=start+i) for i,v in enumerate(values)])
    if interval is not None:
        return {"interval": interval, **values[0]}
    return {"preview": preview, "rows": len(values), "first": values[0], "last": values[-1],
            "total_after_import": start + len(values)}


class Reading(BaseModel):
    timestamp: str = Field(min_length=16, max_length=40, pattern=r"^[0-9TtZz.:+ -]+$")
    kw: float = Field(ge=0, le=1e9, strict=True, allow_inf_nan=False)


@router.put("/{building_id}/readings/{interval}")
def append_reading(building_id: str, body: Reading, request: Request,
                   interval: int = Path(ge=0, le=2_147_483_646), user=Depends(require_user)):
    """Append one reading at interval_count. Repeating an identical reading is safe."""
    return save_readings(request.app.state.engine, user["id"], building_id, body, False, interval)


@router.post("/{building_id}/imports", openapi_extra={
    "requestBody": {"required": True, "content": {"text/csv": {
        "schema": {"type": "string"}, "example": "timestamp,kw\n2026-01-01T00:00:00Z,10.5"}}}
})
async def upload(building_id: str, request: Request, preview: bool = False, user=Depends(require_user)):
    throttle(request, account=user["id"])
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 1_048_576:
            raise HTTPException(413, "Upload at most 1 MiB per CSV")
        data.extend(chunk)
    return await run_in_threadpool(save_readings, request.app.state.engine, user["id"], building_id, data, preview)
