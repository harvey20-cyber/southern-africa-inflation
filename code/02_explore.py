"""
Step 2 - Exploratory data analysis and descriptive statistics.
Outputs: output/descriptives.csv, output/subperiod_means.csv, output/correlations.csv
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
df = pd.read_csv(ROOT / "data" / "panel_monthly.csv", parse_dates=["date"], index_col="date")
est = df.loc["2010-01-01":"2026-08-01"]

VARS = {
    "inf_zaf": "Inflation, South Africa (% y/y)",
    "inf_nam": "Inflation, Namibia (% y/y)",
    "inf_mwi": "Inflation, Malawi (% y/y)",
    "oil_g": "Brent oil price growth (% y/y, log)",
    "food_g": "Global food price growth (% y/y, log)",
    "dep_zar": "Rand / N$ depreciation vs US$ (% y/y, log)",
    "dep_mwk": "Kwacha depreciation vs US$ (% y/y, log)",
    "fed_funds": "US federal funds rate (%)",
    "sarb_repo": "SARB repo rate (%)",
}

rows = []
for v, label in VARS.items():
    s = est[v].dropna()
    rows.append({
        "variable": v, "label": label, "n": len(s), "mean": s.mean(), "sd": s.std(),
        "min": s.min(), "p50": s.median(), "max": s.max(),
        "skew": stats.skew(s), "kurtosis": stats.kurtosis(s, fisher=False),
        "jb_p": stats.jarque_bera(s).pvalue,
    })
desc = pd.DataFrame(rows).round(3)
desc.to_csv(OUT / "descriptives.csv", index=False)

periods = {"2010-2019": ("2010-01-01", "2019-12-01"),
           "2020-2021 (COVID)": ("2020-01-01", "2021-12-01"),
           "2022-2026 (post-COVID shocks)": ("2022-01-01", "2026-08-01")}
sub = pd.DataFrame({k: est.loc[a:b, list(VARS)].mean() for k, (a, b) in periods.items()}).round(2)
sub.to_csv(OUT / "subperiod_means.csv")

# Correlation of each country's inflation with drivers at lags 0..12 (driver leads inflation)
drivers = {"zaf": ["oil_g", "food_g", "dep_zar", "fed_funds"],
           "nam": ["oil_g", "food_g", "dep_nad", "fed_funds"],
           "mwi": ["oil_g", "food_g", "dep_mwk", "fed_funds"]}
crow = []
for cc, xs in drivers.items():
    y = df[f"inf_{cc}"]
    for x in xs:
        cors = []
        for L in range(0, 13):
            pair = pd.concat([y, df[x].shift(L)], axis=1).loc["2010-01-01":"2026-08-01"].dropna()
            cors.append(pair.corr().iloc[0, 1])
        best = int(np.nanargmax(np.abs(cors)))
        crow.append({"country": cc, "driver": x, "corr_lag0": cors[0], "best_lag": best,
                     "corr_best": cors[best], **{f"lag{L}": c for L, c in enumerate(cors)}})
corr = pd.DataFrame(crow).round(3)
corr.to_csv(OUT / "correlations.csv", index=False)

# Inflation correlation across countries
xc = est[["inf_zaf", "inf_nam", "inf_mwi"]].corr().round(3)
xc.to_csv(OUT / "cross_country_corr.csv")

print(desc[["variable", "n", "mean", "sd", "min", "max", "skew", "kurtosis"]].to_string(index=False))
print("\nSub-period means\n", sub.to_string())
print("\nCorrelations (driver leads inflation)\n", corr[["country", "driver", "corr_lag0", "best_lag", "corr_best"]].to_string(index=False))
print("\nCross-country inflation correlation\n", xc.to_string())
