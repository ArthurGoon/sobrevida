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


def main_figure(runs: pd.DataFrame, nets: pd.DataFrame, classic: pd.DataFrame, path) -> None:
    """Difference of each model to Fine-Gray on the test set (README, in Portuguese).

    Large dot and line: mean difference and 95% interval by municipality, from the result tables.
    Small dots: the training seeds of each network. Values are multiplied by 100.
    """
    models = ["deephit", "deepsurv", "loghaz", "finegray", "coxcs", "rsf"]
    names = {"coxcs": "Cox", "loghaz": "Logistic hazard"}
    network, classical = "#0f8f84", "#d9622b"
    ypos = np.arange(len(models))[::-1]
    other = classic[~classic["model"].isin(nets["model"])]
    diffs = pd.concat([nets.rename(columns={"mean_diff": "diff"}), other])
    diffs = diffs.set_index(["model", "metric"])[["diff", "lo", "hi"]]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    panels = (  # metric, title, axis label
        (
            "uno_c",
            "Ordena melhor os pacientes?",
            "pares a mais na ordem certa, em 100 (maior é melhor)",
        ),
        ("ici", "Acerta mais a probabilidade?", "erro do risco, em pontos (menor é melhor)"),
    )
    for ax, (key, title, xlabel) in zip(axes, panels, strict=True):
        ax.axvline(0, color="0.15", lw=1.2)
        for y, m in zip(ypos, models, strict=True):
            color = network if m in set(nets["model"]) else classical
            if m == "finegray":
                ax.plot(0, y, "o", color=color, ms=9, mec="white", mew=1.5)
                continue
            d, lo, hi = 100 * diffs.loc[(m, key)].to_numpy(dtype=float)
            sub = nets[(nets["model"] == m) & (nets["metric"] == key)]
            if len(sub):
                seeds = runs.loc[runs["model"] == m, f"test_{key}"].to_numpy(dtype=float)
                ref = seeds.mean() - d / 100
                shift = np.where(np.arange(len(seeds)) % 2, 0.24, -0.24)
                ax.scatter(100 * (seeds - ref), y + shift, color=color, s=18, alpha=0.5, lw=0)
            ax.plot([lo, hi], [y, y], color=color, lw=2.2)
            ax.plot(d, y, "o", color=color, ms=9, mec="white", mew=1.5)
        ax.set_title(title, fontsize=13, loc="left")
        ax.set_xlabel(xlabel, fontsize=10.5)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:+g}".replace(".", ",") if v else "0")
    axes[0].set_yticks(ypos)
    axes[0].set_yticklabels([names.get(m, _label(m)) for m in models], fontsize=12)
    axes[0].set_ylim(-0.6, len(models) - 0.4)
    handles = [
        plt.Line2D([], [], marker="o", ms=8, lw=2.2, color=network, label="rede neural"),
        plt.Line2D([], [], marker="o", ms=8, lw=2.2, color=classical, label="modelo clássico"),
        plt.Line2D([], [], marker="o", ls="", ms=4, color=network, alpha=0.5, label="cada treino"),
    ]
    fig.suptitle("Diferença para o Fine-Gray, com margem de erro de 95%", x=0.01, ha="left")
    fig.legend(handles=handles, loc="upper right", ncol=3, frameon=False, fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path)
    plt.close(fig)


def main_figure_from_tables() -> None:
    _style()
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    runs = pd.read_csv(config.TABLES / "seed_runs.csv")
    nets = pd.read_csv(config.TABLES / "network_vs_finegray.csv")
    classic = pd.read_csv(config.TABLES / "cluster_differences.csv")
    main_figure(runs, nets, classic, config.FIGURES / "main_figure.png")


if __name__ == "__main__":
    main_figure_from_tables()
