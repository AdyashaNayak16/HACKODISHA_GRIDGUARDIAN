# GridGuardian ML: how to call it
Files needed: gridguardian_ml.py, gridguardian_forecast_v1.joblib
Runtime: Python 3.13.7, pandas 3.0.3, numpy 2.4.0, xgboost 3.2.0, joblib 1.5.3
Forecast: predict_kw(history, timestamps) -> pandas Series expected_kw (kW)
history: kW Series on a 15-minute index, needs 7 days before the first timestamp
timestamps: 96 future 15-minute steps (24 h)
Anomaly: anomaly_score(actual_kw, expected_kw) -> {anomaly_score, is_anomaly}
Score direction: higher = more anomalous, threshold 44 kW
Examples: fixtures.json (normal and anomalous), verification_example.json
Data details: data_dictionary.md
