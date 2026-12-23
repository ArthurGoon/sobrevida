"""Ablations of the neural survival models (docs/design.md, Ablations).

Three axes, each configuration trained with seeds 0, 1, 2 (``tune=False``, hyperparameters in
the constructor) on the same ``train`` split and evaluated on ``val`` and ``test``:

* depth: 1 to 4 hidden layers (DeepSurv and logistic hazard);
* intervals: 10, 20, 30, 60 time intervals (logistic hazard and DeepHit);
* ranking: DeepHit ``alpha`` in {0.2, 0.5, 0.8} x ``sigma`` in {0.1, 1.0}, plus ``alpha = 1``
  (no ranking term, ``sigma`` unused so it runs once).

Base configurations are the ones the search of ``sobrevida.train`` picked on ``val``
(DeepSurv: 64x2, dropout 0.3; logistic hazard: 128x3, dropout 0.2; DeepHit: 64x2, dropout 0.3,
alpha 0.2, sigma 1.0). Configurations shared by two axes are trained once. Selection of a
"best" value is always by ``val``; ``test`` is only reported.

Besides the headline metrics (``sobrevida.metrics.evaluate_all``) each row has ICI at 7 days
and the mean predicted F1(7) against Aalen-Johansen (bias), because the selected DeepHit
overestimated F1 in the first days.

``results/tables/ablations.csv`` has one row per (config, seed) and is resumable. Run
``python -m sobrevida.ablations`` (``--quick`` for a smoke run, ``--splits val`` to skip test,
``--seeds 0,1`` to restrict seeds). Heavy runs take the shared lock (docs/design.md, Compute)
once per unit.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import os
import tempfile
import time as clock
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.metrics import aalen_johansen, calibration_deciles, evaluate_all, ici
from sobrevida.models.neural import DeepHitCR, DeepSurv, LogisticHazard

LOCK_PATH = Path(os.environ.get("SOBREVIDA_LOCK", config.ROOT.parent / ".heavy.lock"))
LOCK_YIELD_SECONDS = 15.0
MIN_FREE_MB = 1200
SEEDS = (0, 1, 2)
MODEL_CLASSES = {"deepsurv": DeepSurv, "loghaz": LogisticHazard, "deephit": DeepHitCR}
BASE = {
    "deepsurv": {"hidden": 64, "depth": 2, "dropout": 0.3, "lr": 1e-3, "batch_size": 512},
    "loghaz": {"hidden": 128, "depth": 3, "dropout": 0.2, "lr": 1e-3, "batch_size": 512},
    "deephit": {
        "hidden": 64,
        "depth": 2,
        "dropout": 0.3,
        "lr": 1e-3,
        "batch_size": 256,
        "alpha": 0.2,
        "sigma": 1.0,
    },
}
DEPTHS = (1, 2, 3, 4)
INTERVALS = (10, 20, 30, 60)
ALPHAS = (0.2, 0.5, 0.8)
SIGMAS = (0.1, 1.0)
METRIC_KEYS = (
    "harrell_c",
    "uno_c",
    "ibs",
    "brier_7",
    "brier_14",
    "brier_28",
    "auc_7",
    "auc_14",
    "auc_28",
    "ici",
    "ici7",
    "f1_7_pred",
    "f1_7_aj",
    "f1_7_bias",
)
KEY_COLS = ["config", "seed"]


# ---------------------------------------------------------------------------
# Configurations
# ---------------------------------------------------------------------------


def _cid(model: str, p: dict) -> str:
    base = BASE[model]
    parts = [model]
    for k in ("depth", "num_durations", "alpha", "sigma"):
        if k in p and (k in base or (k == "num_durations" and model != "deepsurv")):
            parts.append(f"{k}={p[k]:g}")
    return "|".join(parts)


def build_configs(quick: bool = False) -> list[dict]:
    """Unique configurations ``{config, model, axes, params}`` of the three axes."""
    out: dict[str, dict] = {}

    def add(axis: str, value: float, model: str, **over) -> None:
        params = {**BASE[model], "num_durations": 30, **over}
        if model == "deephit" and params["alpha"] >= 1.0:
            params["sigma"] = BASE[model]["sigma"]  # unused at alpha = 1; fixed so it runs once
        cid = _cid(model, params)
        entry = out.setdefault(cid, {"config": cid, "model": model, "params": params, "axes": []})
        entry["axes"].append(f"{axis}:{value:g}")

    depths = (1, 3) if quick else DEPTHS
    intervals = (10, 30) if quick else INTERVALS
    for model in ("deepsurv", "loghaz"):
        for d in depths:
            add("depth", d, model, depth=d)
    for model in ("loghaz", "deephit"):
        for k in intervals:
            add("intervals", k, model, num_durations=k)
    alphas = (0.2, 1.0) if quick else (*ALPHAS, 1.0)
    for a in alphas:
        for sg in SIGMAS if a < 1.0 else (BASE["deephit"]["sigma"],):
            if quick and sg == 0.1:
                continue
            add("ranking", a, "deephit", alpha=a, sigma=sg)
    cfgs = list(out.values())
    for c in cfgs:
        c["axes"] = ";".join(c["axes"])
    return cfgs


# ---------------------------------------------------------------------------
# Resource handling
# ---------------------------------------------------------------------------


def available_mb() -> float:
    with open("/proc/meminfo") as fh:
        for line in fh:
            if line.startswith("MemAvailable"):
                return int(line.split()[1]) / 1024
    return float("inf")


@contextlib.contextmanager
def heavy_lock(enabled: bool = True, poll: float = 30.0) -> Iterator[None]:
    """Hold the shared heavy-job lock (docs/design.md, Compute) once memory is available."""
    if not enabled:
        yield
        return
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_PATH, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            while available_mb() < MIN_FREE_MB:
                print(f"waiting for memory ({available_mb():.0f} MB free)", flush=True)
                clock.sleep(poll)
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


# ---------------------------------------------------------------------------
# One unit: configuration x seed
# ---------------------------------------------------------------------------


def eval_split(model, X, t, e) -> dict:
    """Headline metrics plus ICI(7) and the mean F1(7) bias against Aalen-Johansen."""
    grid = np.asarray(config.GRID)
    cif = model.predict_cif(X, grid)
    out = evaluate_all(t, e, cif, grid, config.EVAL_TIMES, config.CALIB_TIME, config.TAU)
    j7 = int(np.argmin(np.abs(grid - 7.0)))
    out["ici7"] = ici(calibration_deciles(t, e, cif[:, j7], 7.0))
    out["f1_7_pred"] = float(cif[:, j7].mean())
    out["f1_7_aj"] = float(aalen_johansen(t, e, [7.0])[0])
    out["f1_7_bias"] = out["f1_7_pred"] - out["f1_7_aj"]
    return out


def run_unit(cfg: dict, seed: int, data: dict, splits: tuple[str, ...], fit_kw: dict) -> dict:
    """Train one (config, seed) and evaluate on the requested splits."""
    cls = MODEL_CLASSES[cfg["model"]]
    model = cls(seed=seed, tune=False, **cfg["params"], **fit_kw)
    X, t, e = data["train"]
    Xv, tv, ev = data["val"]
    start = clock.perf_counter()
    model.fit(X, t, e, Xv, tv, ev)
    seconds = clock.perf_counter() - start
    row = {
        "config": cfg["config"],
        "model": cfg["model"],
        "axes": cfg["axes"],
        "seed": seed,
        "depth": cfg["params"]["depth"],
        "num_durations": cfg["params"]["num_durations"],
        "n_cuts": None if model.cuts_ is None else len(model.cuts_),
        "alpha": cfg["params"].get("alpha") if cfg["model"] == "deephit" else np.nan,
        "sigma": cfg["params"].get("sigma") if cfg["model"] == "deephit" else np.nan,
        "best_epoch": model.epochs_trained_,
        "train_seconds": round(seconds, 1),
    }
    for split in splits:
        Xs, ts, es = data[split]
        for k, v in eval_split(model, Xs, ts, es).items():
            row[f"{split}_{k}"] = v
    return row


def _done(df: pd.DataFrame, cid: str, seed: int, splits: tuple[str, ...]) -> bool:
    if df.empty:
        return False
    m = df[(df["config"] == cid) & (df["seed"] == seed)]
    if m.empty:
        return False
    return all(f"{s}_ibs" in m and m[f"{s}_ibs"].notna().all() for s in splits)


def run_all(
    data: dict,
    out_csv: Path,
    seeds=SEEDS,
    splits=("val", "test"),
    quick: bool = False,
    use_lock: bool = True,
    fit_kw: dict | None = None,
    log: Callable[[str], None] = print,
) -> pd.DataFrame:
    """Run every missing (config, seed) unit, appending to ``out_csv`` after each one."""
    fit_kw = fit_kw or {}
    splits = tuple(splits)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(out_csv) if out_csv.exists() else pd.DataFrame()
    cfgs = build_configs(quick)
    total = len(cfgs) * len(seeds)
    n = 0
    for seed in seeds:
        for cfg in cfgs:
            n += 1
            if _done(df, cfg["config"], seed, splits):
                log(f"[{n}/{total}] skip {cfg['config']} seed={seed}")
                continue
            with heavy_lock(use_lock):
                row = run_unit(cfg, seed, data, splits, fit_kw)
            if use_lock:  # flock is not fair: give queued jobs a turn before the next unit
                clock.sleep(LOCK_YIELD_SECONDS)
            if not df.empty:  # replace a partial row (e.g. val only) with the fuller one
                df = df[~((df["config"] == cfg["config"]) & (df["seed"] == seed))]
            df = pd.DataFrame([*df.to_dict("records"), row])
            df.to_csv(out_csv, index=False)
            log(
                f"[{n}/{total}] {cfg['config']} seed={seed} "
                f"{row['train_seconds']}s val_ibs={row.get('val_ibs', float('nan')):.4f}"
            )
    return df


# ---------------------------------------------------------------------------
# Summary and figures
# ---------------------------------------------------------------------------

SUMMARY_METRICS = ("ibs", "harrell_c", "uno_c", "auc_28", "ici", "ici7", "f1_7_bias")


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    """Mean and standard deviation (ddof=1) over seeds for each configuration."""
    cols = [c for c in df.columns if any(c.endswith(f"_{m}") for m in METRIC_KEYS)]
    cols = [c for c in cols if c.startswith(("val_", "test_"))]
    cols += [c for c in ("best_epoch", "train_seconds", "n_cuts") if c in df]
    keys = [k for k in ("model", "config", "axes", "alpha", "sigma") if k in df]
    g = df.groupby(keys, sort=False, dropna=False)
    mean, sd = g[cols].mean(), g[cols].std(ddof=1)
    out = mean.add_suffix("_mean").join(sd.add_suffix("_sd"))
    out["n_seeds"] = g.size()
    return out.reset_index()


def to_markdown(summary: pd.DataFrame, df: pd.DataFrame) -> str:
    """Summary table (mean +- sd) per configuration, val then test."""
    splits = [s for s in ("val", "test") if f"{s}_ibs_mean" in summary]
    lines = [
        "# Ablations (mean and standard deviation over seeds)",
        "",
        f"Seeds per configuration: {sorted(df['seed'].unique().tolist())}. "
        "Models are trained on `train`; `val` is used for stopping and for choosing, `test` "
        "(2023 and 2024) is only reported. F1(7) bias is mean predicted F1(7) minus "
        "Aalen-Johansen on the same split. `cuts` is the mean number of effective time "
        "cuts (requested intervals collapse when quantiles repeat).",
        "",
    ]
    for s in splits:
        lines += [f"## {s}", ""]
        head = ["model", "config", "n", "cuts"] + list(SUMMARY_METRICS)
        lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for _, r in summary.iterrows():
            parts = r["config"].split("|")[1:]
            cells = [r["model"], ", ".join(parts)]
            cells.append(str(int(r["n_seeds"])))
            cuts = r.get("n_cuts_mean", np.nan)
            cells.append(f"{cuts:.1f}" if np.isfinite(cuts) else "-")
            for m in SUMMARY_METRICS:
                mu, sd = r[f"{s}_{m}_mean"], r[f"{s}_{m}_sd"]
                cells.append(f"{mu:.4f} +- {sd:.4f}" if np.isfinite(sd) else f"{mu:.4f}")
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


def make_figures(summary: pd.DataFrame, fig_dir: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir.mkdir(parents=True, exist_ok=True)
    splits = [s for s in ("val", "test") if f"{s}_ibs_mean" in summary]
    paths = []
    s = summary.copy()
    s["_axes"] = s["axes"].str.split(";")

    def axis_rows(axis: str, model: str) -> pd.DataFrame:
        rows = []
        for _, r in s[s["model"] == model].iterrows():
            for a in r["_axes"]:
                name, val = a.split(":")
                if name == axis:
                    rows.append({**r.to_dict(), "x": float(val)})
        return pd.DataFrame(rows)

    panels = {
        "depth": [("deepsurv", "depth"), ("loghaz", "depth")],
        "intervals": [("loghaz", "intervals"), ("deephit", "intervals")],
    }
    metrics = (("ibs", "IBS (lower is better)"), ("harrell_c", "Harrell C"))
    n_seeds = int(summary["n_seeds"].max())
    sub = f"mean +- sd over {n_seeds} seeds"

    def eff_cuts(model: str, k: float) -> float:
        d = axis_rows("intervals", model)
        if d.empty:
            return float("nan")
        d = d[d["x"] == k]
        return float(d["n_cuts_mean"].iloc[0]) if len(d) else float("nan")

    for axis, items in panels.items():
        fig, axes = plt.subplots(
            len(metrics), len(splits), figsize=(4.5 * len(splits), 6.8), sharey="row"
        )
        axes = np.atleast_2d(axes).reshape(len(metrics), len(splits))
        for i, (m, label) in enumerate(metrics):
            for j, sp in enumerate(splits):
                ax = axes[i, j]
                for model, ax_name in items:
                    d = axis_rows(ax_name, model)
                    if d.empty:
                        continue
                    d = d.sort_values("x")
                    ax.errorbar(
                        d["x"],
                        d[f"{sp}_{m}_mean"],
                        d[f"{sp}_{m}_sd"].fillna(0),
                        marker="o",
                        capsize=3,
                        label=model,
                    )
                ax.set_title(f"{sp}: {label}")
                if axis == "depth":
                    ax.set_xticks(DEPTHS)
                    ax.set_xlabel("hidden layers")
                else:
                    ticks = sorted({k for k in INTERVALS})
                    ax.set_xticks(ticks)
                    ax.set_xticklabels(
                        [
                            f"{k}\n({eff_cuts('loghaz', k):.1f}/{eff_cuts('deephit', k):.1f})"
                            for k in ticks
                        ],
                        fontsize=8,
                    )
                    ax.set_xlabel(
                        "requested intervals (effective cuts: loghaz/deephit)", fontsize=8
                    )
                ax.legend()
        fig.suptitle(sub)
        fig.tight_layout()
        p = fig_dir / f"ablation_{axis}.png"
        fig.savefig(p, dpi=130)
        plt.close(fig)
        paths.append(p)

    # ranking: alpha on x, one line per sigma (alpha = 1 has no sigma, drawn in both lines)
    rk = axis_rows("ranking", "deephit")
    if not rk.empty:
        fig, axes = plt.subplots(
            len(metrics), len(splits), figsize=(4.5 * len(splits), 6.8), sharey="row"
        )
        axes = np.atleast_2d(axes).reshape(len(metrics), len(splits))
        for i, (m, label) in enumerate(metrics):
            for j, sp in enumerate(splits):
                ax = axes[i, j]
                one = rk[rk["alpha"] >= 1.0]
                for sg in sorted(rk["sigma"].unique()):
                    d = rk[(rk["sigma"] == sg) & (rk["alpha"] < 1.0)]
                    d = pd.concat([d, one]).sort_values("x")
                    ax.errorbar(
                        d["x"],
                        d[f"{sp}_{m}_mean"],
                        d[f"{sp}_{m}_sd"].fillna(0),
                        marker="o",
                        capsize=3,
                        label=f"sigma={sg:g}",
                    )
                ax.set_title(f"{sp}: {label}")
                ax.set_xlabel("alpha (1 = no ranking term)")
                ax.legend()
        fig.suptitle(sub)
        fig.tight_layout()
        p = fig_dir / "ablation_ranking.png"
        fig.savefig(p, dpi=130)
        plt.close(fig)
        paths.append(p)

        # bias of the early F1 against alpha
        fig, axes = plt.subplots(1, len(splits), figsize=(4.5 * len(splits), 3.8), sharey=True)
        axes = np.atleast_1d(axes)
        for sp, ax in zip(splits, axes, strict=True):
            one = rk[rk["alpha"] >= 1.0]
            for sg in sorted(rk["sigma"].unique()):
                d = pd.concat([rk[(rk["sigma"] == sg) & (rk["alpha"] < 1.0)], one])
                d = d.sort_values("x")
                ax.errorbar(
                    d["x"],
                    d[f"{sp}_f1_7_bias_mean"],
                    d[f"{sp}_f1_7_bias_sd"].fillna(0),
                    marker="o",
                    capsize=3,
                    label=f"sigma={sg:g}",
                )
            ax.axhline(0.0, color="grey", lw=0.8)
            ax.set_title(f"{sp}: mean F1(7) minus Aalen-Johansen")
            ax.set_xlabel("alpha (1 = no ranking term)")
            ax.legend()
        fig.suptitle(sub)
        fig.tight_layout()
        p = fig_dir / "ablation_ranking_bias7.png"
        fig.savefig(p, dpi=130)
        plt.close(fig)
        paths.append(p)
    return paths


def write_outputs(out_dir: Path, fig_dir: Path) -> None:
    df = pd.read_csv(out_dir / "ablations.csv")
    summary = summarize(df)
    summary.to_csv(out_dir / "ablations_summary.csv", index=False)
    (out_dir / "ablations_summary.md").write_text(to_markdown(summary, df) + "\n")
    make_figures(summary, fig_dir)


# ---------------------------------------------------------------------------
# Data and CLI
# ---------------------------------------------------------------------------


def load_data(
    splits: tuple[str, ...],
    splits_dir: Path | None = None,
    pipeline: Path | None = None,
    limits: dict | None = None,
) -> dict:
    from sobrevida.data.splits import load_split

    data = {}
    for name in ("train", "val", *[s for s in splits if s not in ("train", "val")]):
        X, t, e, _ = load_split(name, splits_dir, pipeline)
        n = (limits or {}).get(name)
        if n is not None and n < len(X):
            idx = np.sort(np.random.default_rng(config.SEED).choice(len(X), n, replace=False))
            X, t, e = X[idx], t[idx], e[idx]
        data[name] = (X, t, e)
    return data


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--quick", action="store_true", help="1 seed, 2 values per axis, 5k rows")
    ap.add_argument("--splits", default="val,test", help="comma list from {val,test}")
    ap.add_argument("--seeds", default=",".join(map(str, SEEDS)))
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("--fig-dir", type=Path, default=None)
    ap.add_argument("--splits-dir", type=Path, default=None)
    ap.add_argument("--pipeline", type=Path, default=None)
    ap.add_argument("--no-lock", action="store_true")
    args = ap.parse_args(argv)

    splits = tuple(s.strip() for s in args.splits.split(",") if s.strip())
    seeds = tuple(int(s) for s in args.seeds.split(","))
    fit_kw: dict = {}
    limits = None
    tmp = None
    if args.quick:
        seeds = seeds[:1]
        limits = {"train": 5000, "val": 2000, "test": 2000}
        fit_kw = {"epochs": 3}
        if args.out_dir is None:
            tmp = tempfile.TemporaryDirectory()
            args.out_dir = Path(tmp.name) / "tables"
            args.fig_dir = Path(tmp.name) / "figures"
    out_dir = args.out_dir or config.TABLES
    fig_dir = args.fig_dir or config.FIGURES
    torch_threads = os.environ.get("SOBREVIDA_TORCH_THREADS", str(config.TORCH_THREADS))
    print(f"threads={torch_threads} splits={splits} seeds={seeds} out={out_dir}", flush=True)
    data = load_data(splits, args.splits_dir, args.pipeline, limits)
    run_all(
        data,
        out_dir / "ablations.csv",
        seeds=seeds,
        splits=splits,
        quick=args.quick,
        use_lock=not (args.quick or args.no_lock),
        fit_kw=fit_kw,
    )
    write_outputs(out_dir, fig_dir)
    print(f"wrote {out_dir / 'ablations_summary.md'}", flush=True)
    if tmp is not None:
        tmp.cleanup()


if __name__ == "__main__":
    main()
