"""Tests for sobrevida.metrics on synthetic competing risks data."""

import time as clock

import numpy as np
import pytest
from lifelines import AalenJohansenFitter
from sksurv.metrics import (
    brier_score,
    concordance_index_censored,
    concordance_index_ipcw,
    cumulative_dynamic_auc,
    integrated_brier_score,
)
from sksurv.util import Surv

from sobrevida import metrics as m

TAU = 60.0


def simulate(n, seed, tau=TAU):
    """Constant cause-specific hazards driven by 3 covariates, administrative censoring."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3))
    h1 = 0.012 * np.exp(0.9 * x[:, 0] + 0.5 * x[:, 1])
    h2 = 0.05 * np.exp(-0.4 * x[:, 0] + 0.3 * x[:, 2])
    total = h1 + h2
    t = rng.exponential(1.0 / total)
    cause = np.where(rng.uniform(size=n) < h1 / total, 1, 2)
    event = np.where(t > tau, 0, cause)
    time = np.minimum(t, tau)
    return x, time, event, h1, h2


def true_cif(h1, h2, grid):
    total = (h1 + h2)[:, None]
    return (h1[:, None] / total) * (1.0 - np.exp(-total * np.asarray(grid)[None, :]))


def sd_surv(time, event, tau=TAU):
    time_sd, event_sd = m._to_subdistribution(time, event, tau)
    return Surv.from_arrays(event_sd, time_sd)


@pytest.fixture(scope="module")
def data2000():
    x, time, event, h1, h2 = simulate(2000, 1)
    grid = np.array([5.0, 10.0, 20.0, 30.0, 45.0])
    cif = true_cif(h1, h2, grid)
    # a noisy model so that scores are not perfect but not degenerate either
    noise = np.random.default_rng(5).normal(0, 0.1, size=cif.shape)
    cif = np.clip(cif * np.exp(noise), 1e-6, 1 - 1e-6)
    return time, event, cif, grid


def test_subdistribution_transform():
    t, e = m._to_subdistribution([1.0, 2.0, 60.0], [1, 2, 0], 60.0)
    assert list(t) == [1.0, 60.0, 60.0]
    assert list(e) == [True, False, False]


def test_aalen_johansen_matches_lifelines():
    _, time, event, _, _ = simulate(3000, 2)
    grid = np.array([1.0, 7.0, 14.0, 28.0, 45.0, 59.0])
    ours = m.aalen_johansen(time, event, grid)
    ajf = AalenJohansenFitter(calculate_variance=False, seed=1)
    ajf.fit(time, event, event_of_interest=1)
    cdf = ajf.cumulative_density_
    ref = np.array([cdf[cdf.index <= t].iloc[-1, 0] for t in grid])
    diff = np.max(np.abs(ours - ref))
    print(f"max diff vs lifelines AJ: {diff:.2e}")
    assert diff < 1e-6


def test_one_minus_km_in_subdistribution_equals_aalen_johansen():
    _, time, event, _, _ = simulate(3000, 3)
    grid = np.array([7.0, 28.0, 50.0])
    time_sd, event_sd = m._to_subdistribution(time, event, TAU)
    uniq, inv = np.unique(time_sd, return_inverse=True)
    d = np.bincount(inv, weights=event_sd.astype(float))
    at_risk = len(time) - np.concatenate(([0], np.cumsum(np.bincount(inv))[:-1]))
    km = np.cumprod(1 - d / at_risk)
    one_minus = 1 - km[np.searchsorted(uniq, grid, side="right") - 1]
    assert np.allclose(one_minus, m.aalen_johansen(time, event, grid), atol=1e-12)


def test_harrell_matches_sksurv(data2000):
    time, event, cif, _ = data2000
    risk = cif[:, 2]
    y = sd_surv(time, event)
    ref = concordance_index_censored(y["event"], y["time"], risk)[0]
    ours = m.harrell_c(time, event, risk, tau=TAU)
    print(f"harrell diff: {abs(ours - ref):.2e}")
    assert abs(ours - ref) < 1e-3


def test_concordance_handles_ties_and_tied_times():
    rng = np.random.default_rng(0)
    time = rng.integers(1, 30, 500).astype(float) + 0.5
    event = rng.integers(1, 3, 500)
    event[:50] = 0
    time[:50] = TAU
    risk = rng.integers(0, 5, 500).astype(float)
    y = sd_surv(time, event)
    ref = concordance_index_censored(y["event"], y["time"], risk)[0]
    assert abs(m.harrell_c(time, event, risk, tau=TAU) - ref) < 1e-9


def test_uno_matches_sksurv(data2000):
    time, event, cif, _ = data2000
    risk = cif[:, 2]
    y = sd_surv(time, event)
    ref = concordance_index_ipcw(y, y, risk, tau=59.0)[0]
    ours = m.uno_c(time, event, risk, 59.0, tau=TAU)
    print(f"uno diff: {abs(ours - ref):.2e}")
    assert abs(ours - ref) < 1e-3


def test_uno_matches_sksurv_with_real_censoring():
    """General case: censoring before tau, so G is not 1 (checks the IPCW weights)."""
    rng = np.random.default_rng(4)
    n = 1500
    t_event = rng.exponential(30, n)
    t_cens = rng.exponential(50, n)
    time = np.minimum(np.minimum(t_event, t_cens), TAU)
    event = np.where(t_event <= np.minimum(t_cens, TAU), 1, 0)
    risk = -t_event + rng.normal(0, 10, n)
    y = Surv.from_arrays(event == 1, time)
    ref = concordance_index_ipcw(y, y, risk, tau=40.0)[0]
    ours = m._weighted_concordance(time, event == 1, risk, m._uno_weights(time, event == 1, 40.0))
    assert abs(ours - ref) < 1e-9


def test_brier_and_ibs_match_sksurv(data2000):
    time, event, cif, grid = data2000
    y = sd_surv(time, event)
    _, ref = brier_score(y, y, 1 - cif, grid)
    ours = m.brier_scores(time, event, cif, grid, tau=TAU)
    print(f"brier max diff: {np.max(np.abs(ours - ref)):.2e}")
    assert np.max(np.abs(ours - ref)) < 1e-3
    ref_ibs = integrated_brier_score(y, y, 1 - cif, grid)
    ours_ibs = m.integrated_brier(time, event, cif, grid, tau=TAU)
    print(f"ibs diff: {abs(ours_ibs - ref_ibs):.2e}")
    assert abs(ours_ibs - ref_ibs) < 1e-3
    # callable form gives the same number
    assert m.integrated_brier(time, event, lambda g: cif, grid, tau=TAU) == ours_ibs


def test_auc_matches_sksurv(data2000):
    time, event, cif, grid = data2000
    y = sd_surv(time, event)
    ref, _ = cumulative_dynamic_auc(y, y, cif, grid)
    ours = m.time_dependent_auc(time, event, cif, grid, tau=TAU)
    print(f"auc max diff: {np.max(np.abs(ours - ref)):.2e}")
    assert np.max(np.abs(ours - ref)) < 1e-3


def test_random_score_has_c_near_half():
    _, time, event, _, _ = simulate(20_000, 6)
    risk = np.random.default_rng(7).uniform(size=len(time))
    assert 0.47 < m.harrell_c(time, event, risk, tau=TAU) < 0.53
    assert 0.47 < m.uno_c(time, event, risk, 59.0, tau=TAU) < 0.53


def test_oracle_beats_random_and_null():
    _, time, event, h1, h2 = simulate(20_000, 8)
    grid = np.linspace(1, 59, 30)
    oracle = true_cif(h1, h2, grid)
    risk = oracle[:, np.argmin(np.abs(grid - 28))]
    random_risk = np.random.default_rng(9).uniform(size=len(time))
    assert m.harrell_c(time, event, risk, tau=TAU) > m.harrell_c(time, event, random_risk, tau=TAU)
    null = np.tile(m.aalen_johansen(time, event, grid), (len(time), 1))
    ibs_oracle = m.integrated_brier(time, event, oracle, grid, tau=TAU)
    ibs_null = m.integrated_brier(time, event, null, grid, tau=TAU)
    assert ibs_oracle < ibs_null


def test_oracle_is_calibrated():
    _, time, event, h1, h2 = simulate(50_000, 10)
    pred = true_cif(h1, h2, [28.0])[:, 0]
    df = m.calibration_deciles(time, event, pred, 28.0)
    assert list(df.columns) == ["bin", "n", "mean_pred", "obs", "obs_lo", "obs_hi"]
    assert df["n"].sum() == 50_000 and len(df) == 10
    assert (df["obs_lo"] <= df["obs"]).all() and (df["obs"] <= df["obs_hi"]).all()
    assert m.ici(df) < 0.02


def test_miscalibrated_model_has_larger_ici():
    _, time, event, h1, h2 = simulate(20_000, 11)
    pred = true_cif(h1, h2, [28.0])[:, 0]
    good = m.ici(m.calibration_deciles(time, event, pred, 28.0))
    bad = m.ici(m.calibration_deciles(time, event, np.clip(pred * 2, 0, 1), 28.0))
    assert bad > good + 0.05


def test_bootstrap_ci_is_reproducible_and_brackets_estimate():
    _, time, event, h1, h2 = simulate(2000, 12)
    risk = true_cif(h1, h2, [28.0])[:, 0]

    def fn(t, e, r):
        return m.harrell_c(t, e, r, tau=TAU)

    est, lo, hi = m.bootstrap_ci(fn, 30, 1, time, event, risk)
    assert est == fn(time, event, risk)
    assert lo < est < hi
    assert m.bootstrap_ci(fn, 30, 1, time, event, risk) == (est, lo, hi)


def test_evaluate_all_keys_and_values():
    _, time, event, h1, h2 = simulate(5000, 13)
    grid = np.linspace(1, 59, 30)
    grid = np.unique(np.concatenate([grid, [7.0, 14.0, 28.0]]))
    cif = true_cif(h1, h2, grid)
    res = m.evaluate_all(time, event, cif, grid, (7.0, 14.0, 28.0), 28.0, TAU)
    expected = {"harrell_c", "uno_c", "ibs", "ici"}
    expected |= {f"{k}_{t}" for k in ("brier", "auc") for t in (7, 14, 28)}
    assert set(res) == expected
    assert res["harrell_c"] > 0.55 and res["auc_28"] > 0.55


def test_evaluate_all_speed_200k():
    _, time, event, h1, h2 = simulate(200_000, 14)
    grid = np.unique(np.concatenate([np.linspace(1, 59, 57), [7.0, 14.0, 28.0]]))
    assert len(grid) == 60
    cif = true_cif(h1, h2, grid)
    # CPU time of this process, not wall time: the machine is shared and other jobs inflate
    # wall time (a 1.4 s run took 100 s under a load average of 30).
    start = clock.process_time()
    res = m.evaluate_all(time, event, cif, grid, (7.0, 14.0, 28.0), 28.0, TAU)
    elapsed = clock.process_time() - start
    print(f"evaluate_all on 200k rows x 60 times: {elapsed:.1f}s CPU")
    assert elapsed < 60
    assert res["harrell_c"] > 0.55


def test_grid_touching_tau_raises():
    _, time, event, h1, h2 = simulate(2000, 15)
    grid = np.arange(1.0, 61.0)
    cif = true_cif(h1, h2, grid)
    with pytest.raises(ValueError):
        m.brier_scores(time, event, cif, grid, tau=TAU)
    with pytest.raises(ValueError):
        m.integrated_brier(time, event, cif, grid, tau=TAU)
    with pytest.raises(ValueError):
        m.time_dependent_auc(time, event, cif, grid, tau=TAU)
    with pytest.raises(ValueError):
        m.evaluate_all(time, event, cif, grid, (7.0,), 28.0, TAU)


def test_censoring_before_tau_raises():
    with pytest.raises(ValueError):
        m.harrell_c([5.0, 10.0, 60.0], [0, 1, 0], [0.1, 0.2, 0.3], tau=60.0)


HAND = (
    np.array([5.0, 3.0, 10.0, 60.0]),
    np.array([1, 2, 1, 0]),
    np.array([0.5, 0.9, 0.2, 0.1]),
)


def test_hand_computed_example():
    time, event, risk = HAND
    assert m.harrell_c(time, event, risk, tau=60.0) == pytest.approx(0.6)
    assert m.uno_c(time, event, risk, 59.0, tau=60.0) == pytest.approx(0.6)
    cif = risk[:, None]
    assert m.brier_scores(time, event, cif, [7.0], tau=60.0)[0] == pytest.approx(0.2775)
    assert m.time_dependent_auc(time, event, cif, [7.0], tau=60.0)[0] == pytest.approx(2 / 3)
    aj = m.aalen_johansen(time, event, [4.0, 7.0, 12.0])
    assert aj == pytest.approx([0.0, 0.25, 0.5])


def test_constant_risk_gives_one_half():
    _, time, event, _, _ = simulate(3000, 16)
    risk = np.full(len(time), 0.3)
    assert m.harrell_c(time, event, risk, tau=TAU) == 0.5
    assert m.uno_c(time, event, risk, 59.0, tau=TAU) == 0.5
    cif = np.full((len(time), 2), 0.3)
    assert m.time_dependent_auc(time, event, cif, [7.0, 28.0], tau=TAU) == pytest.approx(0.5)


def _eval_kwargs(grid):
    return {
        "times_grid": grid,
        "eval_times": (7.0, 14.0, 28.0),
        "calib_time": 28.0,
        "tau": TAU,
    }


def test_bootstrap_eval_and_paired_diff():
    _, time, event, h1, h2 = simulate(3000, 17)
    grid = np.unique(np.concatenate([np.linspace(1, 59, 20), [7.0, 14.0, 28.0]]))
    good = true_cif(h1, h2, grid)
    rng = np.random.default_rng(1)
    bad = np.clip(good[rng.permutation(len(good))], 1e-6, 1 - 1e-6)  # shuffled rows
    kw = _eval_kwargs(grid)
    res = m.bootstrap_eval(time, event, good, 10, 3, **kw)
    assert set(res) == set(m.evaluate_all(time, event, good, **kw))
    assert all(lo <= hi for _, lo, hi in res.values())
    diff = m.bootstrap_paired_diff(time, event, good, bad, 10, 3, **kw)
    est, lo, hi = diff["harrell_c"]
    assert est > 0.1 and lo > 0
    assert diff["ibs"][0] < 0  # lower IBS is better, so good minus bad is negative


def test_bootstrap_warns_on_nan():
    def fn(x):
        return {"a": float("nan") if x[0] < 0.5 else 1.0}

    with pytest.warns(UserWarning, match="NaN"):
        m.bootstrap_ci(fn, 20, 1, np.random.default_rng(0).uniform(size=50))


def test_bootstrap_speed_50k():
    _, time, event, h1, h2 = simulate(50_000, 18)
    grid = np.arange(1.0, 60.0)
    cif = true_cif(h1, h2, grid)
    # Time 10 replicates and extrapolate to 200, so the suite (run by the stop hook on every
    # turn) stays fast. A full 200 replicate run measured 86 to 98 s on the idle project
    # machine; the 300 s budget leaves room for other jobs sharing the 4 cores.
    start = clock.perf_counter()
    m.bootstrap_eval(time, event, cif, 10, 1, **_eval_kwargs(grid))
    extrapolated = (clock.perf_counter() - start) * 20
    print(f"bootstrap_eval 200 reps (extrapolated), 50k rows: {extrapolated:.1f}s")
    assert extrapolated < 300
