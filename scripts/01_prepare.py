"""Step 1: build the analysis files for 2024 and 2025.

Reads data/raw/<year>/results.csv and writes
    data/processed/analysis_<year>.csv   one row per respondent, recoded
    output/prepare_checks.csv            N and missing values per variable

The file for each year holds the main sample (employed full- or part-time)
and the freelance-only rows, marked by the column `sample`. Script 02 picks
the rows it needs for each specification. All coding rules follow sections 3
and 4 of the OSF preregistration (doi.org/10.17605/OSF.IO/FE3UM).
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
OUT = ROOT / "output"
YEARS = ["2024", "2025"]

# Expected counts from the preregistration (sample-flow table).
EXPECTED_N = {"2024": (25280, 1278), "2025": (20894, 1437)}  # (employed, freelance-only)

PRO = "I am a developer by profession"
EMPLOYED = {"Employed, full-time", "Employed, part-time", "Employed"}
FREELANCE = "Independent contractor, freelancer, or self-employed"
UNDER_18 = "Under 18 years old"
COLS = ["ResponseId", "MainBranch", "Employment", "Age", "RemoteWork", "JobSat",
        "WorkExp", "OrgSize", "ICorPM", "DevType", "Country"]

# RemoteWork: 2024 and 2025 options -> 3 levels. "Your choice" (2025 only) is
# kept as its own label here and coded in script 02, because its coding is
# one of the analytic choices.
REMOTE_MAP = {
    "Remote": "Remote",
    "In-person": "In-person",
    "Hybrid (some remote, some in-person)": "Hybrid",                # 2024
    "Hybrid (some in-person, leans heavy to flexibility)": "Hybrid",  # 2025
    "Hybrid (some remote, leans heavy to in-person)": "Hybrid",       # 2025
    "Your choice (very flexible, you can come in when you want or just as needed)": "Your choice",
}

# OrgSize: merge the 2024 small bands into the 2025 band; shorten long labels.
# The raw "I don't know" uses a curly apostrophe, so both spellings are mapped.
ORG_MAP = {
    "2 to 9 employees": "Less than 20 employees",
    "10 to 19 employees": "Less than 20 employees",
    "Just me - I am a freelancer, sole proprietor, etc.": "Just me",
    "I don’t know": "I don't know",
    "I don't know": "I don't know",
}

MIN_COUNTRY = 30  # countries below this in the main sample are pooled into "Other"


def options(cell):
    """Employment is multi-select in 2024 (';'-separated), single-select in 2025."""
    if pd.isna(cell):
        return set()
    return {x.strip() for x in str(cell).split(";")}


def load(year):
    d = pd.read_csv(RAW / year / "results.csv", usecols=COLS, low_memory=False)

    # Filters, same order as the sample-flow table.
    d = d[d["MainBranch"] == PRO]
    opts = d["Employment"].apply(options)
    employed = opts.apply(lambda s: bool(s & EMPLOYED))
    freelance_only = opts.apply(lambda s: FREELANCE in s and not (s & EMPLOYED))
    d = d.assign(sample=np.select([employed, freelance_only], ["employed", "freelance"], ""))
    d = d[d["sample"] != ""]
    d = d[d["Age"] != UNDER_18]
    d = d[d["RemoteWork"].notna()].copy()   # JobSat filter is applied in main()

    answered = d["JobSat"].notna()
    n_emp = int((answered & (d["sample"] == "employed")).sum())
    n_free = int((answered & (d["sample"] == "freelance")).sum())
    if (n_emp, n_free) != EXPECTED_N[year]:
        raise ValueError(f"{year}: got N = {n_emp}, {n_free}; preregistered {EXPECTED_N[year]}")
    return d


def recode(d):
    out = pd.DataFrame({"ResponseId": d["ResponseId"], "sample": d["sample"]})

    out["JobSat"] = d["JobSat"].astype("Int64")  # missing only in the non-response file

    unknown = set(d["RemoteWork"].unique()) - set(REMOTE_MAP)
    if unknown:
        raise ValueError(f"Unmapped RemoteWork options: {unknown}")
    out["arrangement"] = d["RemoteWork"].map(REMOTE_MAP)

    # WorkExp: values above 50 set to missing; 2025 blanks stay missing.
    out["WorkExp"] = d["WorkExp"].where(d["WorkExp"] <= 50)
    out["early_career"] = (out["WorkExp"] < 5).astype("Int64").where(out["WorkExp"].notna())

    out["Age"] = d["Age"].replace("Prefer not to say", np.nan)
    out["OrgSize"] = d["OrgSize"].replace(ORG_MAP)
    out["ICorPM"] = d["ICorPM"]
    out["DevType"] = d["DevType"]

    # Country: pool small countries, counted in the main (employed) analytic
    # sample only, so the same country groups are used in both sample options.
    counts = d.loc[(d["sample"] == "employed") & d["JobSat"].notna(), "Country"].value_counts()
    keep = set(counts[counts >= MIN_COUNTRY].index)
    out["Country"] = d["Country"].where(d["Country"].isin(keep), "Other")
    return out, len(counts) - len(keep)


def checks(year, df, pooled):
    emp = df[df["sample"] == "employed"]
    rows = [
        ("N employed (main sample)", len(emp)),
        ("N freelance-only (added in alternative sample)", int((df["sample"] == "freelance").sum())),
        ("Countries pooled into Other", pooled),
        ("Country groups used as fixed effects", emp["Country"].nunique()),
        ("Early career (WorkExp < 5), main sample", int(emp["early_career"].sum())),
    ]
    for c in ["WorkExp", "Age", "OrgSize", "ICorPM", "DevType", "Country"]:
        rows.append((f"Missing {c}, main sample", int(emp[c].isna().sum())))
    full = emp[["WorkExp", "Age", "OrgSize", "ICorPM", "DevType"]].notna().all(axis=1)
    rows.append(("Complete cases for control set (c), main sample", int(full.sum())))
    for level, n in emp["arrangement"].value_counts().items():
        rows.append((f"Arrangement: {level}, main sample", int(n)))
    return pd.Series(dict(rows), name=year)


def main():
    PROC.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    table = []
    for year in YEARS:
        allrows, pooled = recode(load(year))
        df = allrows[allrows["JobSat"].notna()]
        df.to_csv(PROC / f"analysis_{year}.csv", index=False)
        allrows[allrows["sample"] == "employed"].to_csv(PROC / f"nonresponse_{year}.csv", index=False)
        table.append(checks(year, df, pooled))
    tab = pd.concat(table, axis=1).astype("Int64")
    tab.index.name = "Check"
    tab.to_csv(OUT / "prepare_checks.csv")
    print(tab.to_string())


if __name__ == "__main__":
    main()