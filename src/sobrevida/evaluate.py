"""Evaluation on the 2023 and 2024 test split (never used to choose anything) and on val.

One training per network (seed 2026) and intervals over patients; `sobrevida.robustness` adds the
variation between training seeds and the clustering of patients by municipality.

Usage: python -m sobrevida.evaluate [--stage predict|main|all] [--n-boot 200]

Stages (each can run alone, so a heavy lock can be taken per stage):

* ``predict``: CIF of death on ``config.GRID`` for every model on ``val`` and ``test``, in
  batches, cached as float32 in ``data/processed/predictions/`` (outside git, row order of the
  split files).
* ``main``: tables, paired differences and figures.

The bootstrap resamples rows once per replicate and evaluates every model on the same rows,
so intervals of paired differences use exactly the same replicates as the marginal intervals.
Patient identifiers (``nu_notific``, ``row_id``) are never written to ``results/``.
"""

from __future__ import annotations

import argparse
import time as clock
from pathlib import Path

import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.metrics import (
    _summarize,
    aalen_johansen,
    calibration_deciles,
    evaluate_all,
    ici,
)
from sobrevida.models import registry
from sobrevida.models.base import SurvivalModel

PRED_DIR = config.DATA_PROCESSED / "predictions"
BATCH = 20_000
TAU_TRUNC = 59.0
MODEL_ORDER = ("null", "coxcs", "finegray", "rsf", "deepsurv", "deephit", "loghaz")
SUMMARY_KEYS = (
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
)
# columns of the markdown tables (the CSV keeps every SUMMARY_KEYS column)
MD_KEYS = ("harrell_c", "uno_c", "ibs", "auc_7", "auc_14", "auc_28", "ici")
HARRELL_UNO_NOTE = (
    "Harrell C and Uno C agree to three decimals because all censoring is administrative "
    "at 60 days: the censoring survival G is 1 before 60, so the Uno weights are 1, and the "
    "two only differ in deaths at day 59 or later, which the Uno truncation excludes."
)
ONE_SEED_NOTE = (
    "Networks: the saved models (seed 2026), the ones behind the app, the calibration curves, the "
    "conformal bound and SHAP. The comparison between models uses ten seeds per network: see "
    "`model_comparison.csv` and `network_vs_finegray.csv`."
)
NICE = {
    "harrell_c": "Harrell C",
    "uno_c": "Uno C",
    "ibs": "IBS",
    "brier_7": "Brier 7d",
    "brier_14": "Brier 14d",
    "brier_28": "Brier 28d",
    "auc_7": "AUC 7d",
    "auc_14": "AUC 14d",
    "auc_28": "AUC 28d",
    "ici": "ICI 28d",
}


def grid() -> np.ndarray:
    return np.asarray(config.GRID, dtype=float)


def eval_kwargs() -> dict:
    return {
        "times_grid": grid(),
        "eval_times": config.EVAL_TIMES,
        "calib_time": config.CALIB_TIME,
        "tau": config.TAU,
        "tau_trunc": TAU_TRUNC,
    }


# ---------------------------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------------------------
class NullModel(SurvivalModel):
    """Aalen-Johansen of the training data: the same CIF for every patient."""

    name = "null"

    def fit(self, X, time, event, X_val=None, time_val=None, event_val=None):
        self.times_ = np.unique(np.concatenate([np.asarray(config.GRID), np.asarray(time)]))
        self.cif_ = aalen_johansen(time, event, self.times_)
        return self

    def predict_cif(self, X, times):
        idx = np.searchsorted(self.times_, np.asarray(times, dtype=float), side="right") - 1
        row = np.where(idx >= 0, self.cif_[np.clip(idx, 0, None)], 0.0)
        return np.tile(row, (len(X), 1))

    def save(self, path):
        import joblib

        joblib.dump(self, path)

    @classmethod
    def load(cls, path):
        import joblib

        return joblib.load(path)


def predict_batched(model: SurvivalModel, X: np.ndarray, times: np.ndarray) -> np.ndarray:
    out = np.empty((len(X), len(times)), dtype=np.float32)
    for lo in range(0, len(X), BATCH):
        out[lo : lo + BATCH] = model.predict_cif(X[lo : lo + BATCH], times)
    return out


