*==============================================================================
* 03 - ARDL models, bounds tests, diagnostics and robustness checks
*      Uses the user-written -ardl- command (Kripfganz & Schneider, SSC).
*
* For each country: inflation on oil price growth, food price growth,
* depreciation against the US$ and the US federal funds rate.
* Lags up to 6 chosen by AIC; Case III (unrestricted constant, no trend).
*==============================================================================
use "$ROOT/stata/output/panel.dta", clear
keep if inrange(mdate, tm(2010m1), tm(2026m8))
gen byte d2013m1  = mdate == tm(2013m1)
gen byte d2014m1  = mdate == tm(2014m1)
gen byte d2023m11 = mdate == tm(2023m11)

capture postclose hmod
capture postclose hlr
postfile hmod str14 country str45 spec str24 order int nobs ///
    double(bounds_F bounds_t F_pss t_pss pF_I0 pF_I1 pt_I0 pt_I1 ect adj_r2 bg_p bp_p jb_p reset_p) ///
    using "$ROOT/stata/output/ardl_models.dta", replace
postfile hlr str14 country str45 spec str12 variable ///
    double(coef se_ols p_ols se_hac p_hac) ///
    using "$ROOT/stata/output/ardl_longrun.dta", replace

capture program drop runspec
program define runspec
    syntax , COUNTRY(string) SPEC(string) Y(varname) X(varlist) ///
        [IFCOND(string) CRIT(string) MAXLAGS(string) EXOG(varlist)]
    if "`crit'"    == "" local crit aic
    if "`maxlags'" == "" local maxlags 6
    if "`ifcond'"  == "" local ifcond 1
    local exopt
    if "`exog'" != "" local exopt exog(`exog')

    di as txt _n "{hline 100}" _n as res "`country'  |  `spec'" _n as txt "{hline 100}"

    *--- 1. Lag selection and levels-form ARDL
    ardl `y' `x' if `ifcond', maxlags(`maxlags') `crit' `exopt'
    tempvar s e
    gen byte `s' = e(sample)
    matrix L = e(lags)
    local nobs = e(N)
    local r2a  = e(r2_a)
    local K = colsof(L)
    local lagslist
    local order "ARDL("
    forvalues j = 1/`K' {
        local l = L[1,`j']
        local lagslist `lagslist' `l'
        local sep = cond(`j' < `K', ",", ")")
        local order "`order'`l'`sep'"
    }

    *--- 2. Residual diagnostics (levels form)
    local bg_p = .
    capture noisily estat bgodfrey, lags(12)
    if !_rc {
        matrix P = r(p)
        local bg_p = P[1,1]
    }
    local bp_p = .
    capture noisily estat hettest, rhs
    if !_rc local bp_p = r(p)
    local reset_p = .
    capture noisily estat ovtest
    if !_rc local reset_p = r(p)
    local jb_p = .
    capture predict double `e' if `s', residuals
    if !_rc {
        quietly summarize `e', detail
        local jb   = r(N)/6*(r(skewness)^2 + (r(kurtosis) - 3)^2/4)
        local jb_p = chi2tail(2, `jb')
        di as txt "Jarque-Bera = " %8.3f `jb' "  (p = " %6.4f `jb_p' ")"
    }
    capture noisily estat sbcusum

    *--- 3. Error-correction form, long-run coefficients and bounds test
    * same estimation sample as the lag search (common sample)
    ardl `y' `x' if `s', lags(`lagslist') ec `exopt'
    local ect = .
    capture local ect = _b[ADJ:L.`y']
    foreach v of local x {
        local lrb_`v'  = .
        local lrse_`v' = .
        capture local lrb_`v'  = _b[LR:`v']
        capture local lrse_`v' = _se[LR:`v']
    }
    local F_pss = .
    local t_pss = .
    local pF0 = .
    local pF1 = .
    local pt0 = .
    local pt1 = .
    capture noisily estat ectest
    if !_rc {
        local F_pss = r(F_pss)
        local t_pss = r(t_pss)
        capture matrix C = r(cvmat)
        if !_rc {
            if colsof(C) >= 8 {
                local pF0 = C[1,7]
                local pF1 = C[1,8]
                local pt0 = C[2,7]
                local pt1 = C[2,8]
            }
        }
    }

    *--- 4. Bounds F and t from the unrestricted ECM, written out explicitly
    local p = L[1,1]
    local levels L.`y'
    foreach v of local x {
        local levels `levels' L.`v'
    }
    local terms `levels'
    if `p' > 1 local terms `terms' L(1/`=`p'-1')D.`y'
    local j = 2
    foreach v of local x {
        local q  = L[1,`j']
        local qq = max(`q', 1) - 1
        local terms `terms' L(0/`qq')D.`v'
        local ++j
    }
    quietly regress D.`y' `terms' `exog' if `s'
    quietly test `levels'
    local F = r(F)
    local t = _b[L.`y'] / _se[L.`y']
    di as txt "Bounds test (unrestricted ECM, x(t-1) form):  F = " %7.3f `F' "   t = " %7.3f `t'

    *--- 5. Long-run effects with Newey-West (HAC, 4 lags) standard errors
    local rhs L(1/`p').`y'
    local j = 2
    foreach v of local x {
        local q = L[1,`j']
        local rhs `rhs' L(0/`q').`v'
        local ++j
    }
    quietly newey `y' `rhs' `exog' if `s', lag(4)
    local den "1"
    forvalues i = 1/`p' {
        local nm = cond(`i' == 1, "L.`y'", "L`i'.`y'")
        local den "`den' - _b[`nm']"
    }
    local j = 2
    foreach v of local x {
        local q = L[1,`j']
        local num "0"
        forvalues l = 0/`q' {
            local nm = cond(`l' == 0, "`v'", cond(`l' == 1, "L.`v'", "L`l'.`v'"))
            local num "`num' + _b[`nm']"
        }
        quietly nlcom (`num') / (`den')
        matrix B = r(b)
        matrix V = r(V)
        local bh  = B[1,1]
        local seh = sqrt(V[1,1])
        local b   = `lrb_`v''
        local se  = `lrse_`v''
        di as txt %-12s "`v'" "  long-run = " %8.4f `b' "   OLS se = " %7.4f `se' ///
            "   HAC: " %8.4f `bh' " (se " %7.4f `seh' ")"
        post hlr ("`country'") ("`spec'") ("`v'") (`b') (`se') (2*normal(-abs(`b'/`se'))) ///
            (`seh') (2*normal(-abs(`bh'/`seh')))
        local ++j
    }
    post hmod ("`country'") ("`spec'") ("`order'") (`nobs') (`F') (`t') ///
        (`F_pss') (`t_pss') (`pF0') (`pF1') (`pt0') (`pt1') (`ect') (`r2a') ///
        (`bg_p') (`bp_p') (`jb_p') (`reset_p')
end

*--- Run every specification
foreach c in zaf nam mwi {
    local name = cond("`c'" == "zaf", "South Africa", cond("`c'" == "nam", "Namibia", "Malawi"))
    local fx   = cond("`c'" == "zaf", "dep_zar", cond("`c'" == "nam", "dep_nad", "dep_mwk"))
    local X oil_g food_g `fx' fed_funds

    runspec, country(`name') spec(Baseline) y(inf_`c') x(`X')
    if inlist("`c'", "zaf", "nam") {
        runspec, country(`name') spec(Plus policy rate (SARB repo)) y(inf_`c') x(`X' sarb_repo) maxlags(6 4 4 4 4 4)
    }
    runspec, country(`name') spec(BIC lag selection) y(inf_`c') x(`X') crit(bic)
    runspec, country(`name') spec(Longer inflation lags (up to 13)) y(inf_`c') x(`X') maxlags(13 4 4 4 4)
    runspec, country(`name') spec(Pre-COVID sample (2010-2019)) y(inf_`c') x(`X') ifcond(mdate <= tm(2019m12))
    if "`c'" == "mwi" {
        runspec, country(`name') spec(Impulse dummies (2013m1 2014m1 2023m11)) y(inf_`c') x(`X') exog(d2013m1 d2014m1 d2023m11)
    }
}
postclose hmod
postclose hlr

*--- Export
use "$ROOT/stata/output/ardl_models.dta", clear
di as txt _n "{hline 100}" _n "SUMMARY OF ARDL MODELS" _n "{hline 100}"
list country spec order nobs bounds_F F_pss pF_I1 t_pss pt_I1 ect, sepby(country) abbreviate(10) noobs
export delimited using "$ROOT/stata/output/stata_ardl_models.csv", replace
export excel using "$ROOT/stata/output/stata_results.xlsx", sheet("ARDL models", replace) firstrow(variables)

use "$ROOT/stata/output/ardl_longrun.dta", clear
di as txt _n "{hline 100}" _n "LONG-RUN EFFECTS" _n "{hline 100}"
list country spec variable coef se_ols p_ols se_hac p_hac if spec == "Baseline", sepby(country) abbreviate(10) noobs
export delimited using "$ROOT/stata/output/stata_longrun.csv", replace
export excel using "$ROOT/stata/output/stata_results.xlsx", sheet("Long-run effects", replace) firstrow(variables)
