# =============================================================================
# 01 — Data cleaning and transformation, then exploratory analysis.
# Rebuilds the monthly panel from the raw source extracts independently of the
# Python pipeline, checks it against data/panel_monthly.csv, and draws the EDA
# charts.
# =============================================================================

wide_to_long <- function(path) {
  read_csv(path, show_col_types = FALSE) |>
    pivot_longer(m1:m12, names_to = "m", values_to = "value") |>
    mutate(date = as.Date(sprintf("%d-%02d-01", year, as.integer(sub("m", "", m))))) |>
    select(series, date, value) |>
    pivot_wider(names_from = series, values_from = value) |>
    arrange(date)
}

g  <- wide_to_long("data/raw/global_series.csv")
cc <- wide_to_long("data/raw/country_cpi.csv")
dates <- seq(as.Date("2009-01-01"), as.Date("2026-10-01"), by = "month")
panel <- tibble(date = dates) |> left_join(g, by = "date") |> left_join(cc, by = "date")

# --- SARB repo: FRED monthly average to Dec 2023, then MPC decisions (daily average)
decisions <- tibble(
  eff  = as.Date(c("2024-01-01", "2024-09-20", "2024-11-22", "2025-01-31", "2025-05-30",
                   "2025-08-01", "2025-11-21", "2026-05-29", "2026-09-25")),
  rate = c(8.25, 8.00, 7.75, 7.50, 7.25, 7.00, 6.75, 7.00, 7.25))
days <- seq(as.Date("2024-01-01"), as.Date("2026-10-31"), by = "day")
daily <- tibble(day = days, rate = sapply(days, function(d) decisions$rate[max(which(decisions$eff <= d))]))
repo_new <- daily |> mutate(date = as.Date(format(day, "%Y-%m-01"))) |>
  group_by(date) |> summarise(repo_new = mean(rate), .groups = "drop")
panel <- panel |> left_join(repo_new, by = "date") |>
  mutate(sarb_repo = coalesce(sarb_repo_monthly_avg, repo_new))

# --- Namibia: World Bank GEM, Aug 2026 extended with NSA's published 5.0% y/y
nam <- panel$nam_cpi_wbgem_2010eq100
i_aug26 <- which(panel$date == as.Date("2026-08-01"))
i_aug25 <- which(panel$date == as.Date("2025-08-01"))
nam[i_aug26] <- nam[i_aug25] * 1.05
nam[panel$date > as.Date("2026-08-01")] <- NA

# --- Malawi: GEM (2010=100) to Dec 2022, then NSO (Dec 2021=100) rescaled
nso <- panel$mwi_cpi_nso_dec2021eq100
yoy <- panel$mwi_yoy_nso_pct
at  <- function(d) which(panel$date == as.Date(d))
nso[at("2024-03-01")] <- nso[at("2025-03-01")] / (1 + yoy[at("2025-03-01")] / 100)
for (m in 1:9) {
  d24 <- sprintf("2024-%02d-01", m); d23 <- sprintf("2023-%02d-01", m)
  nso[at(d23)] <- nso[at(d24)] / (1 + yoy[at(d24)] / 100)
}
link <- panel$mwi_cpi_wbgem_2010eq100[at("2021-12-01")] / 100
mwi  <- ifelse(panel$date <= as.Date("2022-12-01"), panel$mwi_cpi_wbgem_2010eq100, nso * link)

yoy_pct <- function(x) 100 * (x / dplyr::lag(x, 12) - 1)
yoy_log <- function(x) 100 * log(x / dplyr::lag(x, 12))

r_panel <- tibble(
  date = panel$date,
  oil_usd = panel$oil_brent_usd, food_idx = panel$food_index_imf, fed_funds = panel$fed_funds,
  zar_usd = panel$zar_per_usd, mwk_usd = panel$mwk_per_usd, sarb_repo = panel$sarb_repo,
  cpi_zaf = panel$zaf_cpi_statssa_dec2024eq100, cpi_nam = nam, cpi_mwi = mwi) |>
  mutate(inf_zaf = yoy_pct(cpi_zaf), inf_nam = yoy_pct(cpi_nam), inf_mwi = yoy_pct(cpi_mwi),
         oil_g = yoy_log(oil_usd), food_g = yoy_log(food_idx),
         dep_zar = yoy_log(zar_usd), dep_mwk = yoy_log(mwk_usd))
write_csv(r_panel, "R/output/panel_rebuilt_in_R.csv")

# --- Cross-check against the Python panel
py <- read_csv("data/panel_monthly.csv", show_col_types = FALSE)
chk_vars <- c("inf_zaf", "inf_nam", "inf_mwi", "oil_g", "food_g", "dep_zar", "dep_mwk", "fed_funds", "sarb_repo")
cmp <- r_panel |> select(date, all_of(chk_vars)) |>
  inner_join(py |> select(date, all_of(chk_vars)), by = "date", suffix = c("_r", "_py")) |>
  filter(date >= as.Date("2010-01-01"), date <= as.Date("2026-08-01"))
