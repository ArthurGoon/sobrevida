import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida import conformal as cf

TIMES = np.asarray(config.GRID)


def make_data(n, seed):
    """Heteroscedastic synthetic death times with a deliberately misspecified predictor."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    group = np.digitize(x, [-0.5, 0.5]).astype(str)
    t_death = rng.exponential(1 / (0.02 * np.exp(0.7 * x)))
    t_tilde = np.where(t_death > config.TAU, config.TAU, t_death)
    cif = 1 - np.exp(-0.03 * np.exp(0.3 * x)[:, None] * TIMES[None, :])
    return cif, t_tilde, group


def test_quantile_time():
    cif = np.array([[0.0, 0.05, 0.2, 0.5], [0.0, 0.01, 0.02, 0.03], [0.3, 0.4, 0.5, 0.6]])
    times = np.array([1.0, 2.0, 3.0, 4.0])
    q = cf.quantile_time(cif, times, 0.1)
    assert q.tolist() == [3.0, config.TAU, 1.0]


def test_fit_offset_finite_sample_correction():
    q = np.zeros(9)
    t = -np.arange(1, 10).astype(float)  # scores 1..9
    # alpha 0.1, n 9: k = ceil(10 * 0.9) = 9 -> the maximum score
    assert cf.fit_offset(q, t, 0.1) == 9.0
    # n 5: k = ceil(6 * 0.9) = 6 > 5 -> infinite offset, bound collapses to 0
    assert cf.fit_offset(q[:5], t[:5], 0.1) == float("inf")
    assert cf.lower_bound(np.array([10.0]), float("inf")).tolist() == [0.0]


def test_lower_bound_truncation_and_coverage():
    lb = cf.lower_bound(np.array([5.0, 70.0, 2.0]), 3.0)
    assert lb.tolist() == [2.0, config.TAU, 0.0]
    assert cf.coverage(np.array([1.0, 5.0]), np.array([1.0, 4.0])) == 0.5


def test_target_time():
    t = cf.target_time(np.array([5.0, 7.0, 60.0]), np.array([1, 2, 0]))
    assert t.tolist() == [5.0, config.TAU, config.TAU]


def test_marginal_coverage_without_shift():
    cif, t, _ = make_data(20_000, 1)
    cif_c, t_c, _ = make_data(20_000, 2)
    off = cf.fit_offset(cf.quantile_time(cif_c, TIMES, 0.1), t_c, 0.1)
    lower = cf.lower_bound(cf.quantile_time(cif, TIMES, 0.1), off)
    assert 0.885 <= cf.coverage(lower, t) <= 0.915


def test_mondrian_covers_each_group():
    cif, t, g = make_data(60_000, 3)
    cif_c, t_c, g_c = make_data(60_000, 4)
    qc, qt = cf.quantile_time(cif_c, TIMES, 0.1), cf.quantile_time(cif, TIMES, 0.1)
    off = cf.fit_offset(qc, t_c, 0.1)
    offs = cf.mondrian_offsets(qc, t_c, g_c, 0.1)
    lower = cf.mondrian_bound(qt, g, offs, off)
    for level in np.unique(g):
        m = g == level
        assert m.sum() > 10_000
        assert 0.885 <= cf.coverage(lower[m], t[m]) <= 0.915, level


def test_mondrian_small_group_falls_back():
    q = np.arange(200, dtype=float)
    t = np.full(200, 30.0)
    groups = np.array(["a"] * 190 + ["b"] * 10)
    offs = cf.mondrian_offsets(q, t, groups, 0.1)
    assert offs["b"] == cf.fit_offset(q, t, 0.1)


def test_summarize_shape():
    meta = pd.DataFrame(
        {"year": [2023, 2024, 2024, 2023], "region": list("abab"), "age_band": list("xxyy")}
    )
    out = cf.summarize(np.array([0.0, 10.0, 60.0, 5.0]), np.array([5.0, 5.0, 60.0, 60.0]), meta)
    allrow = out[out["group_var"] == "all"].iloc[0]
    assert allrow["n"] == 4 and allrow["coverage"] == 0.75
    assert allrow["frac_L_trivial"] == 0.25
    assert allrow["frac_L_ge_tau_minus_1"] == 0.25
    assert set(out["group_var"]) == {"all", "age_band", "region", "year"}


def test_discrete_half_day_times_cover():
    """Times on the floor(t) + 0.5 scale with an integer grid, as in the real data."""
    for seed in (5, 6, 7):
        cif, t, _ = make_data(20_000, seed)
        cif_c, t_c, _ = make_data(20_000, seed + 100)
        t = np.where(t >= config.TAU, config.TAU, np.floor(t) + 0.5)
        t_c = np.where(t_c >= config.TAU, config.TAU, np.floor(t_c) + 0.5)
        off = cf.fit_offset(cf.quantile_time(cif_c, TIMES, 0.1), t_c, 0.1)
        lower = cf.lower_bound(cf.quantile_time(cif, TIMES, 0.1), off)
        assert cf.coverage(lower, t) >= 0.885
