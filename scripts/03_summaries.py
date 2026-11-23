"""Step 3: result tables from the multiverse output.

Writes to output/
    table2_main.csv        RQ1: unadjusted baseline + main specification (OLS, ordinal logit)
    summary_multiverse.csv RQ2: median gap, IQR, SESOI shares, sign and significance shares
    rq3_choices.csv        RQ3: median OLS gap per option of each analytic choice
    rq4_career.csv         RQ4: gaps by career stage in the main specification
    rq4_share.csv          RQ4: share of specifications with a significant interaction
    nonresponse.csv        JobSat answerers vs non-answerers

All definitions follow sections 4 to 6 of the OSF preregistration
(doi.org/10.17605/OSF.IO/FE3UM).
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
OUT = ROOT / "output"
YEARS = ["2024", "2025"]
GAPS = ["remote", "hybrid"]
ALPHA = 0.05

# Main specification (OSF section 4).
MAIN = {"sample": "employed", "controls": "c", "your_choice": {"2024": "none", "2025": "hybrid"}}


def is_main(df):
    yc = df["year"].astype(str).map(MAIN["your_choice"])
    return (df["sample"] == MAIN["sample"]) & (df["controls"] == MAIN["controls"]) & (df["your_choice"] == yc)


def table2(mv):
    """Unadjusted Welch difference with Cohen's d, then the main specification."""
    rows = []
    for year in YEARS:
        d = pd.read_csv(PROC / f"analysis_{year}.csv")
        d = d[d["sample"] == "employed"]
        arr = d["arrangement"].replace("Your choice", "Hybrid")  # main coding
        ref = d.loc[arr == "In-person", "JobSat"]
        for g in GAPS:
            grp = d.loc[arr == g.capitalize(), "JobSat"]
            t = stats.ttest_ind(grp, ref, equal_var=False)
            ci = t.confidence_interval(0.95)
            sd = np.sqrt(((len(grp) - 1) * grp.var() + (len(ref) - 1) * ref.var()) / (len(grp) + len(ref) - 2))
            rows.append({"year": year, "row": "Unadjusted (Welch)", "contrast": f"{g} - in-person",
                         "estimate": grp.mean() - ref.mean(), "lo": ci.low, "hi": ci.high,
                         "p": t.pvalue, "p_holm": np.nan, "cohens_d": (grp.mean() - ref.mean()) / sd,
                         "n": len(grp) + len(ref)})
        for model, label in [("ols", "Main spec, OLS (points)"), ("ologit", "Main spec, ordinal logit (OR)")]:
            r = mv[is_main(mv) & (mv["year"].astype(str) == year) & (mv["model"] == model)].iloc[0]
            for g in GAPS:
                rows.append({"year": year, "row": label, "contrast": f"{g} - in-person",
                             "estimate": r[f"{g}_est"], "lo": r[f"{g}_lo"], "hi": r[f"{g}_hi"],
                             "p": r[f"{g}_p"], "p_holm": r[f"{g}_p_holm"], "cohens_d": np.nan,
                             "n": r["n"]})
    return pd.DataFrame(rows)


def summary(mv, sesoi):
    rows = []
    for year in YEARS:
        m = mv[mv["year"].astype(str) == year]
        ols = m[m["model"] == "ols"]
        for g in GAPS:
            # Sign: OLS gap > 0 or ordinal-logit OR > 1 means higher JobSat than in-person.
            positive = np.where(m["model"] == "ols", m[f"{g}_est"] > 0, m[f"{g}_est"] > 1)
            q1, med, q3 = ols[f"{g}_est"].quantile([0.25, 0.5, 0.75])
            row = {"year": year, "contrast": f"{g} - in-person",
                   "n_ols_specs": len(ols), "median_gap_ols": med, "iqr_lo": q1, "iqr_hi": q3,
                   "min_gap_ols": ols[f"{g}_est"].min(), "max_gap_ols": ols[f"{g}_est"].max()}
            for k, pts in sesoi.items():
                row[f"share_ge_sesoi_{k}sd"] = (ols[f"{g}_est"] >= pts).mean()
            row["n_all_specs"] = len(m)
            row["share_positive"] = positive.mean()
            row["share_sig_holm"] = (m[f"{g}_p_holm"] < ALPHA).mean()
            rows.append(row)
    return pd.DataFrame(rows)


