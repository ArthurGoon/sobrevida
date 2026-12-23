"""Conformal lower bound for the time to death (Candes, Lei and Ren, 2023).

Usage: python -m sobrevida.conformal [--alpha 0.1] [--no-gap2022]

Target: ``T~ = min(T_death, TAU)``, where a discharge counts as ``T_death > TAU`` (no death up to
day 60, the subdistribution data set of docs/design.md). All censoring is administrative at
``TAU``, so the censoring survival is 1 before ``TAU`` and, with ``c0 = TAU``, every weight of
the Candes, Lei and Ren method is 1 and ``T~`` is observed for every patient. The method then
reduces to one sided split conformal prediction on ``T~``.

Base predictor: the quantile ``q(x)`` = smallest grid time with ``F1(t|x) >= alpha`` (``TAU`` if
the CIF never gets there). Score ``s = q(x) - T~``. The bound is ``L(x) = q(x) - c`` where ``c``
is the finite sample corrected ``1 - alpha`` quantile of ``s`` on ``calib``, truncated to
``[0, TAU]``. Under exchangeability between ``calib`` and the evaluated set,
``P(T~ >= L(X)) >= 1 - alpha``. The Mondrian variant computes ``c`` separately inside each age
band, which gives coverage per age band instead of only marginally.

Times are ``los + 0.5`` with integer ``los`` (one day apart) and the grid is the integers 1 to
59. The offset found on real data is 0.5, equivalent to any offset in (0, 1]: it moves the
bound back one grid step (1 day), to the last grid time with ``F1 < alpha``. With offset 0 the
miss event is ``los <= q - 1``, whose probability is ``F1(q) >= alpha`` by definition of ``q``,
so the raw quantile under-covers even for a calibrated model. Because the offset is positive,
``L < TAU`` holds for almost everyone, so the table reports instead the share of bounds that
certify no hospital death up to day 60 (``L >= TAU - 1``) and the share of empty bounds
(``L <= 0.5``).

The best classical model and the best network are the ones with the highest Uno C on ``val``
(read from ``results/tables/in_distribution.csv``); the test set never drives a choice.
Only aggregates are written to ``results/``; no patient identifier leaves this module.
"""

from __future__ import annotations

import argparse
import time as clock

import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.models import registry

ALPHA = 0.1
MIN_GROUP = 50  # Mondrian groups smaller than this fall back to the marginal offset
Z95 = 1.959964


def quantile_time(
    cif: np.ndarray, times: np.ndarray, alpha: float, tau: float = config.TAU
) -> np.ndarray:
    """Smallest time in ``times`` with ``cif >= alpha`` per row, ``tau`` if it never gets there."""
    cif = np.asarray(cif)
    times = np.asarray(times, dtype=float)
    reached = cif >= alpha
    first = reached.argmax(axis=1)
    return np.where(reached.any(axis=1), times[first], tau).astype(float)


def fit_offset(q_calib: np.ndarray, t_calib: np.ndarray, alpha: float = ALPHA) -> float:
    """Finite sample corrected quantile of ``s = q - T~`` at level ``ceil((n+1)(1-alpha))/n``.

    Returns ``+inf`` when the level exceeds 1 (calibration set too small), so that the bound
    becomes 0 and coverage is trivially kept.
    """
    s = np.asarray(q_calib, dtype=float) - np.asarray(t_calib, dtype=float)
    n = len(s)
    k = int(np.ceil((n + 1) * (1 - alpha)))
    if n == 0 or k > n:
        return float("inf")
    return float(np.sort(s)[k - 1])


def lower_bound(q: np.ndarray, offset, tau: float = config.TAU) -> np.ndarray:
    """``L = q - offset`` truncated to ``[0, tau]``; ``offset`` is a scalar or one value per row."""
    return np.clip(np.asarray(q, dtype=float) - offset, 0.0, tau)


