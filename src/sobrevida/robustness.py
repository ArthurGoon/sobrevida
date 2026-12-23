"""Do the conclusions survive a change of training seed and the clustering of patients?

Usage: python -m sobrevida.robustness [--stage seeds|cluster|sensitivity|summary|all]
       [--variant no_vaccine|no_nosocomial]

The main table (``sobrevida.evaluate``) has one training per network and an interval that
resamples patients as if they were independent. This module adds what that table cannot show:

* ``seeds``: the three networks retrained with seeds 0 to 9, at the hyperparameters already chosen
  on validation (``ablations.BASE``), evaluated on ``val`` and ``test``. No seed is selected.
* ``cluster``: bootstrap of the test set that resamples whole municipalities of admission instead
  of patients, for every model and for the paired differences against Fine-Gray.
* ``sensitivity``: Fine-Gray and DeepHit (seeds 0 to 9) without the vaccine fields, and without the
  nosocomial field, which may be filled in after admission. The complete-model runs are those of
  ``seeds``. ``--variant`` limits the stage to one variant, so two can run side by side.
* ``summary``: difference between each network and Fine-Gray averaged over seeds. The interval adds
  the two sources of variance, ``sd_seed^2 / n_seeds + se_cluster^2``, with ``se_cluster`` the
  standard deviation of the paired cluster bootstrap replicates.

Seeds and sensitivity runs are resumable: finished units are read back from the CSV.
Municipality codes are used in memory only and never written to ``results/``.
"""

from __future__ import annotations

import argparse
import fcntl
import time as clock
from pathlib import Path

import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.ablations import BASE, MODEL_CLASSES, eval_split
from sobrevida.metrics import evaluate_all

SEEDS = tuple(range(10))
NETS = ("deepsurv", "deephit", "loghaz")
REFERENCE = "finegray"
KEYS = ("uno_c", "ibs", "brier_7", "brier_14", "auc_7", "auc_28", "ici")
DROPS = {
    "no_vaccine": ("VACINA_COV_yes", "n_doses_z", "VACINA_yes", "VACINA_unk"),
    "no_nosocomial": ("NOSOCOMIAL_yes", "NOSOCOMIAL_unk"),
}
SEEDS_CSV = config.TABLES / "seed_runs.csv"
SENS_CSV = config.TABLES / "sensitivity_runs.csv"
CLUSTER_CSV = config.TABLES / "cluster_bootstrap.csv"
CLUSTER_DIFF_CSV = config.TABLES / "cluster_differences.csv"
SUMMARY_CSV = config.TABLES / "network_vs_finegray.csv"
SENS_SUMMARY_CSV = config.TABLES / "sensitivity_summary.csv"
SENS_DIFF_CSV = config.TABLES / "sensitivity_vs_finegray.csv"
MODELS_CSV = config.TABLES / "model_comparison.csv"


