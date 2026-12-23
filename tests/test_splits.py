import numpy as np
import pandas as pd
import pytest

from sobrevida import config
from sobrevida.data.splits import allocate, load_split, select_row_ids, stratified_pick

processed = pytest.mark.skipif(
    not (config.SPLITS_DIR / "test.parquet").exists(), reason="data/processed/splits is absent"
)


def test_allocate_sums_to_n_and_is_proportional():
    take = allocate(np.array([700, 200, 100]), 50)
    assert take.sum() == 50 and take.tolist() == [35, 10, 5]
    assert allocate(np.array([3, 3, 3]), 4).sum() == 4


def test_stratified_pick_keeps_proportions():
    rng = np.random.default_rng(0)
    strata = np.repeat([0, 1, 2], [6000, 3000, 1000])
    pos = stratified_pick(strata, 1000, rng)
    assert len(pos) == len(set(pos)) == 1000
    assert np.bincount(strata[pos]).tolist() == [600, 300, 100]


def test_select_row_ids_disjoint_and_sized(monkeypatch):
    monkeypatch.setattr(config, "N_TRAIN", 600)
    monkeypatch.setattr(config, "N_VAL", 150)
    monkeypatch.setattr(config, "N_CALIB", 150)
    monkeypatch.setattr(config, "N_GAP2022", 100)
    rng = np.random.default_rng(1)
    pool = pd.DataFrame(
        {
            "row_id": np.arange(5000),
            "year": rng.choice([2020, 2021], 5000),
            "event": rng.choice([0, 1, 2], 5000, p=[0.02, 0.3, 0.68]),
        }
    )
    gap = pd.DataFrame({"row_id": 10_000 + np.arange(800), "event": rng.choice([0, 1, 2], 800)})
    ids = select_row_ids(pool, gap, seed=3)
    assert [len(ids[k]) for k in ("train", "val", "calib", "gap2022")] == [600, 150, 150, 100]
    allids = np.concatenate(list(ids.values()))
    assert len(allids) == len(set(allids))
    assert select_row_ids(pool, gap, seed=3)["train"].tolist() == ids["train"].tolist()


@pytest.mark.slow
@processed
def test_real_splits_are_disjoint_and_well_formed():
    data = {n: load_split(n) for n in config.SPLIT_NAMES}
    keys = {}
    for n in ("train", "val", "calib"):
        m = data[n][3]
        keys[n] = set(zip(m["year"], m["nu_notific"], strict=True))
        assert set(m["year"]) <= set(config.TRAIN_YEARS)
    assert not (keys["train"] & keys["val"])
    assert not (keys["train"] & keys["calib"])
    assert not (keys["val"] & keys["calib"])
    assert (len(data["train"][1]), len(data["val"][1]), len(data["calib"][1])) == (
        config.N_TRAIN,
        config.N_VAL,
        config.N_CALIB,
    )
    assert set(data["test"][3]["year"]) == set(config.TEST_YEARS)
    assert set(data["gap2022"][3]["year"]) == {2022}
    ncols = data["train"][0].shape[1]
    for n, (x, time, event, _) in data.items():
        assert x.shape[1] == ncols and x.dtype == np.float32
        assert not np.isnan(x).any(), n
        assert set(np.unique(event)) <= {0, 1, 2}
        assert time.min() > 0 and time.max() <= config.TAU
