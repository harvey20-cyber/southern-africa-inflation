"""
Steps 3-5 - Stationarity testing, ARDL bounds testing, diagnostics and robustness.
Outputs: output/unit_roots.csv, output/ardl_longrun.csv, output/ardl_summary.csv,
         output/diagnostics.csv, output/robustness.csv, output/econometrics.json
"""
import json
import time
import numpy as np
import pandas as pd
from pathlib import Path
from lib_econ import adf, pp, ardl_select, ardl_fit, breusch_godfrey, breusch_pagan, jarque_bera, reset, cusum

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
df = pd.read_csv(ROOT / "data" / "panel_monthly.csv", parse_dates=["date"], index_col="date")
S, E = "2010-01-01", "2026-08-01"

# ------------------------------------------------------------- Unit roots
ur_vars = ["inf_zaf", "inf_nam", "inf_mwi", "oil_g", "food_g", "dep_zar", "dep_mwk", "fed_funds", "sarb_repo"]
ur = []
for v in ur_vars:
    x = df.loc[S:E, v].values
    dx = np.diff(x)
    rec = {"variable": v}
    for tag, series in [("level", x), ("diff", dx)]:
        for trend in (False, True):
            a, p_ = adf(series, trend=trend), pp(series, trend=trend)
            sfx = f"{tag}_{'ct' if trend else 'c'}"
            rec[f"adf_{sfx}"], rec[f"adf_{sfx}_p"], rec[f"adf_{sfx}_lags"] = a["stat"], a["p"], a["lags"]
            rec[f"pp_{sfx}"], rec[f"pp_{sfx}_p"] = p_["stat"], p_["p"]

    # integration order: stationary in levels if ADF or PP (constant) rejects at 5%
    lvl = min(rec["adf_level_c_p"], rec["pp_level_c_p"]) < 0.05
    dif = min(rec["adf_diff_c_p"], rec["pp_diff_c_p"]) < 0.05
    rec["order"] = "I(0)" if lvl else ("I(1)" if dif else "I(2)?")
    ur.append(rec)
ur = pd.DataFrame(ur)
ur.round(4).to_csv(OUT / "unit_roots.csv", index=False)
print(ur[["variable", "adf_level_c", "adf_level_c_p", "pp_level_c", "pp_level_c_p",
          "adf_diff_c", "adf_diff_c_p", "order"]].round(3).to_string(index=False))

# ------------------------------------------------------------- ARDL models
COUNTRIES = {
    "zaf": {"name": "South Africa", "dep": "dep_zar"},
    "nam": {"name": "Namibia", "dep": "dep_nad"},
    "mwi": {"name": "Malawi", "dep": "dep_mwk"},
}
LABEL = {"oil_g": "Oil prices", "food_g": "Food prices", "dep_zar": "Exchange rate depreciation",
         "dep_nad": "Exchange rate depreciation", "dep_mwk": "Exchange rate depreciation",
         "fed_funds": "US interest rate", "sarb_repo": "Policy rate (SARB repo)"}


def run(cc, xvars, start=S, end=E, criterion="aic", maxp=6, maxq=6, dummies=None):
    # y/y variables begin Jan 2010; the first max-lag months are used as pre-sample lags,
    # so the effective estimation sample starts max(maxp, maxq) months after `start`.
    d = df.loc[start:end]
    y = d[f"inf_{cc}"].values
    Xs = [d[v].values for v in xvars]
    exog = None
    if dummies:
        exog = np.column_stack([(d.index == pd.Timestamp(x)).astype(float) for x in dummies])
    p, qs = ardl_select(y, Xs, maxp=maxp, maxq=maxq, criterion=criterion, exog=exog)
    res = ardl_fit(y, Xs, xvars, p, qs, start=max(maxp, maxq), exog=exog)
    return res


def diag(res):
    m = res["_lev"]
    bg, bgp = breusch_godfrey(m, 12)
    bp, bpp = breusch_pagan(m)
    jb, jbp, sk, ku = jarque_bera(m)
    rs, rsp = reset(m)
    cs = cusum(m)
    return {"bg_lm12": bg, "bg_p": bgp, "bp_lm": bp, "bp_p": bpp, "jb": jb, "jb_p": jbp,
            "skew": sk, "kurt": ku, "reset_F": rs, "reset_p": rsp,
            "cusum_stable": cs["cusum_ok"], "cusumsq_stable": cs["cusumsq_ok"],
            "cusumsq_share_inside": cs["cusumsq_share_inside"]}, cs


