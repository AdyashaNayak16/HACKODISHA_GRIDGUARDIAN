import joblib
import pandas as pd
from xgboost import XGBRegressor
from preprocess import load_meter

FEATURES = ["hour", "dayofweek", "lag_1d", "lag_1w"]

s = load_meter("MT_156")
f = pd.DataFrame({"kw": s})
f["hour"] = f.index.hour + f.index.minute / 60
f["dayofweek"] = f.index.dayofweek
f["lag_1d"] = s.shift(96)
f["lag_1w"] = s.shift(672)
f = f.dropna()

train = f[:"2013-12-31"].drop(f["2012-08":"2012-09"].index)
test = f["2014-01-01":"2014-09-30"]

model = XGBRegressor(n_estimators=200, max_depth=6, learning_rate=0.1)
model.fit(train[FEATURES], train["kw"])
mae = (test["kw"] - model.predict(test[FEATURES])).abs().mean()
print("Test MAE (kW):", round(mae, 2))

joblib.dump(model, "retrained_model.joblib")
