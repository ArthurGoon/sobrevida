"""App tests: patient construction, prediction shapes and ranges, and no access to data/."""

import builtins
import importlib.util
import io
from pathlib import Path

import numpy as np
import pytest

from sobrevida import config

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app" / "app.py"
needs_artifacts = pytest.mark.skipif(
    not (ROOT / "app" / "assets" / "feature_pipeline.joblib").exists()
    or not (config.MODELS_DIR / "rsf.joblib").exists(),
    reason="trained models or app pipeline asset missing",
)

PATIENTS = [
    dict(age=65, sex="Female", region="Southeast", days_sym=7,
         symptoms=["Cough", "Dyspnea", "Low oxygen saturation"], comorbidities=[],
         covid_doses=2, flu_vax="No"),
    dict(age=88, sex="Male", region="Northeast", days_sym=2,
         symptoms=["Dyspnea", "Respiratory distress"],
         comorbidities=["Heart disease", "Diabetes", "Kidney disease"],
         covid_doses=0, flu_vax="Unknown"),
    dict(age=22, sex="Female", region="South", days_sym=12, symptoms=["Fever"],
         comorbidities=["Asthma"], covid_doses=3, flu_vax="Yes"),
]  # fmt: skip


@pytest.fixture(scope="module")
def app():
    spec = importlib.util.spec_from_file_location("sobrevida_app", APP_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def loaded(app):
    """Load the assets once while recording every file opened (to prove data/ stays closed)."""
    opened = []
    real_open, real_io_open = builtins.open, io.open

    def spy(file, *a, **k):
        opened.append(str(file))
        return real_open(file, *a, **k)

    def spy_io(file, *a, **k):
        opened.append(str(file))
        return real_io_open(file, *a, **k)

    builtins.open, io.open = spy, spy_io
    try:
        app.get_assets.cache_clear()
        assets = app.get_assets()
        results = [app.predict(**p, assets=assets) for p in PATIENTS]
    finally:
        builtins.open, io.open = real_open, real_io_open
    return assets, results, opened


def test_source_never_mentions_data_dirs():
    text = APP_PATH.read_text()
    for banned in ("DATA_RAW", "DATA_PROCESSED", "data/raw", "data/processed", "cohort.parquet"):
        assert banned not in text


def test_build_patient_columns_and_doses(app):
    from sobrevida.data.features import FeaturePipeline

    for doses in (0, 1, 2, 3):
        df = app.build_patient(**dict(PATIENTS[0], covid_doses=doses))
        assert list(df.columns) == list(FeaturePipeline.source_columns)
        assert df.loc[0, "n_doses"] == doses
        assert df.loc[0, "covid_vax"] == (1 if doses >= 1 else 2)
    df = app.build_patient(**PATIENTS[1])
    assert df.loc[0, "DISPNEIA"] == 1 and df.loc[0, "FEBRE"] == 2
    assert df.loc[0, "CARDIOPATI"] == 1 and df.loc[0, "ASMA"] == 2
    assert df.loc[0, "VACINA"] == 9 and df.loc[0, "region"] == "NE" and df.loc[0, "sex"] == 1


@needs_artifacts
def test_pipeline_reproduces_requested_doses(app):
    pipe = app.get_assets().pipeline
    for doses in (0, 1, 2, 3):
        X = pipe.transform(app.build_patient(**dict(PATIENTS[0], covid_doses=doses)))
        back = float(X["n_doses_z"].iloc[0]) * pipe.n_doses_std_ + pipe.n_doses_mean_
        assert back == pytest.approx(doses, abs=1e-4)
        assert float(X["VACINA_COV_yes"].iloc[0]) == (1.0 if doses >= 1 else 0.0)


@needs_artifacts
def test_predict_three_patients(loaded):
    assets, results, _ = loaded
    assert len(results) == 3
    for res in results:
        assert set(res["f1"]) == set(assets.models)
        for name, curve in res["f1"].items():
            assert curve.shape == (len(config.GRID),), name
            assert np.all(np.isfinite(curve)) and curve.min() >= -1e-9 and curve.max() <= 1 + 1e-9
            assert np.all(np.diff(curve) >= -1e-7), name
        assert res["f2"], "at least one model estimates discharge"
        for name, curve in res["f2"].items():
            assert curve.shape == (len(config.GRID),), name
            assert curve.min() >= -1e-9 and curve.max() <= 1 + 1e-9
            assert np.all(np.diff(curve) >= -1e-7), name
            # death and discharge are competing: together they cannot exceed 1
            assert np.all(curve + res["f1"][name] <= 1 + 1e-4), name
        assert 0.0 <= res["lower"] <= config.TAU
    # the older, sicker patient has higher 28 day mortality than the young one (best model)
    i28 = list(config.GRID).index(28.0)
    best = results[0]["best"]
    assert results[1]["f1"][best][i28] > results[2]["f1"][best][i28]


@needs_artifacts
def test_best_model_and_offset_come_from_tables(loaded):
    assets, _, _ = loaded
    assert assets.best in assets.models
    assert assets.offset_days >= 0
    assert 0.5 < assets.test_coverage <= 1


@needs_artifacts
def test_app_opens_nothing_under_data(loaded):
    _, _, opened = loaded
    data_dir = str(ROOT / "data")
    bad = [f for f in opened if str(Path(f).absolute()).startswith(data_dir)]
    assert bad == []


@needs_artifacts
def test_table_and_text(app, loaded):
    assets, results, _ = loaded
    table = app.f1_table(results[0])
    assert list(table.columns) == ["Model", "d7", "d14", "d28", "d59"]
    assert len(table) == 6
    text = app.bound_text(results[0], assets)
    assert f"{100 * assets.test_coverage:.1f}%" in text
    assert not any(ch in text for ch in map(chr, (0x2014, 0x2013)))


@needs_artifacts
def test_plots_render(app, loaded):
    import matplotlib.pyplot as plt

    for res in loaded[1]:
        for fig in (app.plot_f1(res), app.plot_f2(res)):
            assert fig.axes
            plt.close(fig)
