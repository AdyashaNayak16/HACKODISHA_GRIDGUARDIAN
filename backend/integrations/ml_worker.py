"""Execute only in the dedicated child process launched by meter.run_model."""
import json
import sys
from pathlib import Path

import pandas as pd

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    from gridguardian_ml import anomaly_score, predict_kw

    data = json.load(sys.stdin)
    history = pd.Series(data["history"], dtype=float)
    history.index = pd.DatetimeIndex(history.index)
    timestamps = pd.date_range(data["target"], periods=96, freq="15min")
    forecast = predict_kw(history, timestamps)
    actual = data["actual_kw"]
    expected = float(forecast.iloc[0])
    result = {"actual_kw": actual, "expected_kw": expected, "timestamp": data["target"],
              **anomaly_score(actual, expected),
              "forecast": [{"timestamp": t.isoformat(), "expected_kw": float(v)}
                           for t, v in forecast.items()]}
    print(json.dumps(result, allow_nan=False))