def load_trained(name: str) -> SurvivalModel:
    return registry.get_class(name).load(config.MODELS_DIR / registry.model_path(name))


def _pred_path(split: str, name: str) -> Path:
    return PRED_DIR / f"{split}__{name}.npy"


def get_predictions(split: str, name: str, X=None, model=None, refresh=False) -> np.ndarray:
    """Cached CIF matrix of ``name`` on ``split`` (float32)."""
    path = _pred_path(split, name)
    if path.exists() and not refresh:
        return np.load(path)
    if X is None:
        from sobrevida.data.splits import load_split

        X = load_split(split)[0]
    if model is None:
        model = load_train_null() if name == "null" else load_trained(name)
    cif = predict_batched(model, X, grid())
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    np.save(path, cif)
    return cif


def load_train_null() -> NullModel:
    from sobrevida.data.splits import load_split

    _, t, e, _ = load_split("train")
    return NullModel().fit(None, t, e)


# ---------------------------------------------------------------------------------------------
# Bootstrap over several models at once
# ---------------------------------------------------------------------------------------------
def bootstrap_models(
    time: np.ndarray,
    event: np.ndarray,
    cifs: dict[str, np.ndarray],
    n_boot: int,
    seed: int,
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, np.ndarray]]]:
    """Point estimates and bootstrap replicates of ``evaluate_all`` for every model.

    All models are evaluated on the same resampled rows of each replicate.
    """
    kw = eval_kwargs()
    est = {m: evaluate_all(time, event, c, **kw) for m, c in cifs.items()}
    keys = list(next(iter(est.values())))
    reps = {m: {k: np.full(n_boot, np.nan) for k in keys} for m in cifs}
    rng = np.random.default_rng(seed)
    n = len(time)
    start = clock.perf_counter()
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        t_b, e_b = time[idx], event[idx]
        for m, c in cifs.items():
            try:
                out = evaluate_all(t_b, e_b, c[idx], **kw)
            except ValueError:  # degenerate resample: leave NaN
                continue
            for k in keys:
                reps[m][k][b] = out[k]
        if (b + 1) % 20 == 0:
            print(f"  bootstrap {b + 1}/{n_boot} ({clock.perf_counter() - start:.0f}s)", flush=True)
    return est, reps


def ci_table(est, reps, split: str, label: dict[str, str] | None = None) -> pd.DataFrame:
    rows = []
    for m in est:
        row = {"model": m, "split": split}
        summ = _summarize(est[m], reps[m], True, f"{split}/{m}")
        for k, (v, lo, hi) in summ.items():
            row[k], row[f"{k}_lo"], row[f"{k}_hi"] = v, lo, hi
        rows.append(row)
    return pd.DataFrame(rows)


def diff_table(est, reps, pairs: list[tuple[str, str]], split: str) -> pd.DataFrame:
    """Paired differences A - B for every metric from the shared replicates."""
    rows = []
    for a, b in pairs:
        d_est = {k: est[a][k] - est[b][k] for k in est[a]}
        d_reps = {k: reps[a][k] - reps[b][k] for k in est[a]}
        summ = _summarize(d_est, d_reps, True, f"{a}-{b}")
        for k, (v, lo, hi) in summ.items():
            rows.append(
                {
                    "split": split,
                    "model_a": a,
                    "model_b": b,
                    "metric": k,
                    "diff": v,
                    "lo": lo,
                    "hi": hi,
                    "excludes_zero": bool(lo > 0 or hi < 0),
                }
            )
    return pd.DataFrame(rows)


def stratified_subsample(year, event, n: int, seed: int = config.SEED) -> np.ndarray:
    """Fixed subsample of ``n`` rows stratified by year x event (sorted indices)."""
    from sobrevida.data.splits import stratified_pick

    strata = pd.factorize(pd.Series(year).astype(str) + "_" + pd.Series(event).astype(str))[0]
    return np.sort(stratified_pick(strata, n, np.random.default_rng(seed)))


