"""
Step 6 - Inflation forecasting.
Direct h-step forecasts (h = 1..12) from three models, evaluated out of sample
with an expanding window (forecast origins Aug 2022 onward):
  RW   : no-change benchmark,             pi(t+h) = pi(t)
  AR   : pi(t+h) = a + b0 pi(t) + b1 pi(t-1) + b2 pi(t-2)
  ARDL : AR terms + current global drivers (oil, food, depreciation, US rate)
Then produces Sep 2026 - Aug 2027 forecasts with 80% bands from out-of-sample RMSEs.
Outputs: output/forecast_eval.csv, output/forecasts.csv, output/forecast.json
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
df = pd.read_csv(ROOT / "data" / "panel_monthly.csv", parse_dates=["date"], index_col="date")
d = df.loc["2010-01-01":"2026-08-01"].copy()
DEP = {"zaf": "dep_zar", "nam": "dep_nad", "mwi": "dep_mwk"}
H = 12
FIRST_ORIGIN = pd.Timestamp("2022-08-01")
Z80 = 1.2816


def design(cc, model):
    y = d[f"inf_{cc}"]
    cols = {"const": pd.Series(1.0, index=d.index)}
    if model in ("AR", "ARDL"):
        for i in range(3):
            cols[f"y_L{i}"] = y.shift(i)
    if model == "ARDL":
        for v in ["oil_g", "food_g", DEP[cc], "fed_funds"]:
            cols[v] = d[v]
    return y, pd.DataFrame(cols)


def fit_predict(y, X, origin, h):
    """Train on targets y(t+h) with t + h <= origin; predict y(origin + h)."""
    target = y.shift(-h)
    train = X.loc[:origin - pd.DateOffset(months=h)].dropna()
    tgt = target.loc[train.index]
    ok = tgt.notna()
    b, *_ = np.linalg.lstsq(train[ok].values, tgt[ok].values, rcond=None)
    return float(X.loc[origin].values @ b)


eval_rows, fc_rows, out = [], [], {}
for cc in DEP:
    y = d[f"inf_{cc}"]
    errs = {m: {h: [] for h in range(1, H + 1)} for m in ("RW", "AR", "ARDL")}
    for h in range(1, H + 1):
        origins = [o for o in d.loc[FIRST_ORIGIN:].index if o + pd.DateOffset(months=h) <= d.index[-1]]
        for o in origins:
            actual = y.loc[o + pd.DateOffset(months=h)]
            errs["RW"][h].append(actual - y.loc[o])
            for m in ("AR", "ARDL"):
                yy, X = design(cc, m)
                errs[m][h].append(actual - fit_predict(yy, X, o, h))
    rmse = {m: {h: float(np.sqrt(np.mean(np.square(errs[m][h])))) for h in range(1, H + 1)} for m in errs}
    for h in range(1, H + 1):
        eval_rows.append({"country": cc, "h": h, "n_forecasts": len(errs["RW"][h]),
                          **{f"rmse_{m}": rmse[m][h] for m in rmse},
                          "ratio_AR_vs_RW": rmse["AR"][h] / rmse["RW"][h],
                          "ratio_ARDL_vs_RW": rmse["ARDL"][h] / rmse["RW"][h]})
    avg = {m: np.mean([rmse[m][h] / rmse["RW"][h] for h in range(1, H + 1)]) for m in rmse}
    best = min(avg, key=avg.get)

    # final forecasts from the last observation (Aug 2026)
    origin = d.index[-1]
    path = []
    for h in range(1, H + 1):
        if best == "RW":
            f = float(y.loc[origin])
        else:
            yy, X = design(cc, best)
            # re-estimate on all data available at the origin
            f = fit_predict(yy, X, origin, h)
        se = rmse[best][h]
        date = (origin + pd.DateOffset(months=h)).strftime("%Y-%m")
        path.append({"date": date, "forecast": f, "lo80": f - Z80 * se, "hi80": f + Z80 * se})
        fc_rows.append({"country": cc, "model": best, "h": h, "date": date, "forecast": f,
                        "lo80": f - Z80 * se, "hi80": f + Z80 * se})
    out[cc] = {"best_model": best, "avg_rmse_ratio": avg, "rmse": rmse, "path": path,
               "history": {"dates": [x.strftime("%Y-%m") for x in y.loc["2019-01-01":].index],
                           "values": y.loc["2019-01-01":].round(3).tolist()}}
    print(cc, "best:", best, {k: round(v, 3) for k, v in avg.items()})

pd.DataFrame(eval_rows).round(4).to_csv(OUT / "forecast_eval.csv", index=False)
pd.DataFrame(fc_rows).round(3).to_csv(OUT / "forecasts.csv", index=False)
json.dump(out, open(OUT / "forecast.json", "w"), indent=1)
ev = pd.DataFrame(eval_rows)
print(ev[ev.h.isin([1, 3, 6, 12])][["country", "h", "n_forecasts", "rmse_RW", "rmse_AR", "rmse_ARDL"]].round(2).to_string(index=False))
print(pd.DataFrame(fc_rows)[lambda x: x.h.isin([1, 2, 3, 6, 12])].round(2).to_string(index=False))
