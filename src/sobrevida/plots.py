"""Figures of the evaluation (matplotlib, Okabe-Ito palette, readable at README width)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from sobrevida import config  # noqa: E402
from sobrevida.metrics import aalen_johansen  # noqa: E402
from sobrevida.models import registry  # noqa: E402

COLORS = {
    "null": "#7f7f7f",
    "coxcs": "#0072B2",
    "finegray": "#56B4E9",
    "rsf": "#009E73",
    "deepsurv": "#D55E00",
    "deephit": "#CC79A7",
    "loghaz": "#E69F00",
}
STYLES = {
    "null": ":",
    "coxcs": "-",
    "finegray": "--",
    "rsf": "-.",
    "deepsurv": "-",
    "deephit": "--",
    "loghaz": "-.",
}


def _style() -> None:
    plt.rcParams.update(
        {
            "font.size": 11,
            "axes.labelsize": 12,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "figure.dpi": 100,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
        }
    )


def _label(m: str) -> str:
    return registry.DISPLAY_NAMES.get(m, m)


def cif_figure(cifs, time, event, train_time, train_event, grid, path) -> None:
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.plot(
        grid,
        aalen_johansen(time, event, grid),
        color="black",
        lw=2.8,
        label="Observed, test 2023-2024 (Aalen-Johansen)",
    )
    ax.plot(
        grid,
        aalen_johansen(train_time, train_event, grid),
        color="black",
        lw=2,
        ls="--",
        label="Observed, train 2020-2021 (Aalen-Johansen)",
    )
    for m, c in cifs.items():
        if m == "null":
            continue
        ax.plot(
            grid,
            c.mean(axis=0),
            color=COLORS[m],
            ls=STYLES[m],
            lw=1.8,
            label=f"{_label(m)}, mean predicted",
        )
    ax.set_xlabel("Days since admission")
    ax.set_ylabel("Cumulative incidence of in-hospital death")
    ax.legend(fontsize=9, frameon=False)
    fig.savefig(path)
    plt.close(fig)


def calibration_figure(cal: pd.DataFrame, path) -> None:
    models = list(dict.fromkeys(cal["model"]))
    ncol = 4
    nrow = int(np.ceil(len(models) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(4 * ncol, 3.8 * nrow), sharex=True, sharey=True)
    axes = np.atleast_1d(axes).ravel()
    top = float(max(cal["mean_pred"].max(), cal["obs_hi"].max())) * 1.05
    for ax, m in zip(axes, models, strict=False):
        d = cal[cal["model"] == m]
        ax.plot([0, top], [0, top], color="black", lw=1, ls="--")
        ax.errorbar(
            d["mean_pred"],
            d["obs"],
            yerr=[(d["obs"] - d["obs_lo"]).clip(lower=0), (d["obs_hi"] - d["obs"]).clip(lower=0)],
            fmt="o",
            color=COLORS[m],
            capsize=2,
        )
        ax.set_title(f"{_label(m)} (ICI {d['ici'].iloc[0]:.3f})", fontsize=10)
        ax.set_xlim(0, top)
        ax.set_ylim(0, top)
    for ax in axes[len(models) :]:
        ax.axis("off")
    for ax in axes[::ncol]:
        ax.set_ylabel("Observed 28-day incidence")
    for i, ax in enumerate(axes[: len(models)]):
        if i + ncol >= len(models):  # no visible panel below: show the x axis here
            ax.tick_params(labelbottom=True)
            ax.set_xlabel("Mean predicted 28-day incidence")
    fig.savefig(path)
    plt.close(fig)


def forest_figure(table: pd.DataFrame, path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=True)
    models = list(table["model"])
    ypos = np.arange(len(models))[::-1]
    for ax, key, xlabel in (
        (axes[0], "uno_c", "Uno C-index (higher is better)"),
        (axes[1], "ibs", "Integrated Brier score (lower is better)"),
    ):
        for y, (_, r) in zip(ypos, table.iterrows(), strict=True):
            ax.errorbar(
                r[key],
                y,
                xerr=[[max(0.0, r[key] - r[f"{key}_lo"])], [max(0.0, r[f"{key}_hi"] - r[key])]],
                fmt="o",
                color=COLORS[r["model"]],
                capsize=3,
            )
        ax.set_xlabel(xlabel)
    real = table[table["model"] != "null"]
    lo, hi = real["uno_c_lo"].min() - 0.005, real["uno_c_hi"].max() + 0.005
    axes[0].set_xlim(lo, hi)
    for y, (_, r) in zip(ypos, table.iterrows(), strict=True):
        if not lo <= r["uno_c"] <= hi:  # e.g. the null model at 0.5
            axes[0].annotate(
                f"{r['uno_c']:.3f} (off scale)",
                (lo, y),
                xytext=(4, 0),
                textcoords="offset points",
                va="center",
                fontsize=9,
                color="0.3",
            )
    axes[0].set_yticks(ypos)
    axes[0].set_yticklabels([_label(m) for m in models])
    fig.savefig(path)
    plt.close(fig)


def shift_figure(val: pd.DataFrame, test: pd.DataFrame, path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.5), sharey=True)
    models = list(test["model"])
    ypos = np.arange(len(models))[::-1]
    for ax, key, xlabel in (
        (axes[0], "uno_c", "Uno C-index"),
        (axes[1], "ibs", "Integrated Brier score"),
        (axes[2], "ici", "ICI at 28 days"),
    ):
        for y, m in zip(ypos, models, strict=True):
            v = float(val.loc[val["model"] == m, key].iloc[0])
            t = float(test.loc[test["model"] == m, key].iloc[0])
            ax.plot([v, t], [y, y], color="#999999", lw=1.5, zorder=1)
            ax.scatter(v, y, color=COLORS[m], marker="o", s=60, zorder=2, label="Validation")
            ax.scatter(
                t, y, color=COLORS[m], marker="s", s=60, zorder=2, edgecolor="black", label="Test"
            )
        ax.set_xlabel(xlabel)
    axes[0].set_yticks(ypos)
    axes[0].set_yticklabels([_label(m) for m in models])
    handles = [
        plt.Line2D([], [], marker="o", ls="", color="#444444", label="Validation 2020-2021"),
        plt.Line2D([], [], marker="s", ls="", color="#444444", mec="black", label="Test 2023-2024"),
    ]
    fig.legend(
        handles=handles, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.04)
    )
    fig.savefig(path)
    plt.close(fig)


def make_all(test_table, val_table, cal, cifs_test, tt, et, ttr, etr, grid) -> None:
    _style()
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    cif_figure(cifs_test, tt, et, ttr, etr, grid, config.FIGURES / "cif_observed_vs_predicted.png")
    calibration_figure(cal, config.FIGURES / "calibration_deciles.png")
    forest_figure(test_table, config.FIGURES / "metrics_forest.png")
    shift_figure(val_table, test_table, config.FIGURES / "shift_gap.png")


def main_figure(runs: pd.DataFrame, cluster: pd.DataFrame, path) -> None:
    """Test Uno C and calibration error per model, read from the result tables.

    Networks: one dot per training seed and a vertical mark at the mean. Classical models: one fit
    with the 95% interval of the municipality bootstrap. The band is the Fine-Gray interval.
    """
    models = ["deephit", "deepsurv", "loghaz", "finegray", "coxcs", "rsf"]
    ypos = np.arange(len(models))[::-1]
    c = cluster.set_index(["model", "metric"])
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
    panels = (
        ("uno_c", "A. Ranking of patients", "Uno C-index (higher is better)"),
        ("ici", "B. Calibration error at 28 days", "mean error by risk decile (lower is better)"),
    )
    for ax, (key, title, xlabel) in zip(axes, panels, strict=True):
        ref = c.loc[("finegray", key)]
        ax.axvspan(ref["lo"], ref["hi"], color=COLORS["finegray"], alpha=0.15, lw=0)
        ax.axvline(ref["value"], color=COLORS["finegray"], lw=1, ls="--")
        for y, m in zip(ypos, models, strict=True):
            seeds = runs.loc[runs["model"] == m, f"test_{key}"].to_numpy(dtype=float)
            if len(seeds):
                shift = np.linspace(-0.16, 0.16, len(seeds))
                ax.scatter(seeds, y + shift, color=COLORS[m], s=26, alpha=0.75, lw=0)
                ax.plot([seeds.mean()] * 2, [y - 0.32, y + 0.32], color="0.15", lw=2.2)
            else:
                r = c.loc[(m, key)]
                err = [[r["value"] - r["lo"]], [r["hi"] - r["value"]]]
                ax.errorbar(r["value"], y, xerr=err, fmt="s", color=COLORS[m], capsize=3)
        ax.set_title(title, fontsize=12, loc="left")
        ax.set_xlabel(xlabel)
    null = float(c.loc[("null", "ici"), "value"])
    axes[1].axvline(null, color="0.4", ls=":", lw=1.5)
    axes[1].text(null + 0.001, ypos[0] + 0.42, "no covariates", fontsize=8.5, color="0.3")
    axes[0].set_yticks(ypos)
    axes[0].set_yticklabels([_label(m) for m in models])
    axes[0].set_ylim(-0.6, len(models) - 0.3)
    handles = [
        plt.Line2D([], [], marker="o", ls="", color="0.45", label="network: one training seed"),
        plt.Line2D(
            [], [], marker="|", ls="", ms=13, mew=2.2, color="0.15", label="network: mean of seeds"
        ),
        plt.Line2D([], [], marker="s", ls="-", color="0.45", label="classical model, 95% CI"),
        plt.Rectangle(
            (0, 0), 1, 1, color=COLORS["finegray"], alpha=0.25, label="Fine-Gray, 95% CI"
        ),
    ]
    fig.legend(handles=handles, loc="upper center", ncol=4, frameon=False, fontsize=9.5)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path)
    plt.close(fig)


def main_figure_from_tables() -> None:
    _style()
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    runs = pd.read_csv(config.TABLES / "seed_runs.csv")
    cluster = pd.read_csv(config.TABLES / "cluster_bootstrap.csv", keep_default_na=False)
    main_figure(runs, cluster, config.FIGURES / "main_figure.png")


if __name__ == "__main__":
    main_figure_from_tables()
