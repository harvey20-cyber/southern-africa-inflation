*==============================================================================
* 02 - Stationarity tests: ADF (lag length by AIC, max 12) and Phillips-Perron
*      on levels and first differences, with a constant
*==============================================================================
use "$ROOT/stata/output/panel.dta", clear
keep if mdate >= tm(2010m1)

tempname h
postfile `h' str12 variable str5 form double(adf_t adf_p pp_t pp_p) int adf_lags ///
    using "$ROOT/stata/output/unit_roots.dta", replace

di as txt _n "{hline 78}" _n "UNIT-ROOT TESTS" _n "{hline 78}"
foreach v in inf_zaf inf_nam inf_mwi oil_g food_g dep_zar dep_mwk fed_funds sarb_repo {
    foreach form in level diff {
        capture drop _x
        if "`form'" == "level" gen double _x = `v'
        else gen double _x = D.`v'

        * choose ADF lags by AIC on a common sample
        local bestaic = .
        local bestp = 0
        forvalues p = 0/12 {
            local dl = cond(`p' > 0, "L(1/`p')D._x", "")
            quietly regress D._x L._x `dl' if mdate >= tm(2011m4)
            local aic = -2*e(ll) + 2*e(rank)
            if `aic' < `bestaic' {
                local bestaic = `aic'
                local bestp = `p'
            }
        }
        quietly dfuller _x, lags(`bestp')
        local adf_t = r(Zt)
        local adf_p = r(p)
        quietly pperron _x
        local pp_t = r(Zt)
        local pp_p = r(p)
        if missing(`pp_p') local pp_p = r(pval)
        post `h' ("`v'") ("`form'") (`adf_t') (`adf_p') (`pp_t') (`pp_p') (`bestp')
        di as txt %-10s "`v'" %-6s "`form'" "  ADF t = " %7.3f `adf_t' " (p = " %5.3f `adf_p' ", lags " `bestp' ")" ///
            "   PP Zt = " %7.3f `pp_t' " (p = " %5.3f `pp_p' ")"
    }
}
postclose `h'
drop _x

use "$ROOT/stata/output/unit_roots.dta", clear
export delimited using "$ROOT/stata/output/stata_unit_roots.csv", replace
export excel using "$ROOT/stata/output/stata_results.xlsx", sheet("Unit roots", replace) firstrow(variables)