def rq3(mv):
    """Median OLS gap per option of each choice; the choice with the widest spread moves the gap most."""
    rows = []
    for year in YEARS:
        ols = mv[(mv["year"].astype(str) == year) & (mv["model"] == "ols")]
        for choice in ["your_choice", "sample", "controls"]:
            if ols[choice].nunique() < 2:
                continue  # "Your choice" coding is not a choice in 2024
            for g in GAPS:
                med = ols.groupby(choice)[f"{g}_est"].median()
                for option, val in med.items():
                    rows.append({"year": year, "contrast": f"{g} - in-person", "choice": choice,
                                 "option": option, "median_gap": val,
                                 "spread_of_choice": med.max() - med.min()})
    return pd.DataFrame(rows)


def rq4(it):
    main = it[is_main(it) & (it["model"] == "ols")]
    rows = []
    for _, r in main.iterrows():
        for g in GAPS:
            for term, label in [(f"{g}_gap_experienced", "gap, WorkExp >= 5"),
                                (f"{g}_gap_early", "gap, WorkExp < 5"),
                                (f"{g}_x_early", "interaction")]:
                rows.append({"year": r["year"], "contrast": f"{g} - in-person", "term": label,
                             "estimate": r[f"{term}_est"], "lo": r[f"{term}_lo"],
                             "hi": r[f"{term}_hi"], "p": r[f"{term}_p"]})
        rows.append({"year": r["year"], "contrast": "both", "term": "joint interaction test (2 df)",
                     "p": r["joint_interaction_p"], "n": r["n"]})
    share = (it.assign(sig=it["joint_interaction_p"] < ALPHA)
               .groupby("year")["sig"].agg(n_specs="size", share_significant="mean").reset_index())
    share.loc[len(share)] = ["all", len(it), (it["joint_interaction_p"] < ALPHA).mean()]
    return pd.DataFrame(rows), share


def nonresponse():
    """Among employed professional developers who answered RemoteWork (OSF section 6)."""
    rows = []
    for year in YEARS:
        d = pd.read_csv(PROC / f"nonresponse_{year}.csv")
        d["group"] = np.where(d["JobSat"].notna(), "answered", "did not answer")
        for var in ["arrangement", "Age", "OrgSize", "ICorPM"]:
            tab = pd.crosstab(d[var], d["group"], normalize="columns")  # shares among non-missing
            for level, r in tab.iterrows():
                rows.append({"year": year, "variable": var, "level": level, "statistic": "share",
                             "answered": r["answered"], "did not answer": r["did not answer"]})
        med = d.groupby("group")["WorkExp"].median()
        rows.append({"year": year, "variable": "WorkExp", "level": "", "statistic": "median",
                     "answered": med["answered"], "did not answer": med["did not answer"]})
        n = d["group"].value_counts()
        rows.append({"year": year, "variable": "N", "level": "", "statistic": "count",
                     "answered": n["answered"], "did not answer": n["did not answer"]})
    return pd.DataFrame(rows)


def main():
    mv = pd.read_csv(OUT / "multiverse.csv")
    it = pd.read_csv(OUT / "interaction.csv")
    s = pd.read_csv(OUT / "sesoi.csv")  # written by sample_flow.py
    sesoi = dict(zip(s["multiplier"], s["points"]))

    tables = {"table2_main": table2(mv), "summary_multiverse": summary(mv, sesoi),
              "rq3_choices": rq3(mv), "nonresponse": nonresponse()}
    tables["rq4_career"], tables["rq4_share"] = rq4(it)
    for name, tab in tables.items():
        tab.to_csv(OUT / f"{name}.csv", index=False, float_format="%.4g")
        print(f"\n== {name}\n{tab.round(3).to_string(index=False)}")


if __name__ == "__main__":
    main()
