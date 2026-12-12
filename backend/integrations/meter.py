"""Adapter for the versioned MT_156 replay and Member 1's inference runtime."""
import json
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd

ML_DIR = Path(__file__).resolve().parents[2] / "ML"
DATASET_ID = "mt156-v1"
HISTORY = 672
HORIZON = 96


@lru_cache(maxsize=1)
def meter():
    frame = pd.read_csv(ML_DIR / "MT_156_clean.csv", index_col=0, parse_dates=True)
    return frame["kw"]


def metadata():
    return {"id": DATASET_ID, "meter": "MT_156", "unit": "kW",
            "source": "UCI ElectricityLoadDiagrams20112014", "timezone": "Portugal local time",
            "interval_minutes": 15, "interval_count": len(meter()),
            "first_analysis_interval": HISTORY, "last_analysis_interval": len(meter()) - HORIZON}


def readings(offset, limit):
    return [{"interval": i, "timestamp": ts.isoformat(), "kw": float(value)}
            for i, (ts, value) in enumerate(meter().iloc[offset:offset + limit].items(), offset)]


def run_model(interval):
    history = meter().iloc[interval - HISTORY:interval]
    target = meter().index[interval]
    payload = {"history": {t.isoformat(): v for t, v in history.items()},
               "target": target.isoformat(), "actual_kw": float(meter().iloc[interval])}
    # Member 1 resolves the model relative to cwd. Isolate that requirement per call.
    process = subprocess.run([sys.executable, str(Path(__file__).with_name("ml_worker.py"))],
                             input=json.dumps(payload), text=True, capture_output=True,
                             timeout=60, cwd=ML_DIR)
    if process.returncode:
        raise RuntimeError("ML inference failed")
    return json.loads(process.stdout)
