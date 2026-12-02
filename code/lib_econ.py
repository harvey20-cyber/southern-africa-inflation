"""
Small econometrics toolkit (numpy/scipy only): OLS with Newey-West HAC errors,
ADF and Phillips-Perron unit-root tests with Monte Carlo p-values, ARDL lag
search, Pesaran-Shin-Smith bounds test, long-run multipliers, and residual
diagnostics (Breusch-Godfrey, Breusch-Pagan, Jarque-Bera, RESET, CUSUM, CUSUMSQ).
"""
import itertools
import numpy as np
from scipy import stats


# --------------------------------------------------------------------------- OLS
class OLS:
    def __init__(self, y, X, names=None, hac=True):
        y = np.asarray(y, float)
        X = np.asarray(X, float)
        self.n, self.k = X.shape
        self.names = names or [f"x{i}" for i in range(self.k)]
        XtX_inv = np.linalg.pinv(X.T @ X)
        self.b = XtX_inv @ X.T @ y
        self.fitted = X @ self.b
        self.e = y - self.fitted
        self.rss = float(self.e @ self.e)
        self.s2 = self.rss / (self.n - self.k)
        self.cov_ols = self.s2 * XtX_inv
        tss = float(((y - y.mean()) ** 2).sum())
        self.r2 = 1 - self.rss / tss
        self.r2_adj = 1 - (1 - self.r2) * (self.n - 1) / (self.n - self.k)
        self.loglik = -0.5 * self.n * (np.log(2 * np.pi) + np.log(self.rss / self.n) + 1)
        self.aic = -2 * self.loglik + 2 * self.k
        self.bic = -2 * self.loglik + np.log(self.n) * self.k
        self.X, self.y, self.XtX_inv = X, y, XtX_inv
        self.cov_hac = self._newey_west()
        self.cov = self.cov_hac if hac else self.cov_ols
        self.se = np.sqrt(np.diag(self.cov))
        self.t = self.b / self.se
        self.p = 2 * (1 - stats.t.cdf(np.abs(self.t), self.n - self.k))

    def _newey_west(self, L=None):
        n, X, e = self.n, self.X, self.e
        L = L if L is not None else int(np.floor(4 * (n / 100) ** (2 / 9)))
        Xe = X * e[:, None]
        S = Xe.T @ Xe
        for l in range(1, L + 1):
            w = 1 - l / (L + 1)
            G = Xe[l:].T @ Xe[:-l]
            S += w * (G + G.T)
        return self.XtX_inv @ S @ self.XtX_inv * n / (n - self.k)

    def wald_zero(self, idx, use_hac=False):
        """F-test that coefficients idx are jointly zero."""
        R = np.zeros((len(idx), self.k))
        for r, i in enumerate(idx):
            R[r, i] = 1
        V = self.cov_hac if use_hac else self.cov_ols
        rb = R @ self.b
        W = float(rb @ np.linalg.pinv(R @ V @ R.T) @ rb)
        F = W / len(idx)
        return F, 1 - stats.f.cdf(F, len(idx), self.n - self.k)


def lag(x, l):
    x = np.asarray(x, float)
    if l == 0:
        return x.copy()
    out = np.full_like(x, np.nan)
    out[l:] = x[:-l]
    return out


# --------------------------------------------------------- Unit-root tests
_MC_CACHE = {}


def df_null_distribution(T, trend, reps=40000, seed=7):
    """Monte Carlo distribution of the Dickey-Fuller t statistic under a unit root."""
    key = (T, trend, reps)
    if key in _MC_CACHE:
        return _MC_CACHE[key]
    rng = np.random.default_rng(seed)
    out = np.empty(reps)
    t_idx = np.arange(1, T + 1, dtype=float)
    Z = np.column_stack([np.ones(T)] + ([t_idx] if trend else []))
    M = np.eye(T) - Z @ np.linalg.pinv(Z.T @ Z) @ Z.T
    chunk = 5000
    for s in range(0, reps, chunk):
        m = min(chunk, reps - s)
        e = rng.standard_normal((m, T + 1))
        y = np.cumsum(e, axis=1)
        ylag = y[:, :-1]
        dy = np.diff(y, axis=1)
        yl = ylag @ M
        dyl = dy @ M
        g = (yl * dyl).sum(1) / (yl * yl).sum(1)
        u = dyl - g[:, None] * yl
        s2 = (u * u).sum(1) / (T - Z.shape[1] - 1)
        se = np.sqrt(s2 / (yl * yl).sum(1))
        out[s:s + m] = g / se
    out.sort()
    _MC_CACHE[key] = out
    return out


