"""Check scripts/ologit.py against statsmodels' OrderedModel.

Uses the 2024 main sample with arrangement and Age only (small enough for
OrderedModel to finish quickly). Coefficients should agree to about 3
decimals (the remaining difference is the optimizers' stopping tolerance). Cluster-robust SEs differ only by statsmodels' extra small-sample
factor (N - 1) / (N - K), so the ratio is printed next to that factor.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.miscmodels.ordinal_model import OrderedModel

import ologit

ROOT = Path(__file__).resolve().parent.parent
d = pd.read_csv(ROOT / "data" / "processed" / "analysis_2024.csv")
d = d[d["sample"] == "employed"].dropna(subset=["Age"])

X = pd.DataFrame({
    "Remote": (d["arrangement"] == "Remote").astype(float),
    "Hybrid": (d["arrangement"] == "Hybrid").astype(float),
})
X = X.join(pd.get_dummies(d["Age"], prefix="Age", drop_first=True, dtype=float))
groups = d["Country"].to_numpy()

ours = ologit.fit(d["JobSat"].to_numpy(), X.to_numpy(), groups, list(X.columns))
sm = OrderedModel(d["JobSat"], X, distr="logit").fit(
    method="bfgs", maxiter=5000, disp=False,
    cov_type="cluster", cov_kwds={"groups": pd.factorize(groups)[0]})

k = X.shape[1]
cmp = pd.DataFrame({
    "coef_ours": ours["params"][:k],
    "coef_statsmodels": sm.params.iloc[:k].to_numpy(),
    "se_ours": np.sqrt(np.diag(ours["cov"]))[:k],
    "se_statsmodels": sm.bse.iloc[:k].to_numpy(),
}, index=X.columns)
cmp["se_ratio"] = cmp["se_statsmodels"] / cmp["se_ours"]
print(cmp.round(5).to_string())
n, K = len(d), len(ours["params"])
print(f"\nmax |coef difference| = {abs(cmp.coef_ours - cmp.coef_statsmodels).max():.2e}")
print(f"sqrt((N-1)/(N-K)) = {np.sqrt((n - 1) / (n - K)):.5f}")