check <- tibble(variable = chk_vars,
                max_abs_diff = sapply(chk_vars, function(v) max(abs(cmp[[paste0(v, "_r")]] - cmp[[paste0(v, "_py")]]), na.rm = TRUE)),
                n = sapply(chk_vars, function(v) sum(!is.na(cmp[[paste0(v, "_r")]]))))
cat("=== Data rebuild check: R vs Python panel (Jan 2010 - Aug 2026) ===\n")
print(as.data.frame(check), row.names = FALSE)
write_csv(check, "R/output/rebuild_check.csv")

# --- Descriptive statistics
est <- r_panel |> filter(date >= as.Date("2010-01-01"), date <= as.Date("2026-08-01"))
desc <- est |> select(all_of(chk_vars)) |>
  pivot_longer(everything(), names_to = "variable") |>
  group_by(variable) |>
  summarise(n = sum(!is.na(value)), mean = mean(value, na.rm = TRUE), sd = sd(value, na.rm = TRUE),
            min = min(value, na.rm = TRUE), median = median(value, na.rm = TRUE),
            max = max(value, na.rm = TRUE), .groups = "drop")
cat("\n=== Descriptive statistics, 2010m1-2026m8 ===\n")
print(as.data.frame(desc |> mutate(across(where(is.numeric), ~ round(.x, 2)))), row.names = FALSE)
write_csv(desc, "R/output/descriptives_R.csv")

# --- EDA charts
cols <- c("South Africa" = "#2f6fb0", "Namibia" = "#d9822b", "Malawi" = "#3a9a5b")
infl_long <- est |> select(date, `South Africa` = inf_zaf, Namibia = inf_nam, Malawi = inf_mwi) |>
  pivot_longer(-date, names_to = "country", values_to = "inflation")

p1 <- ggplot(infl_long, aes(date, inflation, colour = country)) +
  geom_hline(yintercept = 0, colour = "grey70") +
  geom_line(linewidth = 0.7) + scale_colour_manual(values = cols) +
  labs(title = "Annual CPI inflation, 2010-2026", x = NULL, y = "% year on year", colour = NULL) +
  theme_minimal(base_size = 12) + theme(legend.position = "top")
ggsave("R/output/figures/01_inflation.png", p1, width = 9, height = 4.8, dpi = 150)

drv <- est |> select(date, `Brent oil (US$/bbl)` = oil_usd, `IMF food index` = food_idx,
                     `Rand per US$` = zar_usd, `Kwacha per US$` = mwk_usd,
                     `US fed funds (%)` = fed_funds, `SARB repo (%)` = sarb_repo) |>
  pivot_longer(-date, names_to = "series")
p2 <- ggplot(drv, aes(date, value)) + geom_line(colour = "#6a4c9c", linewidth = 0.6) +
  facet_wrap(~series, scales = "free_y", ncol = 3) +
  labs(title = "Global shocks and policy rates", x = NULL, y = NULL) + theme_minimal(base_size = 11)
ggsave("R/output/figures/02_drivers.png", p2, width = 10, height = 5.5, dpi = 150)

pass <- bind_rows(
  est |> transmute(country = "South Africa", depreciation = dep_zar, inflation = inf_zaf),
  est |> transmute(country = "Namibia", depreciation = dep_zar, inflation = inf_nam),
  est |> transmute(country = "Malawi", depreciation = dep_mwk, inflation = inf_mwi))
p3 <- ggplot(pass, aes(depreciation, inflation, colour = country)) +
  geom_point(alpha = 0.45, size = 1.4) + geom_smooth(method = "lm", se = FALSE, formula = y ~ x) +
  scale_colour_manual(values = cols) + facet_wrap(~country, scales = "free") +
  labs(title = "Currency depreciation vs inflation (same month)", x = "Depreciation vs US$, % y/y (log)",
       y = "Inflation, % y/y") + theme_minimal(base_size = 11) + theme(legend.position = "none")
ggsave("R/output/figures/03_passthrough_scatter.png", p3, width = 10, height = 4, dpi = 150)

# rolling 36-month correlation between inflation and depreciation
roll_cor <- function(x, y, w = 36) sapply(seq_along(x), function(i)
  if (i < w) NA else cor(x[(i - w + 1):i], y[(i - w + 1):i], use = "complete.obs"))
rc <- tibble(date = est$date,
             `South Africa` = roll_cor(est$inf_zaf, est$dep_zar),
             Namibia = roll_cor(est$inf_nam, est$dep_zar),
             Malawi = roll_cor(est$inf_mwi, est$dep_mwk)) |>
  pivot_longer(-date, names_to = "country", values_to = "correlation") |> filter(!is.na(correlation))
p4 <- ggplot(rc, aes(date, correlation, colour = country)) + geom_hline(yintercept = 0, colour = "grey70") +
  geom_line(linewidth = 0.7) + scale_colour_manual(values = cols) +
  labs(title = "Rolling 36-month correlation: inflation and currency depreciation", x = NULL, y = NULL, colour = NULL) +
  theme_minimal(base_size = 12) + theme(legend.position = "top")
ggsave("R/output/figures/04_rolling_correlation.png", p4, width = 9, height = 4.5, dpi = 150)
cat("\nEDA charts saved to R/output/figures/\n")
