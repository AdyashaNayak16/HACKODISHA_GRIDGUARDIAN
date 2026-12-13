"""Private 15-minute meter imports and per-building historical baselines."""
import csv
import io
import math
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

import numpy as np
from fastapi import HTTPException
from sqlalchemy import select

from backend.account_tables import buildings, points

WEEK = 7 * 96
WARMUP = 2 * WEEK
MAX_ROWS = 10000


def owned_building(db, building_id, owner):
    row = db.execute(select(buildings).where(buildings.c.id == building_id,
                                             buildings.c.owner == owner)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Unknown building")
    return row


def metadata(row):
    return {"id": row["id"], "meter": row["name"], "timezone": row["timezone"], "unit": "kW",
            "source": "building", "interval_minutes": 15, "interval_count": row["count"],
            "readings_needed_for_analysis": max(0, WARMUP + 1 - row["count"]),
            "readings_needed_for_forecast": max(0, WARMUP - row["count"]),
            "first_analysis_interval": WARMUP, "last_analysis_interval": row["count"] - 1}


def normalize_reading(timestamp, raw_value, zone, multiplier=1, line=1):
    try:
        ts = datetime.fromisoformat(timestamp)
        value = float(raw_value) * multiplier
    except ValueError as exc:
        raise ValueError(f"Line {line}: invalid timestamp or value") from exc
    if not math.isfinite(value) or not 0 <= value <= 1e9:
        raise ValueError(f"Line {line}: expected finite, nonnegative interval consumption")
    if ts.tzinfo is None:
        if ts.replace(tzinfo=zone, fold=0).utcoffset() != ts.replace(tzinfo=zone, fold=1).utcoffset():
            raise ValueError(f"Line {line}: use an explicit UTC offset for the clock change")
        ts = ts.replace(tzinfo=zone)
    if ts.minute % 15 or ts.second or ts.microsecond:
        raise ValueError(f"Line {line}: timestamps must start on quarter hours")
    ts = ts.astimezone(UTC)
    if ts.year < 1900 or ts.year > 9998 or ts.minute % 15 or ts.second or ts.microsecond:
        raise ValueError(f"Line {line}: expected a UTC quarter hour between 1900 and 9998")
    return ts, value


def parse_csv(raw, timezone):
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        header = next(reader, [])
        if header not in (["timestamp","kw"], ["timestamp","kwh"]):
            raise ValueError("Use the header timestamp,kw or timestamp,kwh")
        rows = []
        previous = None
        zone = ZoneInfo(timezone)
        multiplier = 4 if header[1] == "kwh" else 1
        for line, record in enumerate(reader, 2):
            if len(rows) >= MAX_ROWS or len(record) != 2:
                raise ValueError(f"Line {line}: expected two columns; maximum {MAX_ROWS} readings")
            ts, value = normalize_reading(*record, zone, multiplier, line)
            if previous and ts - previous != timedelta(minutes=15):
                raise ValueError(f"Line {line}: expected the next consecutive 15-minute reading")
            rows.append({"timestamp": ts.isoformat(), "kw": value})
            previous = ts
        if not rows:
            raise ValueError("The CSV contains no readings")
        return rows
    except (ValueError, csv.Error, OverflowError) as exc:
        raise HTTPException(422, str(exc))


def reading_window(db, building_id, start, count):
    query = select(points.c.interval, points.c.timestamp, points.c.kw).where(
        points.c.building == building_id, points.c.interval >= start).order_by(points.c.interval).limit(count)
    return [dict(r) for r in db.execute(query).mappings()]


def fit_baseline(rows, zone):

    def slot(row):
        local = datetime.fromisoformat(row["timestamp"]).astimezone(zone)
        return (local.hour, local.minute)

    # Fit on week one. Hold out week two to estimate typical replay errors.
    slots = defaultdict(list)
    for row in rows[:WEEK]:
        slots[slot(row)].append(row["kw"])
    baseline = {s: median(values) for s, values in slots.items()}
    validation = rows[WEEK:]
    errors = [abs(row["kw"] - baseline[slot(row)]) for row in validation]
    total = sum(row["kw"] for row in validation)
    wape = sum(errors) / total if total else None
    # This initial readiness policy is visible in the report and can be evaluated per site.
    if wape is not None and not math.isfinite(wape):
        wape = None
    threshold = float(np.percentile(errors, 95))
    return baseline, wape, threshold


def forecast(db, building):
    """Validate on the last seven days and project the next 24 elapsed hours."""
    count = building["count"]
    if count < WARMUP:
        raise HTTPException(422, "Forecasting requires 14 consecutive days of readings")
    rows = reading_window(db, building["id"], count - WARMUP, WARMUP)
    zone = ZoneInfo(building["timezone"])
    baseline, wape, threshold = fit_baseline(rows, zone)
    ready = wape is not None and wape <= 0.30
    last = datetime.fromisoformat(rows[-1]["timestamp"])
    predicted = []
    if ready:
        for step in range(1, 97):
            timestamp = last + timedelta(minutes=15 * step)
            local = timestamp.astimezone(zone)
            predicted.append({"timestamp": timestamp.isoformat(),
                              "expected_kw": baseline[local.hour, local.minute]})
    return {"building_id": building["id"], "provider": "building/time-of-day-median-v1",
            "interval_minutes": 15, "as_of": last.isoformat(), "validation_wape": wape,
            "calibration_status": "ready" if ready else "needs_review", "threshold_kw": threshold,
            "forecast": predicted}



def building_report(engine, owner, building_id, interval):
    with engine.connect() as db:
        building = owned_building(db, building_id, owner)
        if interval < WARMUP or interval >= building["count"]:
            raise HTTPException(422, "Scoring requires 14 previous days and one observed interval")
        rows = reading_window(db, building_id, interval - WARMUP, WARMUP + 1)
    zone = ZoneInfo(building["timezone"])
    baseline, wape, threshold = fit_baseline(rows[:-1], zone)
    ready = wape is not None and wape <= 0.30
    target = rows[-1]
    local = datetime.fromisoformat(target["timestamp"]).astimezone(zone)
    expected = baseline[local.hour, local.minute]
    score = abs(target["kw"] - expected)
    flagged = score > threshold if ready else None
    model = {"expected_kw": expected, "actual_kw": target["kw"], "timestamp": target["timestamp"],
             "threshold_kw": threshold, "anomaly_score": score, "is_anomaly": flagged,
             "validation_wape": wape, "calibration_status": "ready" if ready else "needs_review"}
    diagnosis = "The selected reading is within this building's historical error range."
    if not ready:
        diagnosis = "The baseline did not pass its holdout check. Alerts are withheld."
    elif flagged:
        diagnosis = "The deviation exceeds this building's historical 95th-percentile error."
    return {"provider": "building/time-of-day-median-v1", "model": model, "agent_provider": "baseline-rule",
            "diagnosis": diagnosis, "evidence_interval": interval,
            "recommendation": "Review the building schedule and meter log for this interval." if flagged else None}
