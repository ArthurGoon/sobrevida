import numpy as np
import pandas as pd
import pytest
from pycox.models import DeepHit

from sobrevida.metrics import harrell_c
from sobrevida.models.base import check_cif
from sobrevida.models.neural import (
    DeepHitCR,
    DeepSurv,
    LogisticHazard,
    interp_to_grid,
    make_cuts,
    to_bins,
)
from sobrevida.synthetic import make_competing_risks

GRID = np.arange(1.0, 60.0)
CLASSES = {"deepsurv": DeepSurv, "deephit": DeepHitCR, "loghaz": LogisticHazard}
KW = dict(tune=False, epochs=8, hidden=32, batch_size=512, num_durations=15)


@pytest.fixture(scope="module")
def data():
    return make_competing_risks(n=3000, seed=1), make_competing_risks(n=1500, seed=2)


@pytest.fixture(scope="module")
def fitted(data):
    tr, va = data
    out = {}
    for name, cls in CLASSES.items():
        out[name] = cls(seed=0, **KW).fit(tr.X, tr.time, tr.event, va.X, va.time, va.event)
    return out


@pytest.mark.parametrize("name", list(CLASSES))
def test_valid_cif_and_discrimination(fitted, data, name):
    _, va = data
    cif = fitted[name].predict_cif(va.X, GRID)
    check_cif(cif, n=len(va.X), n_times=len(GRID))
    oracle = harrell_c(va.time, va.event, va.true_cif([28.0])[:, 0])
    assert 0.65 < oracle < 0.85
    assert harrell_c(va.time, va.event, cif[:, 27]) > 0.6


def test_deephit_cifs_sum_below_one(fitted, data):
    _, va = data
    m = fitted["deephit"]
    f1 = m.predict_cif(va.X, GRID)
    f2 = m.predict_cif_discharge(va.X, GRID)
    check_cif(f2)
    assert np.max(f1 + f2) <= 1 + 1e-6
    assert fitted["deepsurv"].predict_cif_discharge(va.X, GRID) is None


@pytest.mark.parametrize("name", list(CLASSES))
def test_save_load_roundtrip(fitted, data, tmp_path, name):
    _, va = data
    path = tmp_path / f"{name}.pt"
    fitted[name].save(path)
    loaded = CLASSES[name].load(path)
    np.testing.assert_allclose(
        loaded.predict_cif(va.X, GRID), fitted[name].predict_cif(va.X, GRID), atol=1e-5
    )
    if name == "deephit":
        np.testing.assert_allclose(
            loaded.predict_cif_discharge(va.X, GRID),
            fitted[name].predict_cif_discharge(va.X, GRID),
            atol=1e-5,
        )


@pytest.mark.parametrize("name", list(CLASSES))
def test_same_seed_same_prediction(fitted, data, name):
    tr, va = data
    kw = {**KW, "epochs": 3}
    a = CLASSES[name](seed=7, **kw).fit(tr.X, tr.time, tr.event, va.X, va.time, va.event)
    b = CLASSES[name](seed=7, **kw).fit(tr.X, tr.time, tr.event, va.X, va.time, va.event)
    np.testing.assert_allclose(a.predict_cif(va.X, GRID), b.predict_cif(va.X, GRID), atol=1e-5)


def test_search_logs_at_most_six_configs(tmp_path):
    d = make_competing_risks(n=600, seed=3)
    v = make_competing_risks(n=300, seed=4)
    log = tmp_path / "search.csv"
    m = LogisticHazard(seed=0, tune=True, epochs=2, hidden=8, num_durations=8, search_log=log)
    m.fit(d.X, d.time, d.event, v.X, v.time, v.event)
    df = pd.read_csv(log)
    assert len(df) == 6 and df["chosen"].sum() == 1
    assert df.loc[df["chosen"], "val_loss"].iloc[0] == df["val_loss"].min()
    assert "nu_notific" not in df.columns


def test_discretization_helpers():
    cuts = make_cuts(np.array([0.5, 1.5, 2.5, 3.5, 4.5]), 3)
    assert cuts[-1] == 4.5
    assert list(to_bins(np.array([0.5, 1.0, 4.5, 60.0]), np.array([1.0, 2.0, 4.5]))) == [0, 0, 2, 3]
    vals = np.array([[0.2, 0.6]])
    out = interp_to_grid(vals, np.array([1.0, 3.0]), np.array([0.5, 1.0, 2.0, 3.0, 10.0]))
    np.testing.assert_allclose(out[0], [0.1, 0.1, 0.3, 0.5, 0.6])


def test_make_cuts_are_observed_times():
    times = np.array([0.5, 1.5, 2.5, 3.5, 9.5])
    assert set(make_cuts(times, 4)) <= set(times)


def test_day_d_equals_cif_at_half_day_before():
    cuts = np.arange(60) + 0.5
    cif = np.cumsum(np.random.default_rng(0).random((4, 60)), axis=1) / 60.0 / 60.0
    days = np.arange(1.0, 60.0)
    out = interp_to_grid(cif, cuts, days)
    np.testing.assert_allclose(out, cif[:, :-1], atol=1e-12)
    np.testing.assert_allclose(interp_to_grid(cif, cuts, np.array([0.2])), 0.0)


def test_deephit_cifs_match_pycox(fitted, data):
    _, va = data
    m = fitted["deephit"]
    dh = DeepHit(m.net_, duration_index=np.append(m.cuts_, 60.0))
    ref = dh.predict_cif(va.X[:200])  # (risks, durations, n)
    ours = m._cifs(va.X[:200])[:, :, : len(m.cuts_)]
    np.testing.assert_allclose(ours, np.transpose(ref, (2, 0, 1))[:, :, : len(m.cuts_)], atol=1e-6)


def test_deephit_search_selects_by_ibs(tmp_path):
    d = make_competing_risks(n=500, seed=5)
    v = make_competing_risks(n=300, seed=6)
    log = tmp_path / "s.csv"
    m = DeepHitCR(seed=0, tune=True, epochs=1, hidden=8, num_durations=8, search_log=log)
    m.fit(d.X, d.time, d.event, v.X, v.time, v.event)
    df = pd.read_csv(log)
    assert len(df) == 6 and set(df["alpha"]) == {0.2, 0.5, 1.0} and set(df["sigma"]) == {0.1, 1.0}
    assert df.loc[df["chosen"], "val_ibs"].iloc[0] == df["val_ibs"].min()
    assert df["val_c"].notna().all()
