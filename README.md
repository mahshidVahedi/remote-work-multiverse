# How Robust Is the Remote-Work Satisfaction Gap? A Multiverse Analysis of Stack Overflow Surveys

Code and documentation for a course paper (Scientific Research Techniques and Publication Ethics, Istanbul University) by Mahshid Vahedi. The study estimates the job-satisfaction gap between remote, hybrid and in-person developers in the 2024 and 2025 Stack Overflow Developer Surveys under 48 registered analytic specifications.

Preregistration (OSF): https://doi.org/10.17605/OSF.IO/FE3UM (registered 17 November 2026)

## Data

The raw data are not stored in this repository. Download them from the Stack Overflow survey archive on GitHub and place them as below:

- https://github.com/StackExchange/Survey/tree/main/packages/archive/2024 (results.csv, schema.csv)
- https://github.com/StackExchange/Survey/tree/main/packages/archive/2025 (results.csv, schema.csv)

```
data/raw/2024/results.csv
data/raw/2024/schema.csv
data/raw/2025/results.csv
data/raw/2025/schema.csv
```

Files were downloaded on 1 November 2026. Their full SHA-256 checksums are in `CHECKSUMS.sha256`.

The survey data are released by Stack Overflow under the Open Database License (ODbL). Derived tables in `output/` are shared under the same licence, with attribution to Stack Overflow.

## Reproduce

Python 3.13 (`pip install -r requirements.txt`). From the repository root:

```
python scripts/verify_checksums.py
python scripts/sample_flow.py
python scripts/01_prepare.py
python scripts/check_ologit.py
python scripts/02_multiverse.py
```

`01_prepare.py` applies the sample filters and recoding and writes `data/processed/analysis_<year>.csv` (not committed) and `output/prepare_checks.csv`. `02_multiverse.py` fits the 48 registered specifications and the RQ4 interaction models and writes `output/multiverse.csv` and `output/interaction.csv` (about 3 minutes). The ordinal logit is implemented in `scripts/ologit.py` with an analytic gradient; `check_ologit.py` compares it with statsmodels' OrderedModel.

## Files

| Path | Content |
|---|---|
| `CHECKSUMS.sha256` | SHA-256 of the four raw files |
| `codebook.md` | Coding of each variable in 2024 and 2025 and the mapping between the years |
| `scripts/verify_checksums.py` | Checksum check |
| `scripts/sample_flow.py` | Sample flow and SESOI |
| `scripts/01_prepare.py` | Analysis files: filters and recoding |
| `scripts/ologit.py` | Ordinal logit with country-clustered SEs |
| `scripts/check_ologit.py` | Check of ologit.py against statsmodels |
| `scripts/02_multiverse.py` | 48 specifications and RQ4 interaction models |
| `output/` | Tables produced by the scripts |

The analysis scripts for the 48 specifications will be added after the preregistration.
