import numpy as np
import pytest

from sobrevida.models import registry
from sobrevida.models.base import check_cif
from sobrevida.synthetic import make_competing_risks


def test_synthetic_shapes_and_coding():
    d = make_competing_risks(n=2000, seed=1)
    assert d.X.shape == (2000, 6)
    assert set(np.unique(d.event)) <= {0, 1, 2}
    assert d.time.min() > 0 and d.time.max() <= d.tau
    assert np.all(d.time[d.event == 0] == d.tau)


def test_true_cif_is_valid_and_matches_empirical_share():
    d = make_competing_risks(n=50_000, seed=2)
    grid = np.arange(1.0, 61.0)
    cif1 = d.true_cif(grid, cause=1)
    cif2 = d.true_cif(grid, cause=2)
    check_cif(cif1)
    check_cif(cif2)
    assert np.all(cif1 + cif2 <= 1 + 1e-12)
    # deaths by day 60 (not censored) should match the mean true CIF at tau
    observed = np.mean((d.event == 1) & (d.time <= 60))
    assert abs(observed - cif1[:, -1].mean()) < 0.01


def test_check_cif_rejects_bad_input():
    with pytest.raises(ValueError):
        check_cif(np.array([[0.1, 0.05]]))
    with pytest.raises(ValueError):
        check_cif(np.array([[0.1, 1.2]]))
    with pytest.raises(ValueError):
        check_cif(np.array([0.1, 0.2]))


def test_registry_names():
    assert set(registry.CLASSICAL) | set(registry.NEURAL) == set(registry.MODELS)
    with pytest.raises(KeyError):
        registry.get_class("nope")
