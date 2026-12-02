*==============================================================================
* 01 - Import the cleaned monthly panel, declare it as time series,
*      descriptive statistics and correlations
*==============================================================================
import delimited using "$ROOT/data/panel_monthly.csv", clear varnames(1) case(preserve) bindquote(strict)

gen mdate = mofd(date(date, "YMD"))
format mdate %tm
drop date
order mdate
tsset mdate
keep if inrange(mdate, tm(2009m1), tm(2026m8))

label var inf_zaf   "Inflation, South Africa (% y/y)"
label var inf_nam   "Inflation, Namibia (% y/y)"
label var inf_mwi   "Inflation, Malawi (% y/y)"
label var oil_g     "Brent oil price growth (100*dlog12)"
label var food_g    "IMF food price growth (100*dlog12)"
label var dep_zar   "Rand depreciation vs US$ (100*dlog12)"
label var dep_nad   "N$ depreciation vs US$ (100*dlog12)"
label var dep_mwk   "Kwacha depreciation vs US$ (100*dlog12)"
label var fed_funds "US federal funds rate (%)"
label var sarb_repo "SARB repo rate (%)"

save "$ROOT/stata/output/panel.dta", replace

*--- Descriptive statistics, estimation window Jan 2010 - Aug 2026
local vars inf_zaf inf_nam inf_mwi oil_g food_g dep_zar dep_mwk fed_funds sarb_repo
di as txt _n "{hline 78}" _n "DESCRIPTIVE STATISTICS, 2010m1-2026m8" _n "{hline 78}"
tabstat `vars' if mdate >= tm(2010m1), ///
    statistics(n mean sd min p50 max skewness kurtosis) columns(statistics) format(%9.2f) save
matrix D = r(StatTotal)'

putexcel set "$ROOT/stata/output/stata_results.xlsx", sheet("Descriptives") replace
putexcel A1 = matrix(D), names nformat("0.00")

*--- Sub-period means
di as txt _n "Sub-period means"
gen period = cond(mdate <= tm(2019m12), 1, cond(mdate <= tm(2021m12), 2, 3)) if mdate >= tm(2010m1)
label define period 1 "2010-2019" 2 "2020-2021" 3 "2022-2026"
label values period period
tabstat `vars', by(period) statistics(mean) format(%9.2f) nototal

*--- Correlations
di as txt _n "{hline 78}" _n "PAIRWISE CORRELATIONS (* = significant at 5%)" _n "{hline 78}"
pwcorr inf_zaf inf_nam inf_mwi oil_g food_g dep_zar dep_mwk fed_funds if mdate >= tm(2010m1), star(0.05)
drop period
