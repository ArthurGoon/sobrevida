import numpy as np
import pandas as pd

from sobrevida.data.cohort import BINARY_COLUMNS
from sobrevida.data.features import (
    FORBIDDEN_SOURCE_COLUMNS,
    FeaturePipeline,
    _rcs_terms,
    is_forbidden,
)


def _frame(n, seed):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame(
        {
            "age": rng.integers(18, 100, n),
            "sex": rng.choice([1, 2, 9], n, p=[0.5, 0.49, 0.01]),
            "race": rng.choice([1, 2, 3, 4, 5, 9], n),
            "zone": rng.choice([1, 2, 3, 9], n),
            "region": rng.choice(["N", "NE", "CO", "SE", "S", "UNK"], n),
            "days_sym": rng.integers(0, 31, n),
            "n_doses": rng.integers(0, 5, n),
            "covid_vax": rng.choice([1, 2], n),
            "gestant": rng.choice([1, 5, 6, 9], n),
        }
    )
    for c in BINARY_COLUMNS:
        df[c] = rng.choice([1, 2, 9], n)
    return df


def test_source_columns_are_not_forbidden_nor_dates():
    for col in FeaturePipeline.source_columns:
        assert col not in FORBIDDEN_SOURCE_COLUMNS
        assert not is_forbidden(col)
        assert not col.startswith("DT_")
    for bad in ("UTI", "PCR_RESUL", "RES_AN", "RAIOX_RES", "DT_EVOLUCA", "CLASSI_FIN", "year"):
        assert is_forbidden(bad)


def test_transform_shape_dtype_order_and_no_nan():
    pipe = FeaturePipeline().fit(_frame(2000, 0))
    x = pipe.transform(_frame(500, 1))
    assert x.dtypes.eq(np.float32).all()
    assert list(x.columns) == sorted(x.columns)
    assert not x.isna().any().any()
    assert list(x.columns) == pipe.feature_names_
    assert {"age_z", "age_rcs1", "age_rcs2", "age_rcs3"} <= set(x.columns)


def test_transform_does_not_change_fitted_parameters():
    pipe = FeaturePipeline().fit(_frame(2000, 0))
    fitted_doses = (pipe.n_doses_mean_, pipe.n_doses_std_)
    before = (
        pipe.age_mean_, pipe.age_std_, pipe.knots_.copy(), pipe.nl_mean_.copy(),
        pipe.nl_std_.copy(), pipe.days_sym_mean_, pipe.days_sym_std_, list(pipe.feature_names_),
    )  # fmt: skip
    new = _frame(700, 5)
    new["age"] = 100  # very different distribution
    pipe.transform(new)
    assert before[0] == pipe.age_mean_ and before[1] == pipe.age_std_
    assert np.array_equal(before[2], pipe.knots_)
    assert np.array_equal(before[3], pipe.nl_mean_) and np.array_equal(before[4], pipe.nl_std_)
    assert before[5] == pipe.days_sym_mean_ and before[6] == pipe.days_sym_std_
    assert before[7] == pipe.feature_names_
    assert (pipe.n_doses_mean_, pipe.n_doses_std_) == (fitted_doses[0], fitted_doses[1])


def test_knots_at_train_quantiles_and_spline_linear_beyond_last_knot():
    train = _frame(3000, 2)
    pipe = FeaturePipeline().fit(train)
    expected = np.quantile(train["age"], [0.05, 0.275, 0.5, 0.725, 0.95])
    assert np.allclose(pipe.knots_, expected)
    a = pipe.knots_[-1] + np.array([1.0, 2.0, 3.0])
    terms = _rcs_terms(a, pipe.knots_)
    assert np.allclose(terms[2] - 2 * terms[1] + terms[0], 0, atol=1e-9)


def test_save_and_load_roundtrip(tmp_path):
    pipe = FeaturePipeline().fit(_frame(1000, 3))
    pipe.save(tmp_path / "p.joblib")
    other = FeaturePipeline.load(tmp_path / "p.joblib")
    df = _frame(100, 4)
    assert np.array_equal(pipe.transform(df).to_numpy(), other.transform(df).to_numpy())


def test_missing_binary_becomes_unknown_not_yes():
    train = _frame(1000, 0)
    pipe = FeaturePipeline().fit(train)
    new = _frame(5, 1)
    new["FEBRE"] = [np.nan, 1, 2, 9, np.nan]
    new["sex"] = [np.nan, 1, 2, 9, 1]
    x = pipe.transform(new)
    assert x["FEBRE_unk"].tolist() == [1, 0, 0, 1, 1]
    assert x["FEBRE_yes"].tolist() == [0, 1, 0, 0, 0]
    assert x["sex_unk"].tolist() == [1, 0, 0, 1, 0]


def test_std_uses_ddof_zero():
    train = _frame(500, 7)
    pipe = FeaturePipeline().fit(train)
    assert np.isclose(pipe.age_std_, train["age"].to_numpy().std(ddof=0))
    assert np.isclose(pipe.n_doses_std_, train["n_doses"].to_numpy().std(ddof=0))


def test_covid_vaccine_is_binary_without_unknown_column():
    pipe = FeaturePipeline().fit(_frame(1000, 0))
    assert "VACINA_COV_yes" in pipe.feature_names_
    assert not any(
        c.startswith("vacina_cov") and c != "VACINA_COV_yes" for c in pipe.feature_names_
    )
    assert "VACINA_COV_unk" not in pipe.transform(_frame(10, 1)).columns


def test_discarded_dose_counts_are_forbidden_sources():
    from sobrevida.data.features import is_forbidden

    assert is_forbidden("n_doses_discarded_late")
    assert is_forbidden("n_doses_discarded_early")