def covered(lower: np.ndarray, t_true: np.ndarray) -> np.ndarray:
    return np.asarray(lower) <= np.asarray(t_true)


def coverage(lower: np.ndarray, t_true: np.ndarray) -> float:
    """Fraction of patients whose true ``T~`` is at or above the lower bound."""
    return float(covered(lower, t_true).mean())


def mondrian_offsets(
    q_calib: np.ndarray, t_calib: np.ndarray, groups: np.ndarray, alpha: float = ALPHA
) -> dict[str, float]:
    """One offset per group; groups under ``MIN_GROUP`` rows use the marginal offset."""
    groups = np.asarray(groups).astype(str)
    q_calib, t_calib = np.asarray(q_calib), np.asarray(t_calib)
    marginal = fit_offset(q_calib, t_calib, alpha)
    out = {}
    for g in np.unique(groups):
        m = groups == g
        out[g] = fit_offset(q_calib[m], t_calib[m], alpha) if m.sum() >= MIN_GROUP else marginal
    return out


def mondrian_bound(
    q: np.ndarray, groups: np.ndarray, offsets: dict[str, float], fallback: float
) -> np.ndarray:
    off = np.array([offsets.get(g, fallback) for g in np.asarray(groups).astype(str)])
    return lower_bound(q, off)


def target_time(time: np.ndarray, event: np.ndarray, tau: float = config.TAU) -> np.ndarray:
    """``T~``: death time (capped at tau) for deaths, ``tau`` for discharge and censoring."""
    return np.where(np.asarray(event) == config.EVENT_DEATH, np.minimum(time, tau), tau)


# ---------------------------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------------------------
def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + Z95**2 / n
    c = (p + Z95**2 / (2 * n)) / d
    h = Z95 * np.sqrt(p * (1 - p) / n + Z95**2 / (4 * n**2)) / d
    return float(c - h), float(c + h)


def summarize(
    lower: np.ndarray, t_true: np.ndarray, meta: pd.DataFrame, tau: float = config.TAU
) -> pd.DataFrame:
    """Coverage and width summaries overall and by age band, region and year."""
    cov = covered(lower, t_true)
    rows = []
    levels = [("all", "all", np.ones(len(lower), dtype=bool))]
    for var in ("age_band", "region", "year"):
        for lev in sorted(meta[var].astype(str).unique()):
            levels.append((var, lev, (meta[var].astype(str) == lev).to_numpy()))
    for var, lev, m in levels:
        n = int(m.sum())
        lo, hi = wilson(int(cov[m].sum()), n)
        rows.append(
            {
                "group_var": var,
                "level": lev,
                "n": n,
                "coverage": float(cov[m].mean()) if n else float("nan"),
                "coverage_lo": lo,
                "coverage_hi": hi,
                "frac_L_ge_tau_minus_1": float((lower[m] >= tau - 1).mean()) if n else float("nan"),
                "frac_L_trivial": float((lower[m] <= 0.5).mean()) if n else float("nan"),
                "frac_L_ge_7": float((lower[m] >= 7).mean()) if n else float("nan"),
                "median_L": float(np.median(lower[m])) if n else float("nan"),
                "mean_L": float(lower[m].mean()) if n else float("nan"),
            }
        )
    return pd.DataFrame(rows)


def choose_models() -> dict[str, str]:
    """Best classical and best network by validation Uno C, from the saved table."""
    from sobrevida.evaluate import best_by_uno

    val = pd.read_csv(config.TABLES / "in_distribution.csv", keep_default_na=False)
    val = val[val["split"] == "val"]
    return {
        "classical": best_by_uno(val, registry.CLASSICAL),
        "network": best_by_uno(val, registry.NEURAL),
    }