results, lr_rows, summ_rows, diag_rows, rob_rows, cusum_out = {}, [], [], [], [], {}
t0 = time.time()
for cc, meta in COUNTRIES.items():
    base_x = ["oil_g", "food_g", meta["dep"], "fed_funds"]
    res = run(cc, base_x)
    dg, cs = diag(res)
    idx = df.loc[S:E].index
    cusum_out[cc] = {"dates": [d.strftime("%Y-%m") for d in idx[-len(cs["cusum"]):]],
                     "cusum": cs["cusum"].round(3).tolist(), "bound": cs["cusum_bound"].round(3).tolist(),
                     "cusumsq": cs["cusumsq"].round(4).tolist(), "sq_lo": cs["cusumsq_lo"].round(4).tolist(),
                     "sq_hi": cs["cusumsq_hi"].round(4).tolist()}
    # fitted vs actual
    lev = res["_lev"]
    cusum_out[cc]["fit_dates"] = [d.strftime("%Y-%m") for d in idx[-lev.n:]]
    cusum_out[cc]["actual"] = lev.y.round(3).tolist()
    cusum_out[cc]["fitted"] = lev.fitted.round(3).tolist()

    results[cc] = {k: v for k, v in res.items() if not k.startswith("_")}
    results[cc]["diagnostics"] = dg
    for r in res["long_run"]:
        lr_rows.append({"country": meta["name"], "spec": "Baseline", "variable": LABEL[r["var"]], **r})
    summ_rows.append({"country": meta["name"], "ardl_order": "ARDL(" + ",".join(map(str, res["order"])) + ")",
                      "nobs": res["nobs"], "adj_r2": res["r2_adj"], "bounds_F": res["bounds_F"],
                      "F_5pct_I0": res["crit_F"]["5%"][0], "F_5pct_I1": res["crit_F"]["5%"][1],
                      "verdict_F": res["verdict_F"], "bounds_t": res["bounds_t"], "verdict_t": res["verdict_t"],
                      "ect": res["ect"], "ect_se": res["ect_se"], "half_life_months": res["half_life_months"]})
    diag_rows.append({"country": meta["name"], **dg})

    # ---- robustness
    # (name, regressors, start, end, criterion, max y-lags, dummies)
    specs = [("BIC lag selection", base_x, S, E, "bic", 6, None),
             ("Longer inflation lags (up to 13)", base_x, S, E, "aic", 13, None),
             ("Pre-COVID sample (2010-2019)", base_x, S, "2019-12-01", "aic", 6, None)]
    if cc in ("zaf", "nam"):
        specs.insert(0, ("Plus policy rate (SARB repo)", base_x + ["sarb_repo"], S, E, "aic", 6, None))
    if cc == "mwi":
        specs.append(("Impulse dummies (2013m1, 2014m1, 2023m11)", base_x, S, E, "aic", 6,
                      ["2013-01-01", "2014-01-01", "2023-11-01"]))
    for name, xv, s_, e_, crit, mp, dums in specs:
        maxq = 4 if (len(xv) == 5 or mp > 6) else 6
        rr = run(cc, xv, start=s_, end=e_, criterion=crit, maxp=mp, maxq=maxq, dummies=dums)
        if dums:
            dg_r, _ = diag(rr)
            rr["diagnostics"] = dg_r
        for r in rr["long_run"]:
            lr_rows.append({"country": meta["name"], "spec": name, "variable": LABEL[r["var"]], **r})
        rob_rows.append({"country": meta["name"], "spec": name,
                         "ardl_order": "ARDL(" + ",".join(map(str, rr["order"])) + ")", "nobs": rr["nobs"],
                         "bounds_F": rr["bounds_F"], "verdict_F": rr["verdict_F"], "ect": rr["ect"],
                         **{f"lr_{r['var']}": r["coef"] for r in rr["long_run"]},
                         **{f"p_{r['var']}": r["p"] for r in rr["long_run"]}})
        results[cc].setdefault("robustness", {})[name] = {k: v for k, v in rr.items() if not k.startswith("_")}
    print(f"{meta['name']} done ({time.time() - t0:.0f}s)")

pd.DataFrame(lr_rows).round(6).to_csv(OUT / "ardl_longrun.csv", index=False)
pd.DataFrame(summ_rows).round(4).to_csv(OUT / "ardl_summary.csv", index=False)
pd.DataFrame(diag_rows).round(4).to_csv(OUT / "diagnostics.csv", index=False)
pd.DataFrame(rob_rows).round(4).to_csv(OUT / "robustness.csv", index=False)


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


json.dump(clean({"models": results, "plots": cusum_out, "unit_roots": ur.round(4).to_dict(orient="records")}),
          open(OUT / "econometrics.json", "w"), indent=1)

pd.set_option("display.width", 200)
print("\n", pd.DataFrame(summ_rows).round(3).to_string(index=False))
print("\n", pd.DataFrame(lr_rows).query("spec=='Baseline'")[["country", "variable", "coef", "se", "p"]].round(3).to_string(index=False))
print("\n", pd.DataFrame(diag_rows).round(3).to_string(index=False))
print("\n", pd.DataFrame(rob_rows).round(3).to_string(index=False))
