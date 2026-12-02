"""
Step 7 - Export results as JSON files ({rows, meta}) for the interactive dashboard.
Each file carries the code that produced it, read from disk, so readers can check it.
"""
import json
import math
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
DASH = OUT / "dashboard"
DASH.mkdir(exist_ok=True)
CODE = ROOT / "code"
NAMES = {"zaf": "South Africa", "nam": "Namibia", "mwi": "Malawi"}


def code_meta(*files, inputs=None):
    m = [{"label": f, "value": (CODE / f).read_text(), "type": "code", "lang": "python"} for f in files]
    if inputs:
        m.append({"label": "Input", "value": inputs})
    return m


def clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def write(name, df, meta):
    rows = [{k: clean(v) for k, v in r.items()} for r in df.to_dict(orient="records")]
    json.dump({"rows": rows, "meta": meta}, open(DASH / f"{name}.json", "w"), ensure_ascii=False)
    print(name, len(rows), "rows", round((DASH / f"{name}.json").stat().st_size / 1024), "KB")


# 1. monthly panel ------------------------------------------------------------
p = pd.read_csv(ROOT / "data" / "panel_monthly.csv", parse_dates=["date"])
p = p[(p.date >= "2010-01-01") & (p.date <= "2026-08-01")].copy()
p["date"] = p.date.dt.strftime("%Y-%m-%d")
cols = ["date", "inf_zaf", "inf_nam", "inf_mwi", "oil_usd", "oil_g", "food_idx", "food_g",
        "zar_usd", "dep_zar", "mwk_usd", "dep_mwk", "fed_funds", "sarb_repo"]
write("panel", p[cols].round(3), code_meta("01_build_data.py", inputs="data/raw/global_series.csv, data/raw/country_cpi.csv (FRED, World Bank GEM, Stats SA, NSO Malawi, SARB)"))

# 2. long-run coefficients ----------------------------------------------------------
lr = pd.read_csv(OUT / "ardl_longrun.csv")
lr["ci_lo"] = lr.coef - 1.96 * lr.se
lr["ci_hi"] = lr.coef + 1.96 * lr.se
# effect of a standard shock: 10% rise in oil/food, 10% depreciation, +1pp in interest rates
scale = lr.variable.map(lambda v: 1.0 if "interest" in v or "Policy" in v else 10.0)
lr["shock"] = lr.variable.map(lambda v: "+1 pp" if ("interest" in v or "Policy" in v) else "+10%")
lr["effect"] = lr.coef * scale
lr["effect_lo"] = lr.ci_lo * scale
lr["effect_hi"] = lr.ci_hi * scale
lr["key"] = lr.country + "|" + lr.spec + "|" + lr.variable
lr = lr[["key", "country", "spec", "variable", "shock", "coef", "se", "p", "effect", "effect_lo", "effect_hi"]]
write("longrun", lr.round(6), code_meta("03_econometrics.py", "lib_econ.py", inputs="data/panel_monthly.csv"))

# 3. model summary / bounds test ----------------------------------------------------
s = pd.read_csv(OUT / "ardl_summary.csv")
d = pd.read_csv(OUT / "diagnostics.csv")
s = s.merge(d[["country", "bg_p", "bp_p", "jb_p", "reset_p", "cusum_stable", "cusumsq_stable"]], on="country")
s["F_10pct_I0"], s["F_10pct_I1"] = 2.45, 3.52


def evidence(F):
    if F > 4.01:
        return "Yes (5% level)"
    if F > 3.52:
        return "Yes at 10%, inconclusive at 5%"
    if F > 2.45:
        return "Inconclusive"
    return "No"


s["evidence"] = s.bounds_F.map(evidence)
s["cusum_stable"] = s.cusum_stable.map({True: "Stable", False: "Unstable"})
s["cusumsq_stable"] = s.cusumsq_stable.map({True: "Stable", False: "Unstable"})
write("models", s.round(4), code_meta("03_econometrics.py", "lib_econ.py", inputs="data/panel_monthly.csv"))

# 4. robustness ---------------------------------------------------------------------
r = pd.read_csv(OUT / "robustness.csv")
r["key"] = r.country + "|" + r.spec
r = r[["key", "country", "spec", "ardl_order", "nobs", "bounds_F", "verdict_F", "ect"]]
write("robustness", r.round(4), code_meta("03_econometrics.py", "lib_econ.py", inputs="data/panel_monthly.csv"))

# 5. unit roots -----------------------------------------------------------------------
u = pd.read_csv(OUT / "unit_roots.csv")
labels = {"inf_zaf": "Inflation, South Africa", "inf_nam": "Inflation, Namibia", "inf_mwi": "Inflation, Malawi",
          "oil_g": "Oil price growth", "food_g": "Food price growth", "dep_zar": "Rand depreciation",
          "dep_mwk": "Kwacha depreciation", "fed_funds": "US fed funds rate", "sarb_repo": "SARB repo rate"}
u["label"] = u.variable.map(labels)
u = u[["variable", "label", "adf_level_c", "adf_level_c_p", "pp_level_c", "pp_level_c_p",
       "adf_diff_c", "adf_diff_c_p", "pp_diff_c", "pp_diff_c_p", "order"]]
write("unitroots", u.round(4), code_meta("03_econometrics.py", "lib_econ.py", inputs="data/panel_monthly.csv"))

# 6. forecasts + history + outturns -----------------------------------------------------
fj = json.load(open(OUT / "forecast.json"))
outt = pd.read_csv(ROOT / "data" / "raw" / "outturns.csv")
rows = []
for cc, o in fj.items():
    for dt, v in zip(o["history"]["dates"], o["history"]["values"]):
        rows.append({"key": f"{cc}|{dt}", "country": NAMES[cc], "date": dt + "-01", "kind": "History",
                     "value": v, "lo80": None, "hi80": None, "model": None})
    for pt in o["path"]:
        rows.append({"key": f"{cc}|{pt['date']}|f", "country": NAMES[cc], "date": pt["date"] + "-01", "kind": "Forecast",
                     "value": round(pt["forecast"], 3), "lo80": round(pt["lo80"], 3), "hi80": round(pt["hi80"], 3),
                     "model": o["best_model"]})
for _, x in outt.iterrows():
    rows.append({"key": f"{x.country}|{x.date}|a", "country": NAMES[x.country], "date": x.date + "-01",
                 "kind": "Released since", "value": x.inflation_yoy, "lo80": None, "hi80": None, "model": x.source})
write("forecasts", pd.DataFrame(rows), code_meta("04_forecast.py", inputs="data/panel_monthly.csv; outturns from data/raw/outturns.csv"))

# 7. forecast accuracy -----------------------------------------------------------------
ev = pd.read_csv(OUT / "forecast_eval.csv")
ev["country"] = ev.country.map(NAMES)
ev["key"] = ev.country + "|" + ev.h.astype(str)
write("accuracy", ev[["key", "country", "h", "n_forecasts", "rmse_RW", "rmse_AR", "rmse_ARDL"]].round(3),
      code_meta("04_forecast.py", inputs="data/panel_monthly.csv"))