def run(alpha: float = ALPHA, with_gap2022: bool = True) -> pd.DataFrame:
    from sobrevida.data.splits import load_split
    from sobrevida.evaluate import get_predictions, grid

    chosen = choose_models()
    print("models:", chosen, flush=True)
    times = grid()
    names = ("calib", "test") + (("gap2022",) if with_gap2022 else ())
    target, meta = {}, {}
    for name in names:
        _, t, e, m = load_split(name)
        target[name] = target_time(t, e)
        meta[name] = m[["year", "region", "age_band"]]
    rows = []
    for kind, model in chosen.items():
        q = {s: quantile_time(get_predictions(s, model), times, alpha) for s in names}
        bands = {s: meta[s]["age_band"].to_numpy() for s in names}
        off = fit_offset(q["calib"], target["calib"], alpha)
        offs = mondrian_offsets(q["calib"], target["calib"], bands["calib"], alpha)
        variants = {
            "marginal": (lower_bound(q["test"], off), off),
            "mondrian_age": (mondrian_bound(q["test"], bands["test"], offs, off), float("nan")),
        }
        if with_gap2022:
            off_g = fit_offset(q["gap2022"], target["gap2022"], alpha)
            variants["marginal_gap2022"] = (lower_bound(q["test"], off_g), off_g)
        variants["uncalibrated"] = (lower_bound(q["test"], 0.0), 0.0)  # reference: offset 0
        for variant, (lower, offset) in variants.items():
            df = summarize(lower, target["test"], meta["test"])
            df.insert(0, "offset_days", offset)
            df.insert(0, "variant", variant)
            df.insert(0, "model", model)
            df.insert(0, "kind", kind)
            df["alpha"] = alpha
            rows.append(df)
    return pd.concat(rows, ignore_index=True)


def make_figure(table: pd.DataFrame, alpha: float = ALPHA) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    shown = table[table["variant"].isin(["marginal", "mondrian_age"])]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
    style = {
        ("classical", "marginal"): ("#56B4E9", "o"),
        ("classical", "mondrian_age"): ("#0072B2", "s"),
        ("network", "marginal"): ("#E69F00", "o"),
        ("network", "mondrian_age"): ("#D55E00", "s"),
    }
    for ax, var in zip(axes, ("age_band", "region", "year"), strict=True):
        sub = shown[shown["group_var"] == var]
        levels = list(dict.fromkeys(sub["level"]))
        for j, ((kind, variant), (color, marker)) in enumerate(style.items()):
            s = sub[(sub["kind"] == kind) & (sub["variant"] == variant)].set_index("level")
            s = s.reindex(levels)
            x = np.arange(len(levels)) + (j - 1.5) * 0.15
            err = np.vstack([s["coverage"] - s["coverage_lo"], s["coverage_hi"] - s["coverage"]])
            model = shown[shown["kind"] == kind]["model"].iloc[0]
            label = f"{registry.DISPLAY_NAMES[model]}, {variant}"
            ax.errorbar(
                x, s["coverage"], yerr=err, fmt=marker, color=color, ms=4, lw=1, label=label
            )
        ax.axhline(1 - alpha, color="k", ls="--", lw=1)
        ax.set_xticks(range(len(levels)), levels, rotation=45, ha="right", fontsize=8)
        ax.set_title(f"By {var.replace('_', ' ')}")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("Coverage of the lower bound (test 2023-2024)")
    axes[0].set_ylim(0.87, 0.96)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=8, frameon=False)
    fig.suptitle(f"Conformal lower bound for time to death, target coverage {1 - alpha:.0%}")
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES / "conformal_coverage.png", dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--alpha", type=float, default=ALPHA)
    parser.add_argument("--no-gap2022", action="store_true")
    args = parser.parse_args()
    t0 = clock.perf_counter()
    table = run(args.alpha, with_gap2022=not args.no_gap2022)
    config.TABLES.mkdir(parents=True, exist_ok=True)
    table.to_csv(config.TABLES / "conformal_coverage.csv", index=False)
    make_figure(table, args.alpha)
    print(f"done in {clock.perf_counter() - t0:.0f}s")


if __name__ == "__main__":
    main()