# ---------------------------------------------------------------------------------------------
# Training runs
# ---------------------------------------------------------------------------------------------
def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    with open(config.DATA_PROCESSED / f".{path.stem}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = _read(path)
        pd.DataFrame([*old.to_dict("records"), row]).to_csv(path, index=False)


def _has(df: pd.DataFrame, **key) -> bool:
    if df.empty:
        return False
    mask = np.ones(len(df), dtype=bool)
    for k, v in key.items():
        mask &= (df[k] == v).to_numpy()
    return bool(mask.any())


def keep_columns(names: list[str], drop: tuple[str, ...]) -> np.ndarray:
    """Positions of the columns that stay after dropping ``drop``."""
    missing = [c for c in drop if c not in names]
    if missing:
        raise ValueError(f"columns not in the feature list: {missing}")
    return np.array([i for i, n in enumerate(names) if n not in drop], dtype=int)


def _network(name: str, seed: int):
    return MODEL_CLASSES[name](seed=seed, tune=False, num_durations=30, **BASE[name])


def _fit_and_score(model, keep, data) -> dict:
    start = clock.perf_counter()
    x, t, e = data["train"]
    xv, tv, ev = data["val"]
    model.fit(x[:, keep], t, e, xv[:, keep], tv, ev)
    row = {"train_seconds": round(clock.perf_counter() - start, 1)}
    for split in ("val", "test"):
        xs, ts, es = data[split]
        for k, v in eval_split(model, xs[:, keep], ts, es).items():
            row[f"{split}_{k}"] = v
    return row


def _load() -> dict:
    from sobrevida.data.splits import load_split

    return {s: load_split(s)[:3] for s in ("train", "val", "test")}


def stage_seeds() -> None:
    data = _load()
    keep = np.arange(data["train"][0].shape[1])
    for seed in SEEDS:
        for name in NETS:
            if _has(_read(SEEDS_CSV), model=name, seed=seed):
                continue
            row = {"model": name, "seed": seed, **_fit_and_score(_network(name, seed), keep, data)}
            _append(SEEDS_CSV, row)
            print(f"{name} seed={seed} uno_c={row['test_uno_c']:.4f}", flush=True)


def stage_sensitivity(only: str | None = None) -> None:
    from sobrevida.data.splits import feature_names
    from sobrevida.models.classical import FineGray

    data = _load()
    names = feature_names()
    for variant, drop in {"full": (), **DROPS}.items():
        if only not in (None, variant):
            continue
        keep = keep_columns(names, drop)
        runs = [(REFERENCE, 0)]
        if variant != "full":  # the complete DeepHit runs are in SEEDS_CSV
            runs += [("deephit", s) for s in SEEDS]
        for name, seed in runs:
            if _has(_read(SENS_CSV), variant=variant, model=name, seed=seed):
                continue
            model = FineGray(seed=seed) if name == REFERENCE else _network(name, seed)
            row = {"variant": variant, "model": name, "seed": seed}
            row.update(_fit_and_score(model, keep, data))
            _append(SENS_CSV, row)
            print(f"{variant} {name} seed={seed} uno_c={row['test_uno_c']:.4f}", flush=True)


# ---------------------------------------------------------------------------------------------
# Cluster bootstrap
# ---------------------------------------------------------------------------------------------
def municipality(row_id: np.ndarray) -> np.ndarray:
    """Municipality of admission (else of notification) of each row, from the raw files."""
    import duckdb

    from sobrevida.data.download import parquet_path

    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{config.DUCKDB_MEMORY_LIMIT}'")
    con.execute(f"SET threads = {config.DUCKDB_THREADS}")
    parts = []
    for year in config.TEST_YEARS:
        path = parquet_path(year).as_posix()
        parts.append(
            con.execute(
                f"SELECT ({year}::BIGINT * 10000000 + file_row_number)::BIGINT AS row_id, "
                "COALESCE(CAST(CO_MU_INTE AS VARCHAR), CAST(CO_MUN_NOT AS VARCHAR), 'unk') AS mun "
                f"FROM read_parquet('{path}', file_row_number = true)"
            ).df()
        )
    con.close()
    lookup = pd.concat(parts).set_index("row_id")["mun"]
    return lookup.loc[np.asarray(row_id)].to_numpy()


def cluster_indices(codes: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Row positions of a resample of whole clusters, drawn with replacement."""
    codes = np.asarray(codes)
    n_groups = int(codes.max()) + 1
    order = np.argsort(codes, kind="stable")
    sizes = np.bincount(codes, minlength=n_groups)
    starts = np.concatenate(([0], np.cumsum(sizes)[:-1]))
    drawn = rng.integers(0, n_groups, n_groups)
    return np.concatenate([order[starts[g] : starts[g] + sizes[g]] for g in drawn])


def stage_cluster(n_boot: int = 200) -> None:
    from sobrevida.data.splits import load_split
    from sobrevida.evaluate import MODEL_ORDER, eval_kwargs, get_predictions

    _, t, e, meta = load_split("test")
    codes = pd.factorize(municipality(meta["row_id"].to_numpy()))[0]
    cifs = {m: get_predictions("test", m) for m in MODEL_ORDER}
    kw = eval_kwargs()
    est = {m: evaluate_all(t, e, c, **kw) for m, c in cifs.items()}
    reps = {m: {k: np.empty(n_boot) for k in KEYS} for m in cifs}
    rng = np.random.default_rng(config.SEED + 3)
    start = clock.perf_counter()
    for b in range(n_boot):
        idx = cluster_indices(codes, rng)
        for m, c in cifs.items():
            out = evaluate_all(t[idx], e[idx], c[idx], **kw)
            for k in KEYS:
                reps[m][k][b] = out[k]
        if (b + 1) % 20 == 0:
            print(f"cluster {b + 1}/{n_boot} ({clock.perf_counter() - start:.0f}s)", flush=True)
    n_clusters = int(codes.max()) + 1
    rows, diffs = [], []
    for m in cifs:
        for k in KEYS:
            lo, hi = np.percentile(reps[m][k], [2.5, 97.5])
            rows.append(
                {"model": m, "metric": k, "value": est[m][k], "lo": lo, "hi": hi}
                | {"n_clusters": n_clusters}
            )
            if m in ("null", REFERENCE):
                continue
            d = reps[m][k] - reps[REFERENCE][k]
            lo, hi = np.percentile(d, [2.5, 97.5])
            diffs.append(
                {
                    "model": m,
                    "metric": k,
                    "diff": est[m][k] - est[REFERENCE][k],
                    "lo": lo,
                    "hi": hi,
                    "se": float(np.std(d, ddof=1)),
                    "n_clusters": n_clusters,
                }
            )
    pd.DataFrame(rows).to_csv(CLUSTER_CSV, index=False)
    pd.DataFrame(diffs).to_csv(CLUSTER_DIFF_CSV, index=False)


# ---------------------------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------------------------
def combine(diffs: np.ndarray, se_test: float) -> dict[str, float]:
    """Mean difference over seeds with an interval for seed and test sampling together."""
    diffs = np.asarray(diffs, dtype=float)
    n = len(diffs)
    sd = float(np.std(diffs, ddof=1))
    half = 1.959964 * float(np.sqrt(sd**2 / n + se_test**2))
    mean = float(diffs.mean())
    return {
        "mean_diff": mean,
        "lo": mean - half,
        "hi": mean + half,
        "sd_seed": sd,
        "min_diff": float(diffs.min()),
        "max_diff": float(diffs.max()),
        "n_seeds": n,
        "n_seeds_above": int((diffs > 0).sum()),
    }


def stage_summary() -> None:
    runs = _read(SEEDS_CSV)
    cluster = _read(CLUSTER_DIFF_CSV).set_index(["model", "metric"])
    table = pd.read_csv(CLUSTER_CSV, keep_default_na=False).set_index(["model", "metric"])
    rows, models = [], []
    for name in NETS:
        sub = runs[runs["model"] == name]
        for k in KEYS:
            ref = float(table.loc[(REFERENCE, k), "value"])
            stats = combine(sub[f"test_{k}"] - ref, float(cluster.loc[(name, k), "se"]))
            rows.append({"model": name, "metric": k, **stats})
    pd.DataFrame(rows).to_csv(SUMMARY_CSV, index=False)

    val = pd.read_csv(config.TABLES / "in_distribution.csv", keep_default_na=False)
    val = val[val["split"] == "val"].set_index("model")
    sens_full = _read(SENS_CSV).query("variant == 'full'")
    for name in ("null", "coxcs", "finegray", "rsf", *NETS):
        row: dict = {"model": name, "n_seeds": 1}
        sub = runs[runs["model"] == name]
        for k in KEYS:
            if len(sub):
                row["n_seeds"] = len(sub)
                row[k] = float(sub[f"test_{k}"].mean())
                row[f"{k}_sd_seed"] = float(sub[f"test_{k}"].std(ddof=1))
            else:
                row[k] = float(table.loc[(name, k), "value"])
                row[f"{k}_sd_seed"] = np.nan
        for k in ("uno_c", "ibs", "ici"):
            seeds_val = sub[f"val_{k}"].mean() if len(sub) else val.loc[name, k]
            row[f"val_{k}"] = float(seeds_val)
        row["val_to_test_uno_c"] = row["uno_c"] - row["val_uno_c"]
        # predicted minus observed 7-day incidence on the test set
        bias = sub if len(sub) else sens_full[sens_full["model"] == name]
        row["f1_7_bias"] = float(bias["test_f1_7_bias"].mean()) if len(bias) else np.nan
        models.append(row)
    pd.DataFrame(models).to_csv(MODELS_CSV, index=False)

    full = runs[runs["model"] == "deephit"].assign(variant="full")
    sens = _read(SENS_CSV)
    sens = pd.concat([sens[~((sens["variant"] == "full") & (sens["model"] == "deephit"))], full])
    out, diffs = [], []
    for variant in ("full", *DROPS):
        sub = sens[sens["variant"] == variant]
        for k in KEYS:
            ref = float(sub.loc[sub["model"] == REFERENCE, f"test_{k}"].iloc[0])
            net = sub.loc[sub["model"] == "deephit", f"test_{k}"]
            # test sampling error of the complete models, used as an approximation in the variants
            stats = combine(net - ref, float(cluster.loc[("deephit", k), "se"]))
            diffs.append({"variant": variant, "model": "deephit", "metric": k, **stats})
    pd.DataFrame(diffs).to_csv(SENS_DIFF_CSV, index=False)
    for variant in DROPS:
        for name in (REFERENCE, "deephit"):
            a = sens[(sens["variant"] == variant) & (sens["model"] == name)].set_index("seed")
            b = sens[(sens["variant"] == "full") & (sens["model"] == name)].set_index("seed")
            for k in KEYS:
                d = (a[f"test_{k}"] - b[f"test_{k}"]).dropna()
                out.append(
                    {
                        "variant": variant,
                        "model": name,
                        "metric": k,
                        "full": float(b[f"test_{k}"].mean()),
                        "without": float(a[f"test_{k}"].mean()),
                        "mean_change": float(d.mean()),
                        "min_change": float(d.min()),
                        "max_change": float(d.max()),
                        "n_seeds": len(d),
                    }
                )
    pd.DataFrame(out).to_csv(SENS_SUMMARY_CSV, index=False)
    path = config.TABLES / "vaccine_dates_by_outcome.csv"
    vaccine_dates_by_outcome().to_csv(path, index=False)


def vaccine_dates_by_outcome() -> pd.DataFrame:
    """Share of patients flagged as vaccinated with no dose date at all, by year and outcome."""
    import duckdb

    return duckdb.sql(
        f"""
        SELECT year, CASE event WHEN 1 THEN 'death' ELSE 'discharge' END AS outcome,
          count(*) AS n_flagged,
          100.0 * avg((n_doses + n_doses_discarded_late + n_doses_discarded_early = 0)::INTEGER)
            AS pct_without_date
        FROM read_parquet('{config.COHORT_PATH.as_posix()}')
        WHERE vacina_cov_raw = 1 AND event > 0 AND year >= 2021 GROUP BY 1, 2 ORDER BY 1, 2
        """
    ).df()


def main() -> None:
    parser = argparse.ArgumentParser()
    stages = {
        "seeds": stage_seeds,
        "sensitivity": stage_sensitivity,
        "cluster": stage_cluster,
        "summary": stage_summary,
    }
    parser.add_argument("--stage", default="all", choices=["all", *stages])
    parser.add_argument("--variant", default=None, choices=list(DROPS))
    args = parser.parse_args()
    for name, fn in stages.items():
        if args.stage in ("all", name):
            print(f"stage {name}", flush=True)
            fn(args.variant) if name == "sensitivity" else fn()


if __name__ == "__main__":
    main()
