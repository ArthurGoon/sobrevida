import numpy as np
import pandas as pd
import pytest

from sobrevida import robustness as rb
from sobrevida.ablations import BASE
from sobrevida.metrics import uno_c
from sobrevida.models.classical import FineGray
from sobrevida.synthetic import make_competing_risks


def test_cluster_indices_keep_whole_clusters():
    codes = np.array([0, 1, 1, 2, 2, 2, 0, 3])
    sizes = np.bincount(codes)
    idx = rb.cluster_indices(codes, np.random.default_rng(0))
    counts = np.bincount(codes[idx], minlength=4)
    assert np.all(counts % sizes == 0)  # every drawn cluster enters with all of its rows
    assert (counts // sizes).sum() == 4  # as many clusters as in the data
    for g in np.unique(codes[idx]):
        rows, times = np.unique(idx[codes[idx] == g], return_counts=True)
        assert len(rows) == sizes[g] and len(set(times)) == 1


def test_cluster_bootstrap_is_wider_when_rows_are_copies():
    rng = np.random.default_rng(1)
    n = 150
    event = rng.integers(1, 3, n)
    time = np.where(event == 1, rng.integers(0, 40, n) + 0.5, 60.0)
    risk = rng.normal(size=n) + (event == 1)
    codes = np.repeat(np.arange(n), 10)  # ten copies of each patient form one cluster
    t, e, r = time[codes], event[codes], risk[codes]

    def spread(draw):
        reps = [uno_c(t[i], e[i], r[i], 59.0, tau=60.0) for i in (draw() for _ in range(60))]
        return np.std(reps)

    rows = spread(lambda: rng.integers(0, len(t), len(t)))
    clusters = spread(lambda: rb.cluster_indices(codes, rng))
    assert clusters > 2 * rows


def test_combine_adds_seed_and_test_variance():
    d = np.array([0.01, 0.02, 0.03, -0.01])
    out = rb.combine(d, se_test=0.005)
    half = 1.959964 * np.sqrt(d.var(ddof=1) / 4 + 0.005**2)
    assert out["mean_diff"] == pytest.approx(d.mean())
    assert out["hi"] - out["mean_diff"] == pytest.approx(half)
    assert (out["n_seeds"], out["n_seeds_above"]) == (4, 3)


def test_finished_units_are_found_again(tmp_path):
    path = tmp_path / "runs.csv"
    assert not rb._has(rb._read(path), model="deephit", seed=0)
    rb._append(path, {"model": "deephit", "seed": 0, "x": 1.0})
    rb._append(path, {"model": "deephit", "seed": 1, "x": 2.0})
    runs = rb._read(path)
    assert rb._has(runs, model="deephit", seed=1) and not rb._has(runs, model="loghaz", seed=1)
    assert len(runs) == 2


def test_seed_runs_use_the_hyperparameters_of_the_main_models():
    log = pd.read_csv(rb.config.TABLES / "nn_search.csv")
    for name in rb.NETS:
        chosen = log[(log["model"] == name) & log["chosen"]].iloc[0]
        for key, value in BASE[name].items():
            assert float(chosen[key]) == float(value), (name, key)


def test_dropped_columns_never_reach_the_model():
    names = ["x0", "x1", "NOSOCOMIAL_yes", "x2", "x3", "NOSOCOMIAL_unk"]
    keep = rb.keep_columns(names, rb.DROPS["no_nosocomial"])
    assert [names[i] for i in keep] == ["x0", "x1", "x2", "x3"]
    with pytest.raises(ValueError):
        rb.keep_columns(names, rb.DROPS["no_vaccine"])
    scores = []
    for fill in (0.0, 5.0):  # the values of the dropped columns must not change any score
        data = {}
        for split, seed in (("train", 1), ("val", 2), ("test", 3)):
            d = make_competing_risks(n=600, seed=seed)
            x = np.column_stack([d.X[:, :2], d.X[:, 0] * fill, d.X[:, 2:4], d.event * fill])
            data[split] = (x, d.time, d.event)
        row = rb._fit_and_score(FineGray(), keep, data)
        scores.append({k: v for k, v in row.items() if k != "train_seconds"})
    assert scores[0] == scores[1]


def test_summary_tables_agree_with_the_runs():
    runs = pd.read_csv(rb.SEEDS_CSV)
    assert (runs.groupby("model")["seed"].apply(sorted).map(tuple) == rb.SEEDS).all()
    models = pd.read_csv(rb.MODELS_CSV, keep_default_na=False).set_index("model")
    main = pd.read_csv(rb.config.TABLES / "main_results.csv", keep_default_na=False)
    main = main[main["split"] == "test"].set_index("model")
    for name in rb.NETS:
        mean = runs.loc[runs["model"] == name, "test_uno_c"].mean()
        assert float(models.loc[name, "uno_c"]) == pytest.approx(mean)
    for name in ("coxcs", "finegray", "rsf"):
        for key in rb.KEYS:
            assert float(models.loc[name, key]) == pytest.approx(float(main.loc[name, key]))


def test_group_folds_keep_groups_together_and_balanced():
    from sobrevida.checks import group_folds

    codes = np.repeat(np.arange(60), np.random.default_rng(0).integers(1, 40, 60))
    fold = group_folds(codes, 5, seed=1)
    assert all(len(np.unique(fold[codes == g])) == 1 for g in range(60))
    sizes = np.bincount(fold)
    assert len(sizes) == 5 and sizes.max() - sizes.min() < 40


def test_samples_summary_pairs_each_draw_with_its_own_reference():
    from sobrevida.checks import KEYS, samples_summary

    models = ("finegray", "coxcs", *rb.NETS)
    rows = [
        {"sample": s, "model": m}
        | {k: 0.6 + 0.1 * s + (0.01 if m != "finegray" else 0) for k in KEYS}
        for s in range(4)
        for m in models
    ]
    cluster = pd.DataFrame([{"model": m, "metric": k, "se": 0.002} for m in models for k in KEYS])
    out = samples_summary(pd.DataFrame(rows).sample(frac=1, random_state=0), cluster)
    assert np.allclose(out["mean_diff"], 0.01) and np.allclose(out["sd_sample"], 0)
    assert np.allclose(
        out["hi"] - out["mean_diff"], 1.959964 * 0.002
    )  # only the test sampling left
    assert (out["n_samples"] == 4).all() and (out["n_samples_above"] == 4).all()