def mc_pvalue(stat, T, trend):
    dist = df_null_distribution(T, trend)
    return float(np.searchsorted(dist, stat) / len(dist))


def mc_crit(T, trend):
    dist = df_null_distribution(T, trend)
    return {lvl: float(np.quantile(dist, lvl)) for lvl in (0.01, 0.05, 0.10)}


def adf(x, trend=False, maxlag=12):
    """ADF test, lag length by AIC on a common sample."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    dx = np.diff(x)
    n_all = len(dx)
    best = None
    for p in range(0, maxlag + 1):
        rows = np.arange(maxlag, n_all)
        cols = [np.ones(len(rows)), x[rows]]  # x[rows] = level at t-1 relative to dx[rows]
        if trend:
            cols.append(rows.astype(float))
        for i in range(1, p + 1):
            cols.append(dx[rows - i])
        m = OLS(dx[rows], np.column_stack(cols), hac=False)
        if best is None or m.aic < best[0]:
            best = (m.aic, p)
    p = best[1]
    rows = np.arange(p, n_all)
    cols = [np.ones(len(rows)), x[rows]]
    if trend:
        cols.append(rows.astype(float))
    for i in range(1, p + 1):
        cols.append(dx[rows - i])
    m = OLS(dx[rows], np.column_stack(cols), hac=False)
    tstat = m.b[1] / np.sqrt(m.cov_ols[1, 1])
    return {"stat": float(tstat), "lags": p, "nobs": m.n, "p": mc_pvalue(tstat, m.n, trend)}


def pp(x, trend=False):
    """Phillips-Perron Z_t test with Bartlett/Newey-West long-run variance."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    y, ylag = x[1:], x[:-1]
    n = len(y)
    cols = [np.ones(n), ylag]
    if trend:
        cols.append(np.arange(1, n + 1, dtype=float))
    m = OLS(y, np.column_stack(cols), hac=False)
    u = m.e
    se_rho = np.sqrt(m.cov_ols[1, 1])
    t_rho = (m.b[1] - 1) / se_rho
    s = np.sqrt(m.s2)
    g0 = (u @ u) / n
    L = int(np.floor(4 * (n / 100) ** (2 / 9)))
    lam2 = g0
    for l in range(1, L + 1):
        lam2 += 2 * (1 - l / (L + 1)) * (u[l:] @ u[:-l]) / n
    lam = np.sqrt(lam2)
    zt = np.sqrt(g0 / lam2) * t_rho - 0.5 * (lam2 - g0) / lam * (n * se_rho / s)
    return {"stat": float(zt), "bandwidth": L, "nobs": n, "p": mc_pvalue(zt, n, trend)}


# ---------------------------------------------------------------------- ARDL
# Pesaran, Shin & Smith (2001) asymptotic critical values, Case III
# (unrestricted intercept, no trend). Keys: k = number of regressors.
PSS_F = {
    4: {"10%": (2.45, 3.52), "5%": (2.86, 4.01), "2.5%": (3.25, 4.49), "1%": (3.74, 5.06)},
    5: {"10%": (2.26, 3.35), "5%": (2.62, 3.79), "2.5%": (2.96, 4.18), "1%": (3.41, 4.68)},
}
PSS_T = {
    4: {"10%": (-2.57, -3.66), "5%": (-2.86, -3.99), "2.5%": (-3.13, -4.26), "1%": (-3.43, -4.60)},
    5: {"10%": (-2.57, -3.86), "5%": (-2.86, -4.19), "2.5%": (-3.13, -4.46), "1%": (-3.43, -4.79)},
}


