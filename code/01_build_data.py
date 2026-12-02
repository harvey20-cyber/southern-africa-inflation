"""
Step 1 - Data collection and cleaning.
Builds the monthly analysis panel (Jan 2009 - Aug 2026) from the raw source files.

Inputs  : data/raw/global_series.csv, data/raw/country_cpi.csv
Outputs : data/panel_monthly.csv   (levels + transformed variables)
"""
import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def wide_to_long(path):
    df = pd.read_csv(path)
    long = df.melt(id_vars=["series", "year"], var_name="m", value_name="value")
    long["month"] = long["m"].str[1:].astype(int)
    long["date"] = pd.to_datetime(dict(year=long.year, month=long.month, day=1))
    return long.pivot_table(index="date", columns="series", values="value", aggfunc="first").sort_index()


g = wide_to_long(RAW / "global_series.csv")
c = wide_to_long(RAW / "country_cpi.csv")
idx = pd.date_range("2009-01-01", "2026-10-01", freq="MS")
g = g.reindex(idx)
c = c.reindex(idx)

panel = pd.DataFrame(index=idx)
panel.index.name = "date"

# ---- global shocks -------------------------------------------------------
panel["oil_usd"] = g["oil_brent_usd"]            # FRED POILBREUSDM (IMF), US$/barrel
panel["food_idx"] = g["food_index_imf"]          # FRED PFOODINDEXM (IMF), 2016=100
panel["fed_funds"] = g["fed_funds"]              # FRED FEDFUNDS, % p.a.
panel["zar_usd"] = g["zar_per_usd"]              # FRED EXSFUS, rand per US$
panel["nad_usd"] = g["zar_per_usd"]              # N$ pegged 1:1 to rand (CMA)
panel["mwk_usd"] = g["mwk_per_usd"]              # World Bank GEM DPANUSSPB, kwacha per US$

# ---- SARB repo rate: FRED monthly average to Dec 2023, then MPC decisions ----
repo = g["sarb_repo_monthly_avg"].copy()
decisions = [  # (effective date, new repo rate) - SARB MPC statements / SAnews
    ("2024-01-01", 8.25), ("2024-09-20", 8.00), ("2024-11-22", 7.75),
    ("2025-01-31", 7.50), ("2025-05-30", 7.25), ("2025-08-01", 7.00),
    ("2025-11-21", 6.75), ("2026-05-29", 7.00), ("2026-09-25", 7.25),
]
days = pd.date_range("2024-01-01", "2026-10-31", freq="D")
daily = pd.Series(np.nan, index=days)
for d, r in decisions:
    daily.loc[d:] = r
monthly_avg = daily.resample("MS").mean()
repo.loc[monthly_avg.index] = monthly_avg.values
panel["sarb_repo"] = repo.round(3)

# ---- CPI: South Africa (Stats SA, Dec 2024 = 100) ---------------------------
panel["cpi_zaf"] = c["zaf_cpi_statssa_dec2024eq100"]

# ---- CPI: Namibia (World Bank GEM, 2010 = 100; Aug 2026 from NSA y/y 5.0%) --
nam = c["nam_cpi_wbgem_2010eq100"].copy()
for d, yoy in c["nam_yoy_news_pct"].dropna().items():
    if pd.isna(nam.get(d)) and not pd.isna(nam.get(d - pd.DateOffset(years=1))):
        nam.loc[d] = nam.loc[d - pd.DateOffset(years=1)] * (1 + yoy / 100)
panel["cpi_nam"] = nam
panel.loc[panel.index > "2026-08-01", "cpi_nam"] = np.nan  # keep common end-point

# ---- CPI: Malawi ---------------------------------------------------------------
# World Bank GEM (2010=100) to Dec 2022; NSO index (Dec 2021=100) from Jan 2023.
# Missing NSO levels are recovered from published y/y rates: L(t-12) = L(t) / (1 + yoy_t).
nso = c["mwi_cpi_nso_dec2021eq100"].copy()
yoy = c["mwi_yoy_nso_pct"]
# Mar 2024 level from Mar 2025 level and Mar 2025 y/y
nso.loc["2024-03-01"] = nso.loc["2025-03-01"] / (1 + yoy.loc["2025-03-01"] / 100)
for m in range(1, 10):  # Jan-Sep 2023 from 2024 levels and 2024 y/y
    d24 = pd.Timestamp(2024, m, 1)
    nso.loc[pd.Timestamp(2023, m, 1)] = nso.loc[d24] / (1 + yoy.loc[d24] / 100)
gem_mwi = c["mwi_cpi_wbgem_2010eq100"]
link = gem_mwi.loc["2021-12-01"] / 100.0           # NSO base month (Dec 2021 = 100) in GEM units
mwi = gem_mwi.copy()
mwi.loc["2023-01-01":] = nso.loc["2023-01-01":] * link
panel["cpi_mwi"] = mwi
panel["cpi_mwi_nso_link_factor"] = link

# ---- Transformations -----------------------------------------------------------
def yoy_pct(s):
    return 100 * (s / s.shift(12) - 1)


def yoy_log(s):
    return 100 * (np.log(s) - np.log(s.shift(12)))


for cc in ["zaf", "nam", "mwi"]:
    panel[f"inf_{cc}"] = yoy_pct(panel[f"cpi_{cc}"])          # headline CPI inflation, % y/y
panel["oil_g"] = yoy_log(panel["oil_usd"])                      # oil price growth, 100*dlog12
panel["food_g"] = yoy_log(panel["food_idx"])                    # food price growth
panel["dep_zar"] = yoy_log(panel["zar_usd"])                    # +ve = rand depreciation vs US$
panel["dep_nad"] = panel["dep_zar"]
panel["dep_mwk"] = yoy_log(panel["mwk_usd"])                    # +ve = kwacha depreciation

panel = panel.round(4)
out = ROOT / "data" / "panel_monthly.csv"
panel.to_csv(out)

# quick report
est = panel.loc["2010-01-01":"2026-08-01"]
print("Saved", out, panel.shape)
print("Estimation window 2010-01..2026-08 -> rows:", len(est))
print(est[["inf_zaf", "inf_nam", "inf_mwi", "oil_g", "food_g", "dep_zar", "dep_mwk", "fed_funds", "sarb_repo"]]
      .isna().sum().to_string())
print("\nMalawi link factor:", link)
chk = panel.loc["2022-12-01":"2024-01-01", ["cpi_mwi", "inf_mwi"]]
print(chk.round(2).to_string())
