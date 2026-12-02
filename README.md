# Global Economic Shocks and Inflation in Southern Africa

**Author:** Harvey Varela · Economics, University of Namibia

**[View the interactive dashboard on Tableau Public](https://public.tableau.com/app/profile/harvey.varela/viz/SouthernAfricaInflation-HarveyVarela/Globalshocksandinflation)**

[![Dashboard: Global economic shocks and inflation in Southern Africa](https://public.tableau.com/static/images/So/SouthernAfricaInflation-HarveyVarela/Globalshocksandinflation/1.png)](https://public.tableau.com/app/profile/harvey.varela/viz/SouthernAfricaInflation-HarveyVarela/Globalshocksandinflation)

How do global oil prices, food prices, exchange rate depreciation and US interest rates affect inflation in **Namibia, South Africa and Malawi**? The three countries run different exchange rate regimes:

- **Namibia**: the Namibian dollar is pegged 1:1 to the rand.
- **South Africa**: the rand floats and the central bank targets inflation.
- **Malawi**: the kwacha is managed, with large devaluations.

Monthly data, Jan 2010 – Aug 2026 (200 months).

## Headline results (baseline ARDL, long-run effect on annual inflation)

| Sustained shock | South Africa | Namibia | Malawi |
|---|---|---|---|
| Currency depreciates 10% a year vs US$ | **+1.31 pp** (p<0.001) | **+1.82 pp** (p<0.001) | **+3.85 pp** (p<0.001) |
| Oil prices rise 10% a year | **+0.39 pp** (p=0.007) | **+0.52 pp** (p=0.003) | +0.84 pp (p=0.25) |
| Global food prices rise 10% a year | +0.04 pp (n.s.) | +0.53 pp (n.s.) | −2.23 pp (n.s.) |
| US fed funds rate +1 pp | −0.16 pp (n.s.) | +0.07 pp (n.s.) | +1.73 pp (p=0.08) |
| Bounds test (F) | 3.67: borderline (10% level) | 3.28: inconclusive | 2.06: none over full sample |

- Exchange rate pass-through is the one driver that is significant in every country and every robustness check.
- Oil matters for South Africa and Namibia, which import nearly all their fuel.
- Malawi's long-run relationship holds before 2020 but breaks down over the full sample, after the 2022 and 2023 devaluations.
- Out of sample, a simple autoregressive model beats both the no-change forecast and the model with global drivers for South Africa and Namibia. For Malawi, nothing beats the no-change forecast.

## Project structure

```
data/raw/                        source extracts (FRED, World Bank GEM, Stats SA, NSO Malawi, SARB)
data/panel_monthly.csv / .xlsx   cleaned monthly panel with transformed variables
code/01_build_data.py            cleaning, splicing, transformations (Python)
code/02_explore.py               descriptive statistics, correlations
code/03_econometrics.py          ADF/PP tests, ARDL + bounds test, diagnostics, robustness
code/04_forecast.py              out-of-sample evaluation and 12-month forecasts
code/05_export_dashboard.py      JSON exports for the web dashboard
code/06_export_tableau.py        Tableau-ready CSV extracts
code/07_tableau_workbook.py      writes the Tableau workbook
code/lib_econ.py                 OLS/HAC, ADF, PP, ARDL, bounds test, diagnostics (numpy/scipy)
stata/00_master.do               Stata 17: descriptives, ADF/PP, ARDL (ardl from SSC), diagnostics, robustness
stata/output/                    Stata log, results workbook and CSVs
R/00_run_all.R                   R: rebuilds the panel from raw data, EDA charts, ARIMA/ETS forecasting
R/output/                        R results, figures, forecasts
tableau/Southern Africa Inflation - Harvey Varela.twbx   Tableau dashboard (packaged with its data; 07_tableau_workbook.py regenerates the .twb)
output/                          Python result tables (CSV/JSON)
```

**How to run each part**

| Part | How to run it |
|---|---|
| Python | Run `python code/01_build_data.py`, then the numbered scripts after it in order (needs pandas, numpy and scipy). |
| Stata 17 | From the project folder, run `do stata/00_master.do`. It installs `ardl` from SSC. |
| R | In RStudio, set the working directory to the project folder, then run `source("R/00_run_all.R")`. It installs readr, dplyr, tidyr, ggplot2 and forecast. |
| Tableau | View it [online on Tableau Public](https://public.tableau.com/app/profile/harvey.varela/viz/SouthernAfricaInflation-HarveyVarela/Globalshocksandinflation), or open `tableau/Southern Africa Inflation - Harvey Varela.twbx` in Tableau Public. |

## Replication across tools

The same results come out of every tool:

- **Stata against Python, models:** all 15 ARDL specifications match exactly. That covers the same lag orders, bounds-test F and t statistics, and adjustment coefficients.
- **Stata against Python, long-run effects:** all 62 long-run coefficients are identical, and the Newey-West standard errors agree to 1e-6 (`output/stata_vs_python_longrun.csv`).
- **Stata's finite-sample test:** `estat ectest` gives Kripfganz–Schneider (2020) finite-sample p-values.
  - South Africa: I(1)-bound p = 0.10 for F, so borderline.
  - Namibia: inconclusive (p = 0.095 for F, 0.24 for t).
  - Malawi: no level relationship (p = 0.50).
  - Malawi before COVID: clear rejection (p < 0.001).
- **Stationarity:** Stata's ADF/PP verdicts match Python for all nine variables.
- **R data rebuild:** R rebuilds the panel independently from the raw extracts. Every variable matches the Python panel to within 5e-5, which is rounding only.
- **R forecasting:** auto.arima, ETS and no-change models, with rolling-origin evaluation from Aug 2022.
  - South Africa: ARIMA(3,1,2) is best (12-month RMSE 1.42 vs 1.65 for no-change).
  - Namibia and Malawi: no-change is best. This matches the Python result that only a simple AR model adds anything, and only for South Africa and Namibia.

## Method

1. **Variables.** Inflation is the annual % change in CPI. Oil, food and exchange rates enter as 100 × 12-month log changes. The US fed funds rate and the SARB repo rate enter in levels.
2. **Stationarity.** ADF tests (lags chosen by AIC) and Phillips–Perron tests (Newey-West bandwidth), with Monte Carlo p-values. The variables are a mix of I(0) and I(1), and none is I(2), so ARDL bounds testing applies.
3. **ARDL model.** One model per country, with lags up to 6 selected by AIC. Pesaran–Shin–Smith (2001) bounds F and t tests (Case III). Long-run multipliers use delta-method Newey-West standard errors.
4. **Diagnostics.** Breusch–Godfrey (12 lags), Breusch–Pagan, Jarque–Bera, Ramsey RESET, CUSUM and CUSUM-of-squares.
5. **Robustness checks:**
   - BIC lag selection
   - inflation lags up to 13
   - adding the SARB repo rate (South Africa; Namibia, through the peg)
   - a pre-COVID sample, 2010–2019
   - impulse dummies for Malawi
6. **Forecasting.** Direct 1–12-month forecasts from three models: no change, AR(3), and AR(3) plus global drivers. They are evaluated with an expanding window from Aug 2022. The final forecasts run to Aug 2027 with 80% ranges.

## Data notes and limitations

- **Malawi CPI** joins two sources: World Bank GEM to Dec 2022, then the NSO index (Dec 2021 = 100). Months missing from the NSO releases were rebuilt from its published year-on-year rates. The joined series matches NSO's published rates to ±0.1 pp.
- **Namibia CPI** comes from World Bank GEM; Aug 2026 was extended using NSA's published rate of 5.0%.
- **Policy rates.** Full monthly series for Namibia and Malawi were not available. The policy-rate check uses SARB's repo rate for Namibia and is not run for Malawi.
- **Software.** Every stage ran in Python first and was then reproduced in the planned tools:
  - Stata for the econometrics
  - R for data cleaning, exploration and forecasting
  - Tableau for the dashboard
