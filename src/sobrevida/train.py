"""Train the requested models on the train split (validation used only for tuning/stopping).

Usage: python -m sobrevida.train --models coxcs,finegray,rsf
"""

from __future__ import annotations

import argparse
import json
import resource
import time as clock

import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.models import registry


def max_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def train_one(name: str, seed: int = config.SEED, **kwargs) -> dict:
    from sobrevida.data.splits import load_split

    X, t, e, _ = load_split("train")
    Xv, tv, ev, _ = load_split("val")
    cls = registry.get_class(name)
    model = cls(seed=seed, **kwargs)
    start = clock.perf_counter()
    model.fit(X, t, e, Xv, tv, ev)
    seconds = clock.perf_counter() - start
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model.save(config.MODELS_DIR / registry.model_path(name))
    # sanity check on a slice of validation
    from sobrevida.models.base import check_cif

    grid = np.asarray(config.GRID)
    check_cif(model.predict_cif(Xv[:500], grid), n=min(500, len(Xv)), n_times=len(grid))
    return {
        "model": name,
        "n_train": getattr(model, "n_train_", len(X)),
        "seconds": round(seconds, 1),
        "max_rss_mb": round(max_rss_mb(), 0),
        "params": json.dumps(model.params(), sort_keys=True, default=str),
    }


def append_log(rows: list[dict]) -> None:
    path = config.TABLES / "train_log.csv"
    config.TABLES.mkdir(parents=True, exist_ok=True)
    new = pd.DataFrame(rows)
    if path.exists():
        old = pd.read_csv(path)
        old = old[~old["model"].isin(new["model"])]
        new = pd.concat([old, new], ignore_index=True)
    new.to_csv(path, index=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default=",".join(registry.MODELS))
    parser.add_argument("--seed", type=int, default=config.SEED)
    args = parser.parse_args()
    rows = []
    for name in args.models.split(","):
        print(f"training {name}", flush=True)
        row = train_one(name.strip(), seed=args.seed)
        print(row, flush=True)
        rows.append(row)
        append_log(rows)


if __name__ == "__main__":
    main()
