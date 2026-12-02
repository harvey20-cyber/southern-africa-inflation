# =============================================================================
# Global Economic Shocks and Inflation in Southern Africa — R stages
# Run from RStudio:  source("R/00_run_all.R")
# Everything runs in its own environment, so your saved workspace is untouched.
# =============================================================================
local({
  # Run with the project folder as the working directory (Session > Set Working Directory)
  if (!file.exists("data/panel_monthly.csv"))
    stop("Set the working directory to the project folder (the one containing data/) first.")

  pkgs <- c("readr", "dplyr", "tidyr", "ggplot2", "forecast")
  missing_pkgs <- pkgs[!pkgs %in% rownames(installed.packages())]
  if (length(missing_pkgs)) install.packages(missing_pkgs, repos = "https://cloud.r-project.org")
  invisible(lapply(pkgs, library, character.only = TRUE))

  dir.create("R/output/figures", showWarnings = FALSE, recursive = TRUE)
  run_env <- new.env()
  sink("R/output/r_results.txt", split = TRUE)
  cat("R stages run on", format(Sys.time()), "with", R.version.string, "\n\n")
  tryCatch({
    source("R/01_clean_eda.R", local = run_env, echo = FALSE)
    source("R/02_forecast.R",  local = run_env, echo = FALSE)
    cat("\nAll R stages finished. Outputs are in R/output/.\n")
  }, error = function(e) cat("\nERROR:", conditionMessage(e), "\n"),
     finally = sink())
})