def _ardl_design(y, Xs, p, qs, start, exog=None):
    cols, names = [np.ones(len(y))], ["const"]
    if exog is not None:
        for j in range(exog.shape[1]):
            cols.append(exog[:, j]); names.append(f"exog{j}")
    for i in range(1, p + 1):
        cols.append(lag(y, i)); names.append(f"y_L{i}")
    for j, (x, q) in enumerate(zip(Xs, qs)):
        for l in range(0, q + 1):
            cols.append(lag(x, l)); names.append(f"x{j}_L{l}")
    X = np.column_stack(cols)[start:]
    return y[start:], X, names


def ardl_select(y, Xs, maxp=6, maxq=6, criterion="aic", exog=None):
    """Grid search over ARDL(p, q1..qk) on a common estimation sample."""
    y = np.asarray(y, float)
    Xs = [np.asarray(x, float) for x in Xs]
    start = max(maxp, maxq)
    best = None
    for p in range(1, maxp + 1):
        for qs in itertools.product(range(0, maxq + 1), repeat=len(Xs)):
            yy, X, _ = _ardl_design(y, Xs, p, qs, start, exog)
            b, *_ = np.linalg.lstsq(X, yy, rcond=None)
            e = yy - X @ b
            n, k = X.shape
            ll = -0.5 * n * (np.log(2 * np.pi) + np.log(e @ e / n) + 1)
            ic = -2 * ll + (2 * k if criterion == "aic" else np.log(n) * k)
            if best is None or ic < best[0]:
                best = (ic, p, qs)
    return best[1], best[2]


def ardl_fit(y, Xs, xnames, p, qs, start=None, exog=None):
    """Fit ARDL in levels and its error-correction form; return results dict."""
    y = np.asarray(y, float)
    Xs = [np.asarray(x, float) for x in Xs]
    start = start if start is not None else max([p] + list(qs))
    yy, X, names = _ardl_design(y, Xs, p, qs, start, exog)
    lev = OLS(yy, X, names)
    k = len(Xs)
    b = lev.b
    phi_idx = [names.index(f"y_L{i}") for i in range(1, p + 1)]
    sum_phi = b[phi_idx].sum()
    denom = 1 - sum_phi
    lr = []
    for j in range(k):
        bidx = [names.index(f"x{j}_L{l}") for l in range(qs[j] + 1)]
        theta = b[bidx].sum() / denom
        grad = np.zeros(len(b))
        grad[bidx] = 1 / denom
        grad[phi_idx] = b[bidx].sum() / denom ** 2
        se_h = float(np.sqrt(grad @ lev.cov_hac @ grad))
        se_o = float(np.sqrt(grad @ lev.cov_ols @ grad))
        lr.append({"var": xnames[j], "coef": float(theta), "se": se_h, "se_ols": se_o,
                   "t": float(theta / se_h),
                   "p": float(2 * (1 - stats.norm.cdf(abs(theta / se_h))))})
    # constant long-run
    c_lr = b[0] / denom

    # ---- unrestricted ECM (ec1 parameterisation) for bounds test
    dy = np.r_[np.nan, np.diff(y)]
    cols, enames = [np.ones(len(y)), lag(y, 1)], ["const", "y_L1"]
    for j, x in enumerate(Xs):
        cols.append(lag(x, 1)); enames.append(f"{xnames[j]}_L1")
    if exog is not None:  # deterministic dummies: unrestricted, excluded from the bounds test
        for j in range(exog.shape[1]):
            cols.append(exog[:, j]); enames.append(f"exog{j}")
    for i in range(1, p):
        cols.append(lag(dy, i)); enames.append(f"D.y_L{i}")
    for j, x in enumerate(Xs):
        dx = np.r_[np.nan, np.diff(x)]
        for l in range(0, max(qs[j], 1)):
            cols.append(lag(dx, l)); enames.append(f"D.{xnames[j]}_L{l}")
    E = np.column_stack(cols)[start:]
    ecm = OLS(dy[start:], E, enames)
    Fb, _ = ecm.wald_zero(list(range(1, 2 + k)))
    t_ect = float(ecm.b[1] / np.sqrt(ecm.cov_ols[1, 1]))
    crit_F = PSS_F.get(k, {})
    crit_t = PSS_T.get(k, {})

    def verdict_F(F):
        lo, hi = crit_F["5%"]
        return "cointegration" if F > hi else ("no cointegration" if F < lo else "inconclusive")

    def verdict_t(t):
        lo, hi = crit_t["5%"]
        return "cointegration" if t < hi else ("no cointegration" if t > lo else "inconclusive")

    sr = []
    for i, nm in enumerate(enames):
        if nm.startswith("D."):
            sr.append({"term": nm, "coef": float(ecm.b[i]), "se": float(ecm.se[i]), "p": float(ecm.p[i])})

    return {
        "order": [p] + list(qs), "nobs": lev.n, "r2": lev.r2, "r2_adj": lev.r2_adj,
        "aic": lev.aic, "bic": lev.bic, "long_run": lr, "lr_const": float(c_lr),
        "ect": float(sum_phi - 1), "ect_se": float(np.sqrt(ecm.cov_ols[1, 1])),
        "ect_hac_se": float(ecm.se[1]), "half_life_months": float(np.log(0.5) / np.log(sum_phi)) if 0 < sum_phi < 1 else None,
        "bounds_F": float(Fb), "bounds_t": t_ect, "crit_F": crit_F, "crit_t": crit_t,
        "verdict_F": verdict_F(Fb) if crit_F else None, "verdict_t": verdict_t(t_ect) if crit_t else None,
        "short_run": sr, "_lev": lev, "_ecm": ecm, "_start": start,
    }


