import numpy as np
import pytest

from sobrevida import config
from sobrevida.metrics import aalen_johansen
from sobrevida.models import registry
from sobrevida.models.base import check_cif
from sobrevida.models.classical import RSF, CoxCauseSpecific
from sobrevida.synthetic import make_competing_risks

GRID = np.arange(1.0, 60.0)


@pytest.fixture(scope="module")
def data():
    return make_competing_risks(n=3000, seed=3, lam1=0.02)


def _make(name):
    if name == "rsf":
        return RSF(seed=1, n_estimators=30, n_jobs=1, grid=((50, "sqrt"), (50, 0.5)))
    return registry.get_class(name)(seed=1)


@pytest.fixture(scope="module")
def fitted(data):
    out = {}
    for name in registry.CLASSICAL:
        m = _make(name)
        k = 2200
        m.fit(data.X[:k], data.time[:k], data.event[:k], data.X[k:], data.time[k:], data.event[k:])
        out[name] = m
    return out


@pytest.mark.parametrize("name", registry.CLASSICAL)
def test_check_cif(fitted, data, name):
    cif = fitted[name].predict_cif(data.X[:200], GRID)
    check_cif(cif, n=200, n_times=len(GRID))


def test_coxcs_total_probability(fitted, data):
    m = fitted["coxcs"]
    f1 = m.predict_cif(data.X[:500], GRID)
    f2 = m.predict_cif_discharge(data.X[:500], GRID)
    check_cif(f2, n=500, n_times=len(GRID))
    assert np.all(f1 + f2 <= 1 + 1e-9)
    assert fitted["finegray"].predict_cif_discharge(data.X[:5], GRID) is None


def test_finegray_recovers_coefficient_signs(fitted, data):
    coef = fitted["finegray"].coef(data.X.shape[1])
    assert coef[0] > 0.3 and coef[1] < -0.1
    assert np.all(np.abs(coef[2:]) < 0.3)


@pytest.mark.parametrize("name", registry.CLASSICAL)
def test_marginal_matches_aalen_johansen(fitted, data, name):
    k = 2200
    ref = aalen_johansen(data.time[:k], data.event[:k], [28.0])[0]
    mean = fitted[name].predict_cif(data.X[:k], np.array([28.0])).mean()
    assert abs(mean - ref) < 0.02


@pytest.mark.parametrize("name", registry.CLASSICAL)
def test_save_load_identical(fitted, data, tmp_path, name):
    path = tmp_path / registry.model_path(name)
    fitted[name].save(path)
    loaded = registry.get_class(name).load(path)
    a = fitted[name].predict_cif(data.X[:100], GRID)
    b = loaded.predict_cif(data.X[:100], GRID)
    assert np.array_equal(a, b)


def _event_times(m):
    if hasattr(m, "grid_"):
        return m.grid_
    if hasattr(m, "part_"):
        return m.part_.times
    return m.model_.unique_times_


@pytest.mark.parametrize("name", registry.CLASSICAL)
def test_step_interpolation_at_event_times(fitted, data, name):
    m = fitted[name]
    s = float(_event_times(m)[len(_event_times(m)) // 2])
    cif = m.predict_cif(data.X[:200], np.array([s - 1e-6, s, s + 0.4]))
    assert np.any(cif[:, 1] > cif[:, 0])  # jumps at the event time
    assert np.array_equal(cif[:, 1], cif[:, 2])  # constant until the next event time


def _aj(time, event, cause, times):
    return aalen_johansen(
        time, event if cause == 1 else np.where(event == 2, 1, np.where(event == 1, 2, 0)), times
    )


def test_coxcs_without_covariates_reproduces_aalen_johansen(data):
    m = CoxCauseSpecific(seed=1)
    m.fit(data.X, data.time, data.event)
    # zero coefficients and Nelson-Aalen increments on the event times: no covariates
    for part in m.parts_.values():
        part.beta = np.zeros_like(part.beta)
    grid = m.grid_
    at_risk = np.array([(data.time >= s).sum() for s in grid])
    for cause in (1, 2):
        deaths = np.array([((data.time == s) & (data.event == cause)).sum() for s in grid])
        m.dh_[cause] = deaths / at_risk
    X0 = data.X[:3]
    times = np.arange(1.0, 60.0)
    f1 = m.predict_cif(X0[:3], times)
    f2 = m.predict_cif_discharge(X0[:3], times)
    np.testing.assert_allclose(f1[0], _aj(data.time, data.event, 1, times), atol=1e-10)
    np.testing.assert_allclose(f2[0], _aj(data.time, data.event, 2, times), atol=1e-10)


def test_rsf_subsample_is_stratified(data):
    m = RSF(seed=1, n_estimators=5, n_jobs=1, max_train=1000, grid=((50, "sqrt"),))
    idx = m._subsample(data.event)
    # stratified sampling only misses the pool share by rounding
    assert abs(np.mean(data.event[idx] == 1) - np.mean(data.event == 1)) < 0.002


def test_rsf_subsample_is_recorded(data):
    m = RSF(seed=1, n_estimators=10, n_jobs=1, max_train=1000, grid=((50, "sqrt"),))
    m.fit(data.X[:2500], data.time[:2500], data.event[:2500])
    assert m.n_train_ == 1000
    assert m.params()["min_samples_leaf"] == 50


@pytest.mark.slow
@pytest.mark.parametrize("name", registry.CLASSICAL)
def test_saved_models_predict_on_val(name):
    path = config.MODELS_DIR / registry.model_path(name)
    if not path.exists() or not (config.SPLITS_DIR / "val.parquet").exists():
        pytest.skip("no saved model or val split")
    from sobrevida.data.splits import load_split

    X, _, _, _ = load_split("val")
    model = registry.get_class(name).load(path)
    check_cif(model.predict_cif(X[:1000], np.asarray(config.GRID)), n=1000, n_times=59)