# ---------------------------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------------------------
def fmt(v, lo, hi) -> str:
    return f"{v:.3f} [{lo:.3f}, {hi:.3f}]"


def to_markdown(df: pd.DataFrame, note: str = "") -> str:
    cols = ["Model", *[NICE[k] for k in MD_KEYS]]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, r in df.iterrows():
        cells = [registry.DISPLAY_NAMES.get(r["model"], r["model"])]
        cells += [fmt(r[k], r[f"{k}_lo"], r[f"{k}_hi"]) for k in MD_KEYS]
        lines.append("| " + " | ".join(cells) + " |")
    text = "\n".join(lines) + "\n"
    return text + (f"\n{note}\n" if note else "")


def best_by_uno(val_table: pd.DataFrame, candidates) -> str:
    sub = val_table[val_table["model"].isin(candidates)]
    return str(sub.sort_values("uno_c", ascending=False).iloc[0]["model"])


def subgroup_table(time, event, cifs, meta: pd.DataFrame) -> pd.DataFrame:
    kw = eval_kwargs()
    rows = []
    for var in ("year", "age_band", "region"):
        for level in sorted(meta[var].astype(str).unique()):
            mask = (meta[var].astype(str) == level).to_numpy()
            for m, c in cifs.items():
                row = {
                    "variable": var,
                    "level": level,
                    "model": m,
                    "n": int(mask.sum()),
                    "n_death": int((event[mask] == 1).sum()),
                }
                try:
                    out = evaluate_all(time[mask], event[mask], c[mask], **kw)
                    row.update({k: out[k] for k in ("harrell_c", "ibs", "ici")})
                except ValueError:
                    row.update({"harrell_c": np.nan, "ibs": np.nan, "ici": np.nan})
                rows.append(row)
    return pd.DataFrame(rows)


def calibration_table(time, event, cifs) -> pd.DataFrame:
    out = []
    for m, c in cifs.items():
        j = int(np.argmin(np.abs(grid() - config.CALIB_TIME)))
        df = calibration_deciles(time, event, c[:, j].astype(float), config.CALIB_TIME)
        df.insert(0, "model", m)
        df["ici"] = ici(df)
        out.append(df)
    return pd.concat(out, ignore_index=True)


# ---------------------------------------------------------------------------------------------
# Stages
# ---------------------------------------------------------------------------------------------
def stage_predict() -> None:
    from sobrevida.data.splits import load_split

    for split in ("val", "test"):
        X = load_split(split)[0]
        for name in MODEL_ORDER:
            t0 = clock.perf_counter()
            get_predictions(split, name, X=X)
            print(f"predict {split} {name}: {clock.perf_counter() - t0:.0f}s", flush=True)


def _cifs(split: str, names=MODEL_ORDER) -> dict[str, np.ndarray]:
    return {n: get_predictions(split, n) for n in names}


