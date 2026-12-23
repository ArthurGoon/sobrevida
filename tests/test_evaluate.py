import numpy as np
import pytest

from sobrevida import config, evaluate, plots
from sobrevida.metrics import harrell_c
from sobrevida.models.classical import FineGray
from sobrevida.synthetic import make_competing_risks


@pytest.fixture(scope="module")
def setup():
    tr = make_competing_risks(n=1500, seed=1)
    te = make_competing_risks(n=1200, seed=2)
    fg = FineGray().fit(tr.X, tr.time, tr.event)
    null = evaluate.NullModel().fit(None, tr.time, tr.event)
    g = evaluate.grid()
    cifs = {
        "null": evaluate.predict_batched(null, te.X, g),
        "finegray": evaluate.predict_batched(fg, te.X, g),
    }
    return tr, te, fg, cifs


def test_null_harrell_is_half(setup):
    _, te, _, cifs = setup
    risk = cifs["null"][:, 27]
    assert abs(harrell_c(te.time, te.event, risk, tau=config.TAU) - 0.5) < 1e-9


def test_bootstrap_tables(setup):
    _, te, _, cifs = setup
    est, reps = evaluate.bootstrap_models(te.time, te.event, cifs, n_boot=4, seed=1)
    table = evaluate.ci_table(est, reps, "test")
    assert set(table["model"]) == {"null", "finegray"}
    for k in evaluate.SUMMARY_KEYS:
        assert {k, f"{k}_lo", f"{k}_hi"} <= set(table.columns)
        assert (table[f"{k}_lo"] <= table[f"{k}_hi"]).all()
    fg = table[table["model"] == "finegray"].iloc[0]
    assert 0.5 < fg["harrell_c"] < 1 and 0 < fg["ibs"] < 0.5 and 0 <= fg["ici"] < 0.5
    diffs = evaluate.diff_table(est, reps, [("finegray", "null")], "test")
    d = diffs[diffs["metric"] == "uno_c"].iloc[0]
    assert d["diff"] == pytest.approx(est["finegray"]["uno_c"] - est["null"]["uno_c"])
    assert d["diff"] > 0
    md = evaluate.to_markdown(table)
    assert "[" in md and "Fine-Gray" in md


def test_subsample_and_plots(setup, tmp_path, monkeypatch):
    tr, te, _, cifs = setup
    year = np.where(np.arange(len(te.time)) % 2, 2023, 2024)
    idx = evaluate.stratified_subsample(year, te.event, 300)
    assert len(idx) == 300 and len(set(idx)) == 300
    est, reps = evaluate.bootstrap_models(te.time, te.event, cifs, n_boot=3, seed=1)
    table = evaluate.ci_table(est, reps, "test")
    cal = evaluate.calibration_table(te.time, te.event, cifs)
    assert len(cal) == 20 and {"mean_pred", "obs", "ici"} <= set(cal.columns)
    monkeypatch.setattr(config, "FIGURES", tmp_path)
    plots.make_all(table, table, cal, cifs, te.time, te.event, tr.time, tr.event, evaluate.grid())
    names = {p.name for p in tmp_path.iterdir()}
    assert {
        "cif_observed_vs_predicted.png",
        "calibration_deciles.png",
        "metrics_forest.png",
        "shift_gap.png",
    } <= names


def test_diff_table_matches_bootstrap_paired_diff(setup):
    from sobrevida.metrics import bootstrap_paired_diff

    _, te, _, cifs = setup
    est, reps = evaluate.bootstrap_models(te.time, te.event, cifs, n_boot=5, seed=7)
    diffs = evaluate.diff_table(est, reps, [("finegray", "null")], "test")
    ref = bootstrap_paired_diff(
        te.time, te.event, cifs["finegray"], cifs["null"], 5, 7, **evaluate.eval_kwargs()
    )
    for k in ("uno_c", "ibs", "ici", "brier_7"):
        d = diffs[diffs["metric"] == k].iloc[0]
        assert (d["diff"], d["lo"], d["hi"]) == pytest.approx(ref[k], abs=1e-10)
