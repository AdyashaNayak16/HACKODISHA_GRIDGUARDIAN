import joblib
import pandas as pd

model = joblib.load("gridguardian_forecast_v1.joblib")

def predict_kw(history, timestamps):
    ts = pd.DatetimeIndex(timestamps)
    X_new = pd.DataFrame({
        "hour": ts.hour + ts.minute / 60,
        "dayofweek": ts.dayofweek,
        "lag_1d": history.reindex(ts - pd.Timedelta(days=1)).values,
        "lag_1w": history.reindex(ts - pd.Timedelta(days=7)).values,
    }, index=ts)
    return pd.Series(model.predict(X_new), index=ts, name="expected_kw")

def anomaly_score(actual_kw, expected_kw, threshold=44):
    score = abs(actual_kw - expected_kw)
    return {"anomaly_score": round(score, 2), "is_anomaly": bool(score > threshold)}
