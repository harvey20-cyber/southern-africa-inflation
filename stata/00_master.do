*==============================================================================
* Global Economic Shocks and Inflation in Southern Africa
* Master do-file (Stata 17). Runs every Stata stage of the project in order.
*
* Usage: open Stata, then
*     cd "<project folder>"
*     do stata/00_master.do
*==============================================================================
version 17
clear all
set more off
set linesize 120
set graphics off   // CUSUM plots are not needed on screen

* Project root = the current working directory (the folder that holds /data)
global ROOT "`c(pwd)'"
capture confirm file "$ROOT/data/panel_monthly.csv"
if _rc {
    di as err "Run this from the project folder (it must contain data/panel_monthly.csv)."
    exit 601
}
capture mkdir "$ROOT/stata/output"

capture log close
log using "$ROOT/stata/output/stata_results.log", replace text

* ardl (Kripfganz & Schneider) is a user-written package from SSC
capture which ardl
if _rc ssc install ardl, replace

do "$ROOT/stata/01_import_describe.do"
do "$ROOT/stata/02_unit_roots.do"
do "$ROOT/stata/03_ardl_models.do"

di as res _n "All Stata stages finished. Results are in stata/output/."
log close
