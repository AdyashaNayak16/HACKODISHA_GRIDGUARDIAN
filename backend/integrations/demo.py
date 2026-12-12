"""Synthetic single-meter replay. Replace these adapters with teammate contracts."""
from datetime import UTC, datetime, timedelta

DATASET = {"id": "campus-demo-v1", "meter": "campus-main", "unit": "kWh",
           "interval_minutes": 60, "source": "synthetic", "interval_count": 5}
VALUES = (90, 91, 89, 140, 94)


def reading(index):
    start = datetime(2026, 12, 1, 8, tzinfo=UTC) + timedelta(hours=index)
    return {"interval": index, "start": start.isoformat(), "kwh": VALUES[index]}


def model_fixture(history):
    actual = history[-1]["kwh"]
    return {"expected_kwh": 90, "actual_kwh": actual, "flagged": abs(actual - 90) >= 25}


def graph_fixture(prediction, interval):
    if prediction["flagged"]:
        return {"evidence_interval": interval, "diagnosis": "Demand outside demo range. Cause unknown.",
                "recommendation": "Review operating schedule in simulation."}
    return {"evidence_interval": interval, "diagnosis": "Demand within demo range.", "recommendation": None}
