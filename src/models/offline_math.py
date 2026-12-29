"""Pure-Python linear algebra & HAC/Ridge OLS utilities for offline verification & fallback."""

from __future__ import annotations

import math


def _transpose(mat: list[list[float]]) -> list[list[float]]:
    return [list(col) for col in zip(*mat)]


def _matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    bt = _transpose(b)
    return [[sum(x * y for x, y in zip(row, col)) for col in bt] for row in a]


def _matvec(a: list[list[float]], v: list[float]) -> list[float]:
    return [sum(x * y for x, y in zip(row, v)) for row in a]


def _invert_matrix(mat: list[list[float]]) -> list[list[float]]:
    """Gauss-Jordan matrix inversion with partial pivoting."""
    n = len(mat)
    aug = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(mat)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            aug[pivot][col] += 1e-9
        aug[col], aug[pivot] = aug[pivot], aug[col]
        div = aug[col][col]
        aug[col] = [x / div for x in aug[col]]
        for r in range(n):
            if r != col:
                factor = aug[r][col]
                aug[r] = [aug[r][c] - factor * aug[col][c] for c in range(2 * n)]
    return [row[n:] for row in aug]


def _normal_two_sided_p(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def fit_ols_hac(
    X: list[list[float]],
    y: list[float],
    maxlags: int = 2,
    ridge_alpha: float = 0.0,
) -> dict[str, object]:
    """Fit OLS (or L2 Ridge if ridge_alpha > 0) with Newey-West HAC standard errors."""
    n = len(y)
    k = len(X[0])
    Xt = _transpose(X)
    XtX = _matmul(Xt, X)
    if ridge_alpha > 0.0:
        for i in range(1, k):  # Do not penalize intercept (col 0)
            XtX[i][i] += ridge_alpha
    XtX_inv = _invert_matrix(XtX)
    Xty = _matvec(Xt, y)
    beta = _matvec(XtX_inv, Xty)

    fitted = _matvec(X, beta)
    resid = [yi - fi for yi, fi in zip(y, fitted)]
    y_mean = sum(y) / n
    sst = sum((yi - y_mean) ** 2 for yi in y)
    ssr = sum(r * r for r in resid)
    r2 = 1.0 - (ssr / sst) if sst > 0 else 0.0
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / max(1, n - k)
    rmse = math.sqrt(ssr / max(1, n))

    # Newey-West HAC meat matrix S
    S = [[0.0] * k for _ in range(k)]
    for t in range(n):
        et2 = resid[t] * resid[t]
        for i in range(k):
            for j in range(k):
                S[i][j] += et2 * X[t][i] * X[t][j]
    for lag in range(1, min(maxlags, n - 1) + 1):
        w = 1.0 - lag / (maxlags + 1.0)
        for t in range(lag, n):
            e_prod = resid[t] * resid[t - lag]
            for i in range(k):
                for j in range(k):
                    val = w * e_prod * (X[t][i] * X[t - lag][j] + X[t - lag][i] * X[t][j])
                    S[i][j] += val

    # Small-sample degrees-of-freedom adjustment n / (n - k)
    dof_scale = n / max(1, n - k)
    cov_mid = _matmul(_matmul(XtX_inv, S), XtX_inv)
    se = [math.sqrt(max(1e-12, cov_mid[i][i] * dof_scale)) for i in range(k)]
    t_stats = [b / s for b, s in zip(beta, se)]
    p_vals = [_normal_two_sided_p(t) for t in t_stats]

    return {
        "beta": beta,
        "se": se,
        "t_stats": t_stats,
        "p_values": p_vals,
        "fitted": fitted,
        "resid": resid,
        "r2": r2,
        "adj_r2": adj_r2,
        "rmse": rmse,
        "n_obs": n,
    }
