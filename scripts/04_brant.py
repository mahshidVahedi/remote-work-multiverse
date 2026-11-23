"""Step 4: Brant test of proportional odds, and the registered fallback.


For the main specification of each year (employed, control set (c), 2025
"Your choice" as hybrid) the ordinal model is split into 10 binary logits
(JobSat > j, j = 0..9). The Brant (1990) Wald test checks whether the
remote and hybrid coefficients are equal across the 10 logits (18 df).
If p < 0.05, the OSF fallback is run: binary logits for JobSat >= 5, >= 7
and >= 9 with country-clustered SEs (OSF section 6).

Some country and DevType dummies are perfectly separated in single binary
logits (e.g. no respondent with JobSat 0 in a small country). Their own
estimates diverge, but the remote and hybrid coefficients stay finite, and
the test uses only those two. The count of separated dummies is reported.

Writes output/brant.csv, output/brant_by_cut.csv and, if needed,
output/fallback_binary.csv.
"""
import importlib.util
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
TERMS = ["Remote", "Hybrid"]
MAIN = {"2024": "none", "2025": "hybrid"}
FALLBACK_CUTS = [5, 7, 9]  # JobSat >= c

# Reuse the exact sample and design matrix of script 02.
_spec = importlib.util.spec_from_file_location("mv", Path(__file__).parent / "02_multiverse.py")
mv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mv)


def logit(y, X, cluster=None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # convergence warnings from separated dummies
        kw = {"cov_type": "cluster", "cov_kwds": {"groups": cluster}} if cluster is not None else {}
        return sm.Logit(y, X).fit(method="newton", maxiter=100, disp=False, **kw)


def brant(d, X):
    idx = [X.columns.get_loc(t) for t in TERMS]
    Xa = X.to_numpy()
    cuts = range(int(d["JobSat"].max()))  # j = 0..9
    betas, R, pis, by_cut = [], [], [], []
    for j in cuts:
        r = logit((d["JobSat"] > j).astype(float), X)
        pi = r.predict(X).to_numpy()
        A_inv = np.linalg.pinv(Xa.T @ (Xa * (pi * (1 - pi))[:, None]))
        R.append(Xa @ A_inv[:, idx])        # n x 2, used for the cross-covariances
        pis.append(pi)
        betas.append(r.params.iloc[idx].to_numpy())
        # Check: the variance from A_inv must equal statsmodels' own SE.
        se_check = np.sqrt(np.diag(A_inv)[idx])
        by_cut.append({"cut": f"JobSat > {j}", "remote": betas[-1][0], "hybrid": betas[-1][1],
                       "se_remote": r.bse.iloc[idx[0]], "se_remote_check": se_check[0],
                       "separated_dummies": int((np.abs(r.params) > 10).sum())})

    # Stacked covariance of the arrangement coefficients across cut-points.
    # For j <= l: Cov(b_j, b_l) = A_j^-1 X' diag(pi_l (1 - pi_j)) X A_l^-1  (Brant 1990).
    m, k = len(betas), len(TERMS)
    V = np.zeros((m * k, m * k))
    for j in range(m):
        for l in range(j, m):
            w = pis[l] * (1 - pis[j])
            V[j*k:(j+1)*k, l*k:(l+1)*k] = R[j].T @ (R[l] * w[:, None])
            V[l*k:(l+1)*k, j*k:(j+1)*k] = V[j*k:(j+1)*k, l*k:(l+1)*k].T
    b = np.concatenate(betas)

    def wald(rows):
        D = np.array(rows)
        diff = D @ b
        stat = float(diff @ np.linalg.solve(D @ V @ D.T, diff))
        return stat, D.shape[0], chi2.sf(stat, D.shape[0])

    # Constraints b_1 = b_j for every later cut-point, per term.
    def constraints(terms):
        rows = []
        for t in terms:
            ti = TERMS.index(t)
            for j in range(1, m):
                r = np.zeros(m * k)
                r[ti], r[j * k + ti] = 1, -1
                rows.append(r)
        return rows

    tests = {"Remote and Hybrid (registered test)": wald(constraints(TERMS))}
    for t in TERMS:
        tests[t] = wald(constraints([t]))
    return tests, pd.DataFrame(by_cut)


def fallback(d, X):
    groups = pd.factorize(d["Country"])[0]
    rows = []
    for c in FALLBACK_CUTS:
        r = logit((d["JobSat"] >= c).astype(float), X, cluster=groups)
        ci = r.conf_int()
        for t in TERMS:
            rows.append({"outcome": f"JobSat >= {c}", "share_above": (d["JobSat"] >= c).mean(),
                         "term": t, "odds_ratio": np.exp(r.params[t]),
                         "lo": np.exp(ci.loc[t, 0]), "hi": np.exp(ci.loc[t, 1]), "p": r.pvalues[t]})
    return rows


def main():
    tests, cuts, fb = [], [], []
    for year, yc in MAIN.items():
        data = pd.read_csv(ROOT / "data" / "processed" / f"analysis_{year}.csv")
        d = mv.spec_data(data, yc, "employed", "c", interaction=False)
        X = sm.add_constant(mv.design(d, "c", interaction=False))

        res, by_cut = brant(d, X)
        cuts.append(by_cut.assign(year=year))
        for name, (stat, df, p) in res.items():
            tests.append({"year": year, "test": name, "chi2": stat, "df": df, "p": p, "n": len(d)})
        if res["Remote and Hybrid (registered test)"][2] < 0.05:
            fb += [dict(r, year=year) for r in fallback(d, X)]

    for name, rows in [("brant", tests), ("brant_by_cut", cuts), ("fallback_binary", fb)]:
        if len(rows) == 0:
            continue
        tab = pd.concat(rows) if isinstance(rows[0], pd.DataFrame) else pd.DataFrame(rows)
        tab.to_csv(OUT / f"{name}.csv", index=False, float_format="%.4g")
        print(f"\n== {name}\n{tab.round(4).to_string(index=False)}")


if __name__ == "__main__":
    main()
