import numpy as np
import pandas as pd
import pytest

from sobrevida import config, explain
from sobrevida.data.splits import feature_names


def test_source_variable_mapping():
    expected = {
        "FEBRE_yes": "FEBRE",
        "FEBRE_unk": "FEBRE",
        "age_z": "age",
        "age_rcs3": "age",
        "race_unk": "race",
        "region_NE": "region",
        "sex_M": "sex",
        "zone_2": "zone",
        "gestant_yes": "gestant",
        "days_sym_z": "days_sym",
        "n_doses_z": "n_doses",
        "VACINA_COV_yes": "VACINA_COV",
        "VACINA_yes": "VACINA",
        "SIND_DOWN_yes": "SIND_DOWN",
    }
    for col, group in expected.items():
        assert explain.source_variable(col) == group


def test_mapping_covers_the_real_feature_list():
    # The fitted pipeline in data/processed exists only after `make cohort`; a fresh clone
    # has the versioned copy the app uses (same parameters, see `make app-assets`).
    path = config.PIPELINE_PATH
    if not path.exists():
        path = config.ROOT / "app" / "assets" / "feature_pipeline.joblib"
    names = feature_names(path)
    groups, idx = explain.group_index(names)
    assert len(idx) == len(names)
    assert not any(g.endswith(("_yes", "_unk", "_z")) for g in groups)
    # the age linear term and the 3 spline terms share one group
    assert sum(1 for n in names if explain.source_variable(n) == "age") == 4


def test_aggregate_sums_signed_values_inside_group():
    names = ["A_yes", "A_unk", "B_yes"]
    v = np.array([[1.0, -1.0, 0.5], [2.0, 1.0, -0.5]])
    out = explain.aggregate_importance(v, names).set_index("variable")
    assert out.loc["A", "mean_abs_shap"] == pytest.approx((0.0 + 3.0) / 2)
    assert out.loc["B", "mean_abs_shap"] == pytest.approx(0.5)
    assert out.loc["A", "rank"] == 1


def test_combined_group_sums_signed_values_before_abs():
    names = ["A_yes", "B_yes", "C_yes"]
    v = np.array([[1.0, -1.0, 2.0], [1.0, -0.5, 2.0]])
    out = explain.aggregate_importance(v, names, combined={"AB": ("A", "B")})
    ab = out[out["variable"] == "AB"].iloc[0]
    assert ab["kind"] == "combined" and np.isnan(ab["rank"])
    assert ab["mean_abs_shap"] == pytest.approx((0.0 + 0.5) / 2)
    assert (out[out["kind"] == "variable"]["rank"] == [1, 2, 3]).all()


def test_spearman_known_values():
    a = pd.Series([1.0, 2.0, 3.0, 4.0])
    assert explain.spearman(a, a * 2) == pytest.approx(1.0)
    assert explain.spearman(a, -a) == pytest.approx(-1.0)


def test_usable_columns_removes_constants():
    n = 100_000
    X = np.column_stack([np.zeros(n), np.arange(float(n)), np.r_[np.ones(1), np.zeros(n - 1)]])
    kept, removed = explain.usable_columns(X, ["c", "v", "rare"])
    assert kept == ["v"]
    assert removed == ["c", "rare"]


def test_local_linear_recovers_line():
    x = np.linspace(0, 10, 200)
    got = explain.local_linear(x, 2 * x + 1, np.array([1.0, 5.0, 9.0]))
    assert got == pytest.approx([3.0, 11.0, 19.0], abs=1e-6)


def test_coef_table_hr_and_interval():
    t = explain.coef_table(np.array([0.0, np.log(2)]), np.array([0.1, 0.1]), ["a", "b"])
    assert t["hr"].tolist() == pytest.approx([1.0, 2.0])
    assert (t["hr_lo"] < t["hr"]).all() and (t["hr_hi"] > t["hr"]).all()


def test_shap_puts_the_two_informative_variables_on_top():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(400, 6))

    def f(Z):
        Z = np.asarray(Z)
        return 1 / (1 + np.exp(-(1.5 * Z[:, 0] - 1.0 * Z[:, 3])))

    values = explain.compute_shap(f, X[:100], X[100:130], nperm=10, seed=1)
    imp = explain.aggregate_importance(values, [f"v{i}_yes" for i in range(6)])
    assert set(imp["variable"][:2]) == {"v0", "v3"}
    assert imp["mean_abs_shap"].iloc[2] < 1e-6
    # efficiency: values add up to f(x) minus the mean of f over the background
    gap = values.sum(axis=1) - (f(X[100:130]) - f(X[:100]).mean())
    assert np.abs(gap).max() < 1e-6
