"""Step 2: fit the 48 registered specifications.

Writes
    output/multiverse.csv    one row per specification: remote and hybrid
                             gaps vs in-person, 95% CI, raw and Holm p-values
    output/interaction.csv   RQ4: the same specification with an
                             arrangement x early-career interaction

Gaps are in JobSat points for OLS and odds ratios for the ordinal logit.
Choices, models and inference follow sections 4 to 6 of the OSF
preregistration (doi.org/10.17605/OSF.IO/FE3UM).
"""
import itertools
import time
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2
from statsmodels.stats.multitest import multipletests

import ologit

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
OUT = ROOT / "output"

YOUR_CHOICE = {"2024": ["none"], "2025": ["hybrid", "remote", "dropped"]}
SAMPLES = ["employed", "employed+freelance"]
CONTROLS = {
    "a": [],                                                           # country only
    "b": ["Age", "WorkExp"],
    "c": ["Age", "WorkExp", "OrgSize", "ICorPM", "DevType"],
}
MODELS = ["ols", "ologit"]
CATEGORICAL = ["Age", "OrgSize", "ICorPM", "DevType", "Country"]
GAPS = ["Remote", "Hybrid"]  # each compared with In-person (reference)


def spec_data(d, your_choice, sample, controls, interaction):
    """Rows and coding for one specification (complete cases on its variables)."""
    d = d if sample == "employed+freelance" else d[d["sample"] == "employed"]
    arr = d["arrangement"]
    if your_choice == "hybrid":
        arr = arr.replace("Your choice", "Hybrid")
    elif your_choice == "remote":
        arr = arr.replace("Your choice", "Remote")
    elif your_choice == "dropped":
        arr = arr.where(arr != "Your choice")
    d = d.assign(arrangement=arr)
    needed = ["arrangement", "Country"] + CONTROLS[controls] + (["early_career"] if interaction else [])
    return d.dropna(subset=needed)


def design(d, controls, interaction):
    """Regressor matrix without a constant. In-person is the reference level;
    for the controls the first category (alphabetical) is the reference."""
    X = pd.DataFrame({g: (d["arrangement"] == g).astype(float) for g in GAPS}, index=d.index)
    if interaction:
        X["Early"] = d["early_career"].astype(float)
        for g in GAPS:
            X[f"{g}:Early"] = X[g] * X["Early"]
    for c in CONTROLS[controls]:
        if c == "WorkExp":
            X["WorkExp"] = d["WorkExp"]
        else:
            X = X.join(pd.get_dummies(d[c], prefix=c, drop_first=True, dtype=float))
    X = X.join(pd.get_dummies(d["Country"], prefix="Country", drop_first=True, dtype=float))
    return X.loc[:, X.std() > 0]  # drops a dummy whose category is absent in this subsample


def estimate(d, X, model):
    """Returns params, cov (both over named regressors), names, n, clusters, converged."""
    groups = pd.factorize(d["Country"])[0]
    if model == "ols":
        Xc = sm.add_constant(X)
        r = sm.OLS(d["JobSat"].astype(float), Xc).fit(cov_type="cluster", cov_kwds={"groups": groups})
        return {"params": r.params.to_numpy(), "cov": r.cov_params().to_numpy(),
                "names": list(Xc.columns), "n": int(r.nobs), "n_clusters": len(np.unique(groups)),
                "converged": True}
    return ologit.fit(d["JobSat"].to_numpy(), X.to_numpy(), groups, list(X.columns))


def gap_columns(res, model, weights, prefix):
    """Estimate, 95% CI and p for a linear combination; exponentiated for the ordinal logit."""
    est, se, p = ologit.wald(res["params"], res["cov"], res["names"], weights)
    lo, hi = est - 1.96 * se, est + 1.96 * se
    if model == "ologit":
        est, lo, hi = np.exp(est), np.exp(lo), np.exp(hi)
    return {f"{prefix}_est": est, f"{prefix}_lo": lo, f"{prefix}_hi": hi, f"{prefix}_p": p}


def main():
    OUT.mkdir(exist_ok=True)
    data = {y: pd.read_csv(PROC / f"analysis_{y}.csv") for y in YOUR_CHOICE}
    main_rows, int_rows = [], []
    spec_id = 0
    for year in ["2024", "2025"]:
        for yc, sample, ctrl, model in itertools.product(YOUR_CHOICE[year], SAMPLES, CONTROLS, MODELS):
            spec_id += 1
            t0 = time.time()
            info = {"spec_id": spec_id, "year": year, "your_choice": yc, "sample": sample,
                    "controls": ctrl, "model": model}

            # Main model: remote and hybrid gaps, Holm across the two contrasts.
            d = spec_data(data[year], yc, sample, ctrl, interaction=False)
            res = estimate(d, design(d, ctrl, False), model)
            row = dict(info, n=res["n"], n_clusters=res["n_clusters"], converged=res["converged"])
            for g in GAPS:
                row.update(gap_columns(res, model, {g: 1}, g.lower()))
            holm = multipletests([row["remote_p"], row["hybrid_p"]], method="holm")[1]
            row["remote_p_holm"], row["hybrid_p_holm"] = holm
            main_rows.append(row)

            # RQ4: interaction with early career (WorkExp < 5).
            d = spec_data(data[year], yc, sample, ctrl, interaction=True)
            res = estimate(d, design(d, ctrl, True), model)
            row = dict(info, n=res["n"], converged=res["converged"])
            for g in GAPS:
                low = g.lower()
                row.update(gap_columns(res, model, {g: 1}, f"{low}_gap_experienced"))
                row.update(gap_columns(res, model, {g: 1, f"{g}:Early": 1}, f"{low}_gap_early"))
                row.update(gap_columns(res, model, {f"{g}:Early": 1}, f"{low}_x_early"))
            # Joint Wald test of both interaction terms (2 df).
            idx = [res["names"].index(f"{g}:Early") for g in GAPS]
            b, V = res["params"][idx], res["cov"][np.ix_(idx, idx)]
            row["joint_interaction_p"] = chi2.sf(float(b @ np.linalg.solve(V, b)), df=2)
            int_rows.append(row)

            print(f"spec {spec_id:2d}/48  {year} yc={yc:7s} {sample:18s} ctrl={ctrl} {model:6s} "
                  f"N={main_rows[-1]['n']:,}  remote={main_rows[-1]['remote_est']:.3f}  "
                  f"({time.time() - t0:.0f}s)")

    pd.DataFrame(main_rows).to_csv(OUT / "multiverse.csv", index=False, float_format="%.6g")
    pd.DataFrame(int_rows).to_csv(OUT / "interaction.csv", index=False, float_format="%.6g")
    if not all(r["converged"] for r in main_rows + int_rows):
        print("WARNING: at least one ordinal logit did not converge; see column 'converged'")


if __name__ == "__main__":
    main()
