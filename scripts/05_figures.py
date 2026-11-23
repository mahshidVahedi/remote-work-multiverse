"""Step 5: specification curves, one figure per survey year.


Writes output/fig_speccurve_<year>.png (300 dpi) and .pdf.

Each figure has two columns because OLS gaps (points) and ordinal-logit odds
ratios are on different scales: left OLS, right ordinal logit. Top panels
show the remote - in-person gap of every specification, sorted, with its
95% CI; the bottom panels mark which option of each choice the
specification uses (Simonsohn et al., 2020). The main specification is
drawn as a diamond.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"

INK, INK2, GRID = "#0b0b0b", "#52514e", "#d9d8d4"
SERIES = "#2a78d6"
OFF = "#e4e3df"  # option not used

CHOICES = {  # (column, option value, row label)
    "2024": [("sample", "employed", "Employed only"),
             ("sample", "employed+freelance", "+ freelance-only"),
             ("controls", "a", "Controls: country"),
             ("controls", "b", "+ Age, WorkExp"),
             ("controls", "c", "+ OrgSize, ICorPM, DevType")],
}
CHOICES["2025"] = [("your_choice", "hybrid", "Your choice = hybrid"),
                   ("your_choice", "remote", "Your choice = remote"),
                   ("your_choice", "dropped", "Your choice dropped")] + CHOICES["2024"]
MAIN = {"2024": "none", "2025": "hybrid"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.5,
                     "axes.edgecolor": INK2, "axes.labelcolor": INK, "text.color": INK,
                     "xtick.color": INK2, "ytick.color": INK2})


def is_main(df, year):
    return (df["sample"] == "employed") & (df["controls"] == "c") & (df["your_choice"] == MAIN[year])


def panel(ax_top, ax_bot, d, year, model, sesoi):
    d = d.sort_values("remote_est").reset_index(drop=True)
    x = np.arange(len(d))
    main = is_main(d, year).to_numpy()

    ax_top.vlines(x, d["remote_lo"], d["remote_hi"], color=SERIES, alpha=0.35, lw=2)
    ax_top.scatter(x[~main], d.loc[~main, "remote_est"], s=22, color=SERIES, zorder=3,
                   edgecolor="white", linewidth=0.8)
    ax_top.scatter(x[main], d.loc[main, "remote_est"], s=48, marker="D", color=INK, zorder=4,
                   edgecolor="white", linewidth=0.8, label="Main specification")

    if model == "ols":
        ax_top.axhline(0, color=INK2, lw=0.8)
        ax_top.axhline(sesoi, color=INK2, lw=1, ls="--", label=f"SESOI = {sesoi:.3f} points (0.2 SD)")
        ax_top.set_ylabel("Remote - in-person gap\n(JobSat points, 95% CI)")
        ax_top.set_title("OLS", loc="left", fontsize=9, color=INK)
    else:
        ax_top.set_yscale("log")
        ax_top.axhline(1, color=INK2, lw=0.8)
        ax_top.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("%.2f"))
        ax_top.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax_top.set_yticks([1.0, 1.2, 1.4, 1.6])
        ax_top.set_ylabel("Remote vs in-person\n(odds ratio, 95% CI)")
        ax_top.set_title("Ordinal logit", loc="left", fontsize=9, color=INK)
    ax_top.grid(axis="y", color=GRID, lw=0.5)
    ax_top.set_xticks([])
    ax_top.set_xlim(-0.6, len(d) - 0.4)
    for s in ["top", "right"]:
        ax_top.spines[s].set_visible(False)

    rows = CHOICES[year]
    for i, (col, val, _) in enumerate(rows):
        used = (d[col] == val).to_numpy()
        ax_bot.scatter(x[~used], np.full((~used).sum(), i), s=14, color=OFF)
        ax_bot.scatter(x[used], np.full(used.sum(), i), s=14, color=SERIES)
    ax_bot.set_yticks(range(len(rows)))
    ax_bot.set_yticklabels([r[2] for r in rows])
    ax_bot.invert_yaxis()
    ax_bot.set_xlim(ax_top.get_xlim())
    ax_bot.set_xticks(x)
    ax_bot.set_xticklabels([str(i + 1) for i in x], fontsize=6.5)
    ax_bot.set_xlabel("Specifications, sorted by estimate")
    for s in ["top", "right", "left"]:
        ax_bot.spines[s].set_visible(False)
    ax_bot.tick_params(axis="y", length=0)


def main():
    mv = pd.read_csv(OUT / "multiverse.csv")
    s = pd.read_csv(OUT / "sesoi.csv")
    sesoi = float(s.loc[s["multiplier"] == 0.2, "points"].iloc[0])
    for year in ["2024", "2025"]:
        m = mv[mv["year"].astype(str) == year]
        n_rows = len(CHOICES[year])
        fig, axes = plt.subplots(2, 2, figsize=(10, 3.2 + 0.22 * n_rows), sharex="col",
                                 gridspec_kw={"height_ratios": [3, 0.32 * n_rows], "hspace": 0.08,
                                              "wspace": 0.3})
        for j, model in enumerate(["ols", "ologit"]):
            panel(axes[0, j], axes[1, j], m[m["model"] == model], year, model, sesoi)
        axes[1, 1].set_yticklabels([])
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper right", bbox_to_anchor=(0.99, 1.0), ncol=2,
                   frameon=False, fontsize=8)
        fig.suptitle(f"Specification curve, {year} survey ({len(m)} specifications)",
                     x=0.01, ha="left", fontsize=10.5, color=INK)
        for ext in ["png", "pdf"]:
            fig.savefig(OUT / f"fig_speccurve_{year}.{ext}", dpi=300, bbox_inches="tight")
        plt.close(fig)
        print(f"wrote output/fig_speccurve_{year}.png and .pdf")


if __name__ == "__main__":
    main()
