"""Train, val, calib, test and gap2022 splits (docs/design.md, Splits).

The 2020 and 2021 pool is sampled (stratified by year x event) to 150k rows and divided into
train, val and calib. Test is the full 2023 and 2024 cohort. gap2022 is a 25k sample of 2022.
The feature pipeline is fitted on `train` only.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.data.features import FeaturePipeline

META_COLUMNS = ["time", "event", "year", "age", "region", "age_band", "nu_notific", "row_id"]


def allocate(counts: np.ndarray, n: int) -> np.ndarray:
    """Proportional allocation of n draws over strata (largest remainder), capped by counts."""
    counts = np.asarray(counts, dtype=np.int64)
    if n > counts.sum():
        raise ValueError(f"Cannot draw {n} rows from {counts.sum()}.")
    exact = counts / counts.sum() * n
    take = np.minimum(np.floor(exact).astype(np.int64), counts)
    rest = n - take.sum()
    order = np.argsort(-(exact - np.floor(exact)), kind="stable")
    for i in order:
        if rest == 0:
            break
        if take[i] < counts[i]:
            take[i] += 1
            rest -= 1
    return take


def stratified_pick(strata: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    """Positions of a stratified sample of size n without replacement (sorted)."""
    labels, inverse = np.unique(strata, return_inverse=True)
    counts = np.bincount(inverse, minlength=len(labels))
    take = allocate(counts, n)
    picked = []
    for k in range(len(labels)):
        pos = np.flatnonzero(inverse == k)
        picked.append(rng.choice(pos, size=take[k], replace=False))
    return np.sort(np.concatenate(picked))


def _ids(con, cohort: Path, years: tuple[int, ...]) -> pd.DataFrame:
    ys = ",".join(str(y) for y in years)
    return con.execute(
        f"SELECT row_id, year, event FROM read_parquet('{cohort.as_posix()}') "
        f"WHERE year IN ({ys}) ORDER BY row_id"
    ).df()


def _load_rows(con, cohort: Path, row_ids: np.ndarray | None, years=None) -> pd.DataFrame:
    if row_ids is not None:
        con.register("wanted", pd.DataFrame({"row_id": row_ids}))
        df = con.execute(
            f"SELECT c.* FROM read_parquet('{cohort.as_posix()}') c "
            "JOIN wanted USING (row_id) ORDER BY c.row_id"
        ).df()
        con.unregister("wanted")
    else:
        ys = ",".join(str(y) for y in years)
        df = con.execute(
            f"SELECT * FROM read_parquet('{cohort.as_posix()}') WHERE year IN ({ys}) "
            "ORDER BY row_id"
        ).df()
    return df


def select_row_ids(
    ids_pool: pd.DataFrame, ids_gap: pd.DataFrame, seed: int = config.SEED
) -> dict[str, np.ndarray]:
    """Row ids of train, val, calib (from the pool) and gap2022."""
    rng = np.random.default_rng(seed)
    n_pool = config.N_TRAIN + config.N_VAL + config.N_CALIB
    strata = (ids_pool["year"].astype(int) * 10 + ids_pool["event"].astype(int)).to_numpy()
    rid = ids_pool["row_id"].to_numpy()
    pool_pos = stratified_pick(strata, n_pool, rng)
    pool_rid, pool_strata = rid[pool_pos], strata[pool_pos]
    train_pos = stratified_pick(pool_strata, config.N_TRAIN, rng)
    left = np.setdiff1d(np.arange(len(pool_rid)), train_pos)
    val_sub = stratified_pick(pool_strata[left], config.N_VAL, rng)
    val_pos = left[val_sub]
    calib_pos = np.setdiff1d(left, val_pos)
    gap_pos = stratified_pick(ids_gap["event"].to_numpy(), config.N_GAP2022, rng)
    return {
        "train": pool_rid[train_pos],
        "val": pool_rid[val_pos],
        "calib": pool_rid[calib_pos],
        "gap2022": ids_gap["row_id"].to_numpy()[gap_pos],
    }


def _write_split(name: str, df: pd.DataFrame, pipe: FeaturePipeline, out_dir: Path) -> None:
    x = pipe.transform(df)
    meta = df[META_COLUMNS].copy()
    out = pd.concat([x, meta], axis=1)
    out_dir.mkdir(parents=True, exist_ok=True)
    out.to_parquet(out_dir / f"{name}.parquet", index=False)


def build_splits(
    cohort: Path | None = None,
    out_dir: Path | None = None,
    pipeline_path: Path | None = None,
    seed: int = config.SEED,
) -> dict[str, int]:
    cohort = cohort or config.COHORT_PATH
    out_dir = out_dir or config.SPLITS_DIR
    pipeline_path = pipeline_path or config.PIPELINE_PATH
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{config.DUCKDB_MEMORY_LIMIT}'")
    con.execute(f"SET threads = {config.DUCKDB_THREADS}")
    try:
        chosen = select_row_ids(
            _ids(con, cohort, config.TRAIN_YEARS), _ids(con, cohort, (2022,)), seed
        )
        train = _load_rows(con, cohort, chosen["train"])
        pipe = FeaturePipeline().fit(train)
        pipe.save(pipeline_path)
        sizes = {}
        _write_split("train", train, pipe, out_dir)
        sizes["train"] = len(train)
        del train
        for name in ("val", "calib", "gap2022"):
            df = _load_rows(con, cohort, chosen[name])
            _write_split(name, df, pipe, out_dir)
            sizes[name] = len(df)
            del df
        test = _load_rows(con, cohort, None, years=config.TEST_YEARS)
        _write_split("test", test, pipe, out_dir)
        sizes["test"] = len(test)
    finally:
        con.close()
    return sizes


# ---- reading splits back ---------------------------------------------------------------------
def feature_names(pipeline_path: Path | None = None) -> list[str]:
    return list(FeaturePipeline.load(pipeline_path or config.PIPELINE_PATH).feature_names_)


def load_split(
    name: str, splits_dir: Path | None = None, pipeline_path: Path | None = None
) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Return (X float32, time float64, event int, meta DataFrame) for a split.

    `meta` includes `nu_notific` (public notification id) and `row_id`; they exist only to check
    disjointness and must never be written to `results/` or shown in the app.
    """
    if name not in config.SPLIT_NAMES:
        raise ValueError(f"Unknown split {name!r}; expected one of {config.SPLIT_NAMES}.")
    df = pd.read_parquet((splits_dir or config.SPLITS_DIR) / f"{name}.parquet")
    names = feature_names(pipeline_path)
    x = df[names].to_numpy(dtype=np.float32)
    time = df["time"].to_numpy(dtype=np.float64)
    event = df["event"].to_numpy(dtype=np.int64)
    meta = df[[c for c in META_COLUMNS if c not in ("time", "event")]].reset_index(drop=True)
    return x, time, event, meta
