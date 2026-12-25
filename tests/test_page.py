"""The public page repeats the Python models and the result tables."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from sobrevida import config

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "docs" / "dados.json").read_text(encoding="utf-8"))


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_browser_code_gives_the_same_curves():
    cmd = ["node", str(ROOT / "tests" / "page.test.mjs")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_coefficients_and_comparison_come_from_the_tables():
    names = PAGE["entrada"]["variaveis"]
    coef = pd.read_csv(config.TABLES / "finegray_coefficients.csv").set_index("variable")["coef"]
    for i, b in zip(PAGE["finegray"]["posicao"], PAGE["finegray"]["coef"], strict=True):
        assert b == pytest.approx(coef[names[i]], abs=1e-6)
    runs = pd.read_csv(config.TABLES / "check_samples.csv").groupby("model").mean()
    diffs = pd.read_csv(config.TABLES / "samples_vs_finegray.csv").set_index(["model", "metric"])
    for row in PAGE["comparacao"]:
        m = row["modelo"]
        if m == "rsf":
            continue
        assert row["c"] == pytest.approx(runs.loc[m, "uno_c"], abs=1e-6)
        assert row["erro"] == pytest.approx(runs.loc[m, "ici"], abs=1e-6)
        if m != "finegray":
            for name, key in (("c", "uno_c"), ("semana", "auc_7")):
                expected = diffs.loc[(m, key), "mean_diff"]
                assert row[f"{name}_dif"][0] == pytest.approx(expected, abs=1e-6)
            assert len(row["c_treinos"]) == len(row["semana_treinos"]) == 10
    period = pd.read_csv(config.TABLES / "check_period.csv").iloc[0]
    gain = {g["nome"]: g["ganho"] for g in PAGE["ganhos"]}["recente"][0]
    assert gain == pytest.approx(-period["uno_c_change_model"], abs=1e-4)


def test_observed_bands_are_aggregates_of_the_whole_test_set():
    bands = PAGE["observado"]
    assert sum(b["n"] for b in bands) == PAGE["n_teste"] == 194_612
    assert min(b["n"] for b in bands) > 100  # no small groups
    for b in bands:
        assert all(0 <= v <= 1 for v in b["curva"])
        assert all(x <= y for x, y in zip(b["curva"], b["curva"][1:], strict=False))


def test_deaths_by_age_cover_the_whole_test_set():
    groups = PAGE["idades"]
    assert [g["de"] for g in groups] == [18, *range(25, 101, 5)]
    assert sum(g["n"] for g in groups) == PAGE["n_teste"]
    deaths = [g["mortes"] for g in groups]
    assert deaths == sorted(deaths)  # older patients die more, in every group
    assert groups[-1]["n"] == 717 and deaths[-1] == pytest.approx(0.3835, abs=1e-4)


def test_expected_and_observed_by_period_come_from_the_tables():
    period = pd.read_csv(config.TABLES / "check_period.csv")
    deciles = pd.read_csv(config.TABLES / "check_period_deciles.csv")
    assert len(PAGE["periodos"]) == len(period) == 3
    for row, shown in zip(period.itertuples(), PAGE["periodos"], strict=True):
        table = deciles[deciles["fit"] == row.fit]
        assert shown["erro"] == pytest.approx(row.ici, abs=1e-4)
        # the ten groups are the same ones behind the published error
        gap = (table["mean_pred"] - table["obs"]).abs()
        assert (gap * table["n"]).sum() / table["n"].sum() == pytest.approx(row.ici, abs=1e-6)
        for group, (expected, observed) in zip(table.itertuples(), shown["grupos"], strict=True):
            assert expected == pytest.approx(group.mean_pred, abs=1e-4)
            assert observed == pytest.approx(group.obs, abs=1e-4)
    runs = pd.read_csv(config.TABLES / "check_samples.csv")
    error = runs.loc[runs["model"] == "finegray", "ici"]
    assert PAGE["erro_amostras"] == pytest.approx([error.min(), error.max()], abs=1e-4)


def test_preloaded_modules_match_the_imports():
    docs = Path(__file__).resolve().parents[1] / "docs"
    imported = set()
    for file in docs.glob("*.js"):
        code = file.read_text(encoding="utf-8")
        imported |= set(re.findall(r'^import .*?"\./([^"]+)"', code, re.M))
    page = (docs / "index.html").read_text(encoding="utf-8")
    assert set(re.findall(r'rel="modulepreload" href="([^"]+)"', page)) == imported
