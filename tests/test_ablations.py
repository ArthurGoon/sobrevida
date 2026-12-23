"""Ablation runner on synthetic data (quick mode, a few seconds)."""

import numpy as np
import pandas as pd
import pytest

from sobrevida import ablations
from sobrevida.synthetic import make_competing_risks


def _data():
    d = {}
    for name, n, seed in (("train", 1500, 0), ("val", 600, 1), ("test", 600, 2)):
        s = make_competing_risks(n=n, seed=seed, lam1=0.02)
        d[name] = (s.X, s.time, s.event)
    return d


def _kw():
    return {
        "seeds": (0,),
        "quick": True,
        "use_lock": False,
        "fit_kw": {"epochs": 2},
        "log": lambda m: None,
    }


def test_full_grid_is_deduplicated_and_complete():
    cfgs = ablations.build_configs()
    ids = [c["config"] for c in cfgs]
    assert len(ids) == len(set(ids))
    by_model = {m: [c for c in cfgs if c["model"] == m] for m in ablations.MODEL_CLASSES}
    assert {c["params"]["depth"] for c in by_model["deepsurv"]} == {1, 2, 3, 4}
    assert {c["params"]["num_durations"] for c in by_model["deephit"]} >= {10, 20, 30, 60}
    ranking = [c for c in by_model["deephit"] if "ranking" in c["axes"]]
    alphas = sorted(c["params"]["alpha"] for c in ranking)
    # alpha 0.2, 0.5, 0.8 with two sigmas each, alpha 1.0 once
    assert alphas == [0.2, 0.2, 0.5, 0.5, 0.8, 0.8, 1.0]
    assert len(cfgs) == 21


def test_quick_run_resume_and_outputs(tmp_path):
    data = _data()
    csv = tmp_path / "ablations.csv"
    df = ablations.run_all(data, csv, **_kw())
    n_cfg = len(ablations.build_configs(quick=True))
    assert len(df) == n_cfg
    assert df[["config", "seed"]].duplicated().sum() == 0
    for col in ("val_ibs", "test_ibs", "val_ici7", "test_f1_7_bias", "val_harrell_c"):
        assert np.isfinite(df[col]).all()
    assert df["val_ibs"].between(0, 1).all()
    # resume: nothing is retrained
    logs: list[str] = []
    kw = _kw() | {"log": logs.append}
    ablations.run_all(data, csv, **kw)
    assert len(logs) == n_cfg and all("skip" in m for m in logs)
    # outputs
    ablations.write_outputs(tmp_path, tmp_path / "fig")
    md = (tmp_path / "ablations_summary.md").read_text()
    assert "## val" in md and "## test" in md
    assert chr(0x2014) not in md and chr(0x2013) not in md
    for name in ("depth", "intervals", "ranking"):
        assert (tmp_path / "fig" / f"ablation_{name}.png").exists()


def test_val_only_then_test_fills_missing_rows(tmp_path):
    data = _data()
    csv = tmp_path / "a.csv"
    ablations.run_all(data, csv, splits=("val",), **_kw())
    first = pd.read_csv(csv)
    assert "test_ibs" not in first
    df = ablations.run_all(data, csv, splits=("val", "test"), **_kw())
    assert df["test_ibs"].notna().all() and len(df) == len(first)


def test_summary_mean_and_sd():
    df = pd.DataFrame(
        {
            "model": "m",
            "config": "m|x",
            "axes": "depth:1",
            "seed": [0, 1, 2],
            "val_ibs": [0.1, 0.2, 0.3],
            "best_epoch": 5,
            "train_seconds": 1.0,
        }
    )
    s = ablations.summarize(df)
    assert s["val_ibs_mean"].iloc[0] == pytest.approx(0.2)
    assert s["val_ibs_sd"].iloc[0] == pytest.approx(0.1)
    assert s["n_seeds"].iloc[0] == 3


def test_cli_quick_smoke(tmp_path, monkeypatch):
    monkeypatch.setattr(ablations, "load_data", lambda *a, **k: _data())
    monkeypatch.setenv("SOBREVIDA_TORCH_THREADS", "2")
    ablations.main(
        ["--quick", "--no-lock", "--out-dir", str(tmp_path), "--fig-dir", str(tmp_path / "f")]
    )
    assert (tmp_path / "ablations.csv").exists()
    md = (tmp_path / "ablations_summary.md").read_text()
    assert "cuts" in md
    assert (tmp_path / "f" / "ablation_intervals.png").exists()


def test_deepsurv_id_has_no_time_grid():
    ids = [c["config"] for c in ablations.build_configs() if c["model"] == "deepsurv"]
    assert all("num_durations" not in i for i in ids)
