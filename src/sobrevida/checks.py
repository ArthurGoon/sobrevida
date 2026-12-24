"""Three questions a sceptical reader would ask about the main comparison.

Usage: python -m sobrevida.checks [--stage penalty|period|sample|all]

* ``penalty``: is Fine-Gray held back by a penalty that was never tuned? It is fitted again with
  weaker and stronger penalties and scored on ``val`` and ``test``.
* ``period``: how much of the fall in C between 2020-2021 and 2023-2024 belongs to the model? A
  Fine-Gray trained on the test years themselves, always predicting municipalities it did not see,
  shows how well those patients can be ranked at all. What this model also loses is due to the
  patients (older, more alike), and only the rest is due to the age of the training data.
* ``sample``: do the differences to Fine-Gray depend on the 100,000 admissions drawn for training?
  The networks, Cox and Fine-Gray are trained again on ten new draws of the same size from the same
  years, each draw with its own network seed. The ten seeds of ``sobrevida.robustness`` share one
  draw, so they cannot show this source of variation.

Outputs in ``results/tables``: ``check_penalty.csv``, ``check_period.csv``,
``check_period_deciles.csv`` (predicted and observed 28-day risk by tenth of the patients, for the
fits of the ``period`` stage), ``check_samples.csv`` (one row per draw and model) and
``samples_vs_finegray.csv`` (mean difference over the draws, with an interval that adds the
variation between draws to the sampling of test municipalities). Nothing here is used to choose a
model.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.evaluate import eval_kwargs, grid
from sobrevida.metrics import calibration_deciles, evaluate_all, uno_c
from sobrevida.models.classical import CoxCauseSpecific, FineGray
from sobrevida.robustness import (
    CLUSTER_DIFF_CSV,
    NETS,
    REFERENCE,
    _append,
    _has,
    _network,
    _read,
    cluster_indices,
    combine,
    municipality,
)

PENALTIES = (0.0001, 0.001, 0.01, 0.05)
N_FOLDS = 5
N_BOOT = 200
SAMPLES = tuple(range(10))
KEYS = ("uno_c", "ibs", "brier_7", "auc_7", "auc_28", "ici")
PENALTY_CSV = config.TABLES / "check_penalty.csv"
PERIOD_CSV = config.TABLES / "check_period.csv"
PERIOD_DECILES_CSV = config.TABLES / "check_period_deciles.csv"
FITS = (
    "trained 2020-2021, validation 2020-2021",
    "trained 2020-2021, test 2023-2024",
    "trained 2023-2024, other municipalities 2023-2024",
)
SAMPLES_CSV = config.TABLES / "check_samples.csv"
SAMPLES_DIFF_CSV = config.TABLES / "samples_vs_finegray.csv"
CLASSICAL = {REFERENCE: FineGray, "coxcs": CoxCauseSpecific}


def _score(model, x, t, e) -> dict[str, float]:
    out = evaluate_all(t, e, model.predict_cif(x, grid()), **eval_kwargs())
    return {k: out[k] for k in KEYS}


def group_folds(codes: np.ndarray, n_folds: int, seed: int) -> np.ndarray:
    """Fold of each row, with whole groups in one fold and folds of similar size."""
    codes = np.asarray(codes)
    sizes = np.bincount(codes)
    order = np.random.default_rng(seed).permutation(len(sizes))
    order = order[np.argsort(-sizes[order], kind="stable")]
    load = np.zeros(n_folds)
    fold_of = np.empty(len(sizes), dtype=int)
    for g in order:  # largest group first, always into the emptiest fold
        k = int(np.argmin(load))
        fold_of[g] = k
        load[k] += sizes[g]
    return fold_of[codes]


def stage_penalty() -> None:
    from sobrevida.data.splits import load_split

    data = {s: load_split(s)[:3] for s in ("train", "val", "test")}
    rows = []
    for p in PENALTIES:
        model = FineGray(penalizer=p).fit(*data["train"])
        row = {"penalizer": p}
        for split in ("val", "test"):
            row |= {f"{split}_{k}": v for k, v in _score(model, *data[split]).items()}
        rows.append(row)
        print(row, flush=True)
    pd.DataFrame(rows).to_csv(PENALTY_CSV, index=False)


def recent_predictions(x, t, e, codes, rng) -> np.ndarray:
    """Fine-Gray trained on the test years, always predicting municipalities it did not see."""
    fold = group_folds(codes, N_FOLDS, config.SEED)
    cif = np.empty((len(t), len(grid())))
    for k in range(N_FOLDS):
        fit = np.flatnonzero(fold != k)
        fit = np.sort(rng.choice(fit, min(config.N_TRAIN, len(fit)), replace=False))
        model = FineGray().fit(x[fit], t[fit], e[fit])
        cif[fold == k] = model.predict_cif(x[fold == k], grid())
        print(f"period fold {k + 1}/{N_FOLDS}", flush=True)
    return cif


def stage_period(n_boot: int = N_BOOT) -> None:
    from sobrevida.data.splits import load_split

    xv, tv, ev, _ = load_split("val")
    x, t, e, meta = load_split("test")
    codes = pd.factorize(municipality(meta["row_id"].to_numpy()))[0]
    old = FineGray().fit(*load_split("train")[:3])
    cif_val = old.predict_cif(xv, grid())
    cif_old = old.predict_cif(x, grid())
    rng = np.random.default_rng(config.SEED + 5)
    cif_new = recent_predictions(x, t, e, codes, rng)

    j = int(np.flatnonzero(grid() == config.CALIB_TIME)[0])
    fits = list(zip(FITS, ((tv, ev, cif_val), (t, e, cif_old), (t, e, cif_new)), strict=True))
    deciles = [
        calibration_deciles(ti, ei, cif[:, j], config.CALIB_TIME).assign(fit=name)
        for name, (ti, ei, cif) in fits
    ]
    pd.concat(deciles)[["fit", "bin", "n", "mean_pred", "obs"]].to_csv(
        PERIOD_DECILES_CSV, index=False
    )
    if not n_boot:
        return

    diffs = np.empty(n_boot)
    for b in range(n_boot):
        i = cluster_indices(codes, rng)
        diffs[b] = uno_c(t[i], e[i], cif_new[i, j], 59.0, tau=config.TAU) - uno_c(
            t[i], e[i], cif_old[i, j], 59.0, tau=config.TAU
        )
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    rows = []
    for name, (ti, ei, cif) in fits:
        m = evaluate_all(ti, ei, cif, **eval_kwargs())
        rows.append({"fit": name, **{k: m[k] for k in KEYS}})
    out = pd.DataFrame(rows)
    # the fall in C split in two parts that add up to the total
    c = out["uno_c"].to_numpy()
    out["uno_c_change_total"] = c[1] - c[0]
    out["uno_c_change_patients"] = c[2] - c[0]
    out["uno_c_change_model"] = c[1] - c[2]
    out["uno_c_change_model_lo"], out["uno_c_change_model_hi"] = -hi, -lo
    out.to_csv(PERIOD_CSV, index=False)
    print(out.to_string(), flush=True)


def stage_sample() -> None:
    import duckdb

    from sobrevida.data.features import FeaturePipeline
    from sobrevida.data.splits import _ids, _load_rows, load_split, stratified_pick

    xv, tv, ev, meta_v = load_split("val")
    x, t, e, _ = load_split("test")
    taken = np.concatenate([meta_v["row_id"], load_split("train")[3]["row_id"]])
    pipe = FeaturePipeline.load(config.PIPELINE_PATH)
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{config.DUCKDB_MEMORY_LIMIT}'")
    con.execute(f"SET threads = {config.DUCKDB_THREADS}")
    pool = _ids(con, config.COHORT_PATH, config.TRAIN_YEARS)
    pool = pool[~pool["row_id"].isin(taken)]
    strata = (pool["year"].astype(int) * 10 + pool["event"].astype(int)).to_numpy()
    for s in SAMPLES:
        done = _read(SAMPLES_CSV)
        todo = [m for m in (*CLASSICAL, *NETS) if not _has(done, sample=s, model=m)]
        if not todo:
            continue
        pick = stratified_pick(strata, config.N_TRAIN, np.random.default_rng(1000 + s))
        df = _load_rows(con, config.COHORT_PATH, pool["row_id"].to_numpy()[pick])
        xs = pipe.transform(df).to_numpy(dtype=np.float32)
        ts, es = df["time"].to_numpy(dtype=float), df["event"].to_numpy(dtype=np.int64)
        for name in todo:
            model = CLASSICAL[name]() if name in CLASSICAL else _network(name, s)
            model.fit(xs, ts, es, xv, tv, ev)
            row = {"sample": s, "model": name, **_score(model, x, t, e)}
            _append(SAMPLES_CSV, row)
            print(row, flush=True)
    con.close()
    samples_summary(_read(SAMPLES_CSV), _read(CLUSTER_DIFF_CSV)).to_csv(
        SAMPLES_DIFF_CSV, index=False
    )


def samples_summary(runs: pd.DataFrame, cluster: pd.DataFrame) -> pd.DataFrame:
    """Mean difference to Fine-Gray over the draws, paired by draw, for each model and metric."""
    se = cluster.set_index(["model", "metric"])["se"]
    ref = runs[runs["model"] == REFERENCE].set_index("sample")
    rows = []
    for name in ("coxcs", *NETS):
        sub = runs[runs["model"] == name].set_index("sample")
        for k in KEYS:
            diff = (sub[k] - ref[k]).dropna()
            stats = combine(diff.to_numpy(), float(se[(name, k)]))
            stats = {a.replace("seeds", "samples"): v for a, v in stats.items()}
            stats["sd_sample"] = stats.pop("sd_seed")
            rows.append({"model": name, "metric": k, "mean": float(sub[k].mean()), **stats})
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    stages = {"penalty": stage_penalty, "period": stage_period, "sample": stage_sample}
    parser.add_argument("--stage", default="all", choices=["all", *stages])
    args = parser.parse_args()
    for name, fn in stages.items():
        if args.stage in ("all", name):
            print(f"stage {name}", flush=True)
            fn()


if __name__ == "__main__":
    main()