def stage_main(n_boot: int, subsample: int | None) -> dict:
    from sobrevida.data.splits import load_split

    config.TABLES.mkdir(parents=True, exist_ok=True)
    _, tv, ev, _ = load_split("val")
    _, tt, et, meta = load_split("test")
    meta = meta[["year", "age", "region", "age_band"]]
    cifs_val, cifs_test = _cifs("val"), _cifs("test")

    print("val bootstrap", flush=True)
    est_v, reps_v = bootstrap_models(tv, ev, cifs_val, n_boot, config.SEED)
    val_table = ci_table(est_v, reps_v, "val")
    best_classical = best_by_uno(val_table, registry.CLASSICAL)
    best_net = best_by_uno(val_table, registry.NEURAL)
    print("best classical", best_classical, "best net", best_net, flush=True)

    idx = None
    if subsample:
        idx = stratified_subsample(meta["year"].to_numpy(), et, subsample)
    t_b = tt if idx is None else tt[idx]
    e_b = et if idx is None else et[idx]
    c_b = cifs_test if idx is None else {m: c[idx] for m, c in cifs_test.items()}
    print("test bootstrap", flush=True)
    est_t, reps_t = bootstrap_models(t_b, e_b, c_b, n_boot, config.SEED + 1)
    test_table = ci_table(est_t, reps_t, "test")
    if idx is not None:  # point estimates always on the full test set
        full = {m: evaluate_all(tt, et, c, **eval_kwargs()) for m, c in cifs_test.items()}
        for m, o in full.items():
            for k in SUMMARY_KEYS:
                test_table.loc[test_table["model"] == m, k] = o[k]
    sample_note = (
        f"Intervals: 95% percentile bootstrap, {n_boot} resamples, "
        + (
            f"fixed stratified subsample of {subsample:,} test rows (year x outcome); "
            "point estimates use the full test set."
            if idx is not None
            else f"on the full test set ({len(tt):,} admissions)."
        )
        + (" " + HARRELL_UNO_NOTE + " " + ONE_SEED_NOTE)
    )

    pairs = []
    for net in registry.NEURAL:
        for base in sorted({"finegray", best_classical}):
            pairs.append((net, base))
    paired = diff_table(est_t, reps_t, pairs, "test")
    paired["best_classical_by_val_uno"] = best_classical
    paired.to_csv(config.TABLES / "paired_differences.csv", index=False)

    def order(df):
        df = df.copy()
        df["_o"] = df["model"].map({m: i for i, m in enumerate(MODEL_ORDER)})
        return df.sort_values("_o").drop(columns="_o")

    test_table, val_table = order(test_table), order(val_table)
    out_cols = ["model", "split"] + [c for k in SUMMARY_KEYS for c in (k, f"{k}_lo", f"{k}_hi")]
    test_table[out_cols].to_csv(config.TABLES / "main_results.csv", index=False)
    (config.TABLES / "main_results.md").write_text(to_markdown(test_table, sample_note))
    val_note = (
        f"Validation 2020 and 2021 (in distribution). Intervals: 95% percentile bootstrap, "
        f"{n_boot} resamples of the {len(tv):,} validation rows. The validation set was used for "
        "tuning and early stopping of every model and to choose the DeepHit configuration by IBS, "
        "so the DeepHit validation numbers are slightly optimistic. The best network and the "
        "best classical model were chosen by validation Uno C, but the differences within each "
        "group are far smaller than the interval widths, so the choice is within the noise."
    )
    val_table[out_cols].to_csv(config.TABLES / "in_distribution.csv", index=False)
    (config.TABLES / "in_distribution.md").write_text(to_markdown(val_table, val_note))

    # drop from validation to test, per model
    gap = []
    for m in MODEL_ORDER:
        v = val_table[val_table["model"] == m].iloc[0]
        t = test_table[test_table["model"] == m].iloc[0]
        row = {"model": m}
        for k in ("harrell_c", "uno_c", "ibs", "auc_28", "ici"):
            row[f"{k}_val"], row[f"{k}_test"] = v[k], t[k]
            row[f"{k}_test_minus_val"] = t[k] - v[k]
        gap.append(row)
    pd.DataFrame(gap).to_csv(config.TABLES / "val_to_test_gap.csv", index=False)

    sub = subgroup_table(tt, et, cifs_test, meta)
    sub.to_csv(config.TABLES / "by_subgroup.csv", index=False)
    cal = calibration_table(tt, et, cifs_test)
    cal.to_csv(config.TABLES / "calibration_deciles.csv", index=False)

    from sobrevida import plots

    _, ttr, etr, _ = load_split("train")
    plots.make_all(test_table, val_table, cal, cifs_test, tt, et, ttr, etr, grid())
    return {"best_classical": best_classical, "best_net": best_net, "val": val_table}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", default="all", choices=["all", "predict", "main"])
    parser.add_argument("--n-boot", type=int, default=200)
    parser.add_argument("--subsample", type=int, default=0, help="test rows for the bootstrap")
    args = parser.parse_args()
    t0 = clock.perf_counter()
    if args.stage in ("all", "predict"):
        stage_predict()
    if args.stage in ("all", "main"):
        stage_main(args.n_boot, args.subsample or None)
    print(f"done in {clock.perf_counter() - t0:.0f}s")


if __name__ == "__main__":
    main()
