"""Proportional-odds (ordinal) logit with country-clustered standard errors.

Same model as statsmodels' OrderedModel(distr="logit"), written with the
analytic gradient because OrderedModel differentiates numerically and took
about 7 minutes per specification with ~120 dummy variables. Estimates are
checked against OrderedModel in scripts/check_ologit.py.

Model: P(y <= j | x) = F(c_j - x'b), F = logistic, cut-points c_0 < ... < c_{J-2}.
A positive coefficient (odds ratio > 1) means higher JobSat.
"""
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import norm


def _score_obs(theta, y, X, J):
    """Log-likelihood contribution and its gradient for each respondent."""
    k = X.shape[1]
    beta, cut = theta[:k], theta[k:]
    c = np.concatenate([[-np.inf], cut, [np.inf]])
    xb = X @ beta
    a, b = c[y + 1] - xb, c[y] - xb          # upper and lower bound of the category
    Fa, Fb = expit(a), expit(b)
    fa, fb = Fa * (1 - Fa), Fb * (1 - Fb)     # logistic density (0 at +-inf)
    p = np.clip(Fa - Fb, 1e-300, None)

    S = np.zeros((len(y), k + J - 1))
    S[:, :k] = -X * ((fa - fb) / p)[:, None]
    rows = np.arange(len(y))
    up, lo = y < J - 1, y > 0                 # the top/bottom category has no upper/lower cut-point
    S[rows[up], k + y[up]] = fa[up] / p[up]
    S[rows[lo], k + y[lo] - 1] = -fb[lo] / p[lo]
    return np.log(p), S


def fit(y, X, groups, names):
    """y: integer categories 0..J-1 (all present). X: n x k array without a constant.
    groups: cluster labels. Returns dict with params, cov, names, n, converged."""
    y = np.asarray(y, dtype=int)
    X = np.asarray(X, dtype=float)
    J = y.max() + 1
    if set(np.unique(y)) != set(range(J)):
        raise ValueError("Every outcome category must be observed")
    k = X.shape[1]

    # Start values: b = 0, cut-points from the observed cumulative shares.
    cum = np.cumsum(np.bincount(y, minlength=J))[:-1] / len(y)
    theta0 = np.concatenate([np.zeros(k), np.log(cum / (1 - cum))])

    def negll(t):
        ll, S = _score_obs(t, y, X, J)
        return -ll.sum(), -S.sum(axis=0)

    res = minimize(negll, theta0, jac=True, method="BFGS", options={"gtol": 1e-6, "maxiter": 10000})
    theta = res.x
    # BFGS often stops with "precision loss" just short of gtol; judge convergence
    # by the gradient itself (log-likelihood is a sum over ~20,000 respondents).
    max_grad = float(np.abs(res.jac).max())

    # Hessian: central differences of the analytic gradient.
    h = 1e-5
    H = np.empty((len(theta), len(theta)))
    for i in range(len(theta)):
        e = np.zeros_like(theta)
        e[i] = h
        H[:, i] = (_score_obs(theta + e, y, X, J)[1].sum(0) - _score_obs(theta - e, y, X, J)[1].sum(0)) / (2 * h)
    H = (H + H.T) / 2
    Hinv = np.linalg.inv(-H)

    # Cluster-robust sandwich, small-sample factor G / (G - 1).
    _, S = _score_obs(theta, y, X, J)
    clusters, idx = np.unique(np.asarray(groups), return_inverse=True)
    G = len(clusters)
    Sg = np.zeros((G, S.shape[1]))
    np.add.at(Sg, idx, S)               # sum of scores within each country
    cov = Hinv @ (Sg.T @ Sg) @ Hinv * G / (G - 1)

    all_names = list(names) + [f"cut{j}" for j in range(J - 1)]
    return {"params": theta, "cov": cov, "names": all_names, "n": len(y),
            "n_clusters": G, "converged": max_grad < 1e-4}


def wald(params, cov, names, weights):
    """Linear combination sum(w * b) with its SE and two-sided p-value (normal)."""
    w = np.zeros(len(names))
    for name, val in weights.items():
        w[names.index(name)] = val
    est = float(w @ params)
    se = float(np.sqrt(w @ cov @ w))
    p = 2 * norm.sf(abs(est / se))
    return est, se, p
