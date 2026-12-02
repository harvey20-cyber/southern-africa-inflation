"""
Step 8 - Tableau-ready extracts (long format, one CSV per view).
Outputs in tableau/:
  inflation_long.csv     date, country, inflation, depreciation, oil/food growth, fed funds
  drivers_long.csv       date, driver, value (levels of the global shocks)
  longrun_effects.csv    country, spec, driver, shock, effect and 95% CI, p-value, significant
  forecasts.csv          country, date, kind (History/Forecast/Released), value, lo80, hi80
"""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tableau"
OUT.mkdir(exist_ok=True)
NAMES = {"zaf": "South Africa", "nam": "Namibia", "mwi": "Malawi"}

p = pd.read_csv(ROOT / "data" / "panel_monthly.csv", parse_dates=["date"])
p = p[(p.date >= "2010-01-01") & (p.date <= "2026-08-01")]

rows = []
for cc, name in NAMES.items():
    dep = "dep_mwk" if cc == "mwi" else "dep_zar"
    fx = "mwk_usd" if cc == "mwi" else "zar_usd"
    rows.append(pd.DataFrame({
        "date": p.date, "country": name, "inflation": p[f"inf_{cc}"], "currency_per_usd": p[fx],
        "depreciation": p[dep], "oil_growth": p.oil_g, "food_growth": p.food_g,
        "fed_funds": p.fed_funds, "sarb_repo": p.sarb_repo}))
pd.concat(rows).round({c: 4 for c in ["inflation","currency_per_usd","depreciation","oil_growth","food_growth","fed_funds","sarb_repo"]}).to_csv(OUT / "inflation_long.csv", index=False)

labels = {"oil_usd": "Brent crude (US$ a barrel)", "food_idx": "Global food prices (IMF index)",
          "zar_usd": "Rand per US$", "mwk_usd": "Kwacha per US$",
          "fed_funds": "US federal funds rate (%)", "sarb_repo": "SARB repo rate (%)"}
d = p.melt(id_vars="date", value_vars=list(labels), var_name="code", value_name="value")
d["driver"] = d.code.map(labels)
d[["date", "driver", "value"]].round({"value": 4}).to_csv(OUT / "drivers_long.csv", index=False)

lr = pd.read_csv(ROOT / "output" / "ardl_longrun.csv")
scale = lr.variable.map(lambda v: 1.0 if ("interest" in v or "Policy" in v) else 10.0)
out = pd.DataFrame({
    "country": lr.country, "spec": lr.spec, "driver": lr.variable,
    "shock": lr.variable.map(lambda v: "+1 pp" if ("interest" in v or "Policy" in v) else "+10% a year"),
    "effect_pp": lr.coef * scale, "ci_low": (lr.coef - 1.96 * lr.se) * scale,
    "ci_high": (lr.coef + 1.96 * lr.se) * scale, "p_value": lr.p,
    "significant_5pct": (lr.p < 0.05).map({True: "Significant", False: "Not significant"})})
out.round(4).to_csv(OUT / "longrun_effects.csv", index=False)

import json
fj = json.load(open(ROOT / "output" / "forecast.json"))
outt = pd.read_csv(ROOT / "data" / "raw" / "outturns.csv")
f = []
for cc, o in fj.items():
    for dt, v in zip(o["history"]["dates"], o["history"]["values"]):
        f.append({"country": NAMES[cc], "date": dt + "-01", "kind": "History", "value": v, "lo80": None, "hi80": None})
    last = o["history"]["dates"][-1] + "-01", o["history"]["values"][-1]
    f.append({"country": NAMES[cc], "date": last[0], "kind": "Forecast", "value": last[1], "lo80": last[1], "hi80": last[1]})
    for pt in o["path"]:
        f.append({"country": NAMES[cc], "date": pt["date"] + "-01", "kind": "Forecast", "value": round(pt["forecast"], 3),
                  "lo80": round(pt["lo80"], 3), "hi80": round(pt["hi80"], 3)})
for _, x in outt.iterrows():
    f.append({"country": NAMES[x.country], "date": x.date + "-01", "kind": "Released since", "value": x.inflation_yoy,
              "lo80": None, "hi80": None})
pd.DataFrame(f).to_csv(OUT / "forecasts.csv", index=False)
print("Tableau extracts written to", OUT)

# One row per country, month and series (Actual / Forecast / Lower 80% / Upper 80% / Released), from 2022
fs = pd.read_csv(OUT / "forecasts.csv")
srows = []
for _, r in fs.iterrows():
    if r.kind == "History":
        srows.append((r.country, r.date, "Actual", r.value))
    elif r.kind == "Forecast":
        srows += [(r.country, r.date, "Forecast", r.value), (r.country, r.date, "Lower 80%", r.lo80),
                  (r.country, r.date, "Upper 80%", r.hi80)]
    else:
        srows.append((r.country, r.date, "Released since Aug 2026", r.value))
fs2 = pd.DataFrame(srows, columns=["country", "date", "series", "value"])
fs2[fs2.date >= "2022-01-01"].to_csv(OUT / "forecasts_series.csv", index=False)
print("forecasts_series.csv written")