# ---------------------------------------------------------------- Diagnostics
def breusch_godfrey(model, lags=12):
    e, X, n = model.e, model.X, model.n
    E = np.column_stack([lag(np.r_[e], l) for l in range(1, lags + 1)])
    E = np.nan_to_num(E, nan=0.0)
    aux = OLS(e, np.column_stack([X, E]), hac=False)
    lm = n * aux.r2
    return float(lm), float(1 - stats.chi2.cdf(lm, lags))


def breusch_pagan(model):
    e2 = model.e ** 2
    aux = OLS(e2, model.X, hac=False)
    lm = model.n * aux.r2
    df = model.k - 1
    return float(lm), float(1 - stats.chi2.cdf(lm, df))


def jarque_bera(model):
    e = model.e - model.e.mean()
    n = len(e)
    s = (e ** 3).mean() / (e ** 2).mean() ** 1.5
    k = (e ** 4).mean() / (e ** 2).mean() ** 2
    jb = n / 6 * (s ** 2 + (k - 3) ** 2 / 4)
    return float(jb), float(1 - stats.chi2.cdf(jb, 2)), float(s), float(k)


def reset(model, powers=(2, 3)):
    f = model.fitted
    Z = np.column_stack([model.X] + [f ** p for p in powers])
    aux = OLS(model.y, Z, hac=False)
    q = len(powers)
    F = ((model.rss - aux.rss) / q) / (aux.rss / (aux.n - aux.k))
    return float(F), float(1 - stats.f.cdf(F, q, aux.n - aux.k))


def cusum(model):
    """Recursive residuals; CUSUM and CUSUM-of-squares with 5% bounds."""
    X, y = model.X, model.y
    n, k = X.shape
    w = []
    for t in range(k, n):
        Xt, yt = X[:t], y[:t]
        A = np.linalg.pinv(Xt.T @ Xt)
        b = A @ Xt.T @ yt
        x = X[t]
        f = 1 + x @ A @ x
        w.append((y[t] - x @ b) / np.sqrt(f))
    w = np.array(w)
    sig = w.std(ddof=1)
    W = np.cumsum(w) / sig
    m = len(w)
    r = np.arange(1, m + 1)
    a = 0.948
    bound = a * (np.sqrt(m) + 2 * r / np.sqrt(m))
    S = np.cumsum(w ** 2) / (w ** 2).sum()
    nprime = 0.5 * m - 1
    c0 = 1.3581 / np.sqrt(nprime)   # large-sample approximation to Durbin (1969), 5%
    expected = r / m
    return {
        "cusum": W, "cusum_bound": bound, "cusum_ok": bool(np.all(np.abs(W) <= bound)),
        "cusumsq": S, "cusumsq_lo": expected - c0, "cusumsq_hi": expected + c0,
        "cusumsq_ok": bool(np.all((S >= expected - c0) & (S <= expected + c0))),
        "cusumsq_share_inside": float(np.mean((S >= expected - c0) & (S <= expected + c0))),
    }
