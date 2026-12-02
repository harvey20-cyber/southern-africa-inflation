# =============================================================================
# 02 — Inflation forecasting with the forecast package.
# Rolling-origin evaluation (expanding window, origins from Aug 2022) of
#   naive (no change), auto.arima and ETS, for horizons 1-12 months,
# then 12-month forecasts from Aug 2026 with 80% intervals.
# =============================================================================

series <- list(
  "South Africa" = r_panel$inf_zaf, "Namibia" = r_panel$inf_nam, "Malawi" = r_panel$inf_mwi)
sel <- r_panel$date >= as.Date("2010-01-01") & r_panel$date <= as.Date("2026-08-01")
n_init <- sum(r_panel$date[sel] <= as.Date("2022-08-01"))   # training months at first origin

fc_arima <- function(x, h) forecast(auto.arima(x, seasonal = FALSE), h = h)
fc_ets   <- function(x, h) forecast(ets(x), h = h)
fc_naive <- function(x, h) naive(x, h = h)

rmse_by_h <- function(err) sqrt(colMeans(err^2, na.rm = TRUE))

eval_rows <- list(); fc_rows <- list()
for (nm in names(series)) {
  y <- ts(series[[nm]][sel], start = c(2010, 1), frequency = 12)
  cat("\n=== ", nm, ": rolling-origin evaluation (", length(y) - n_init, " origins) ===\n", sep = "")
  e_naive <- tsCV(y, fc_naive, h = 12, initial = n_init)
  e_arima <- tsCV(y, fc_arima, h = 12, initial = n_init)
  e_ets   <- tsCV(y, fc_ets,   h = 12, initial = n_init)
  ev <- tibble(country = nm, h = 1:12,
               rmse_naive = rmse_by_h(e_naive), rmse_arima = rmse_by_h(e_arima), rmse_ets = rmse_by_h(e_ets))
  print(as.data.frame(ev |> filter(h %in% c(1, 3, 6, 12)) |> mutate(across(starts_with("rmse"), ~ round(.x, 2)))),
        row.names = FALSE)
  eval_rows[[nm]] <- ev

  avg <- c(naive = 1, arima = mean(ev$rmse_arima / ev$rmse_naive), ets = mean(ev$rmse_ets / ev$rmse_naive))
  best <- names(which.min(avg))
  fit <- switch(best, naive = fc_naive(y, 12), arima = fc_arima(y, 12), ets = fc_ets(y, 12))
  cat("Best model by average RMSE ratio:", best, "| model:", fit$method, "\n")
  fc_dates <- seq(as.Date("2026-09-01"), by = "month", length.out = 12)
  fc_rows[[nm]] <- tibble(country = nm, model = fit$method, date = fc_dates,
                          forecast = as.numeric(fit$mean),
                          lo80 = as.numeric(fit$lower[, "80%"]), hi80 = as.numeric(fit$upper[, "80%"]))

  hist_df <- tibble(date = r_panel$date[sel], value = as.numeric(y)) |> filter(date >= as.Date("2021-01-01"))
  p <- ggplot() +
    geom_ribbon(data = fc_rows[[nm]], aes(date, ymin = lo80, ymax = hi80), fill = cols[[nm]], alpha = 0.2) +
    geom_line(data = hist_df, aes(date, value), colour = cols[[nm]], linewidth = 0.8) +
    geom_line(data = fc_rows[[nm]], aes(date, forecast), colour = cols[[nm]], linetype = "dashed", linewidth = 0.8) +
    labs(title = paste0(nm, ": inflation forecast to Aug 2027 (", fit$method, ", 80% interval)"),
         x = NULL, y = "% year on year") + theme_minimal(base_size = 12)
  ggsave(sprintf("R/output/figures/05_forecast_%s.png", gsub(" ", "_", tolower(nm))), p, width = 8, height = 4.2, dpi = 150)
}
eval_df <- bind_rows(eval_rows); fc_df <- bind_rows(fc_rows)
write_csv(eval_df, "R/output/forecast_accuracy_R.csv")
write_csv(fc_df, "R/output/forecasts_R.csv")
cat("\n=== 12-month forecasts (first 3 months and Aug 2027) ===\n")
print(as.data.frame(fc_df |> group_by(country) |> filter(row_number() %in% c(1, 2, 3, 12)) |>
  mutate(across(c(forecast, lo80, hi80), ~ round(.x, 2)))), row.names = FALSE)
