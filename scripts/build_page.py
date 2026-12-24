"""Write docs/dados.json, everything the public page needs. No patient record goes into it.

Usage:  PYTHONPATH=src .venv/bin/python scripts/build_page.py

The file holds the coefficients of Fine-Gray, the weights of the saved DeepHit, the parameters of
the feature pipeline, aggregates of the test set (observed deaths by band of predicted risk and by age) and
the comparison tables. It also holds the predictions made here for a few made-up patients, so that
`tests/page.test.mjs` can check that the browser code gives the same curves as the Python code.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.data.features import SOURCE_COLUMNS, FeaturePipeline
from sobrevida.metrics import aalen_johansen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "dados.json"
GRID = np.asarray(config.GRID, dtype=float)
# Bands of predicted 28-day risk. The last one is open: few patients have such a high prediction.
BANDS = (0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.60, 0.70, 0.80, 1.0)
# First age of each group of patients in the first scene. The last one is open.
AGES = (18, *range(25, 101, 5))
MODELS = ("deephit", "deepsurv", "finegray", "coxcs", "loghaz", "rsf")

# Made-up patients: name shown in the page and answers. Everything not listed is "no".
BASE = {
    "age": 60, "sex": 2, "race": 1, "zone": 1, "region": "SE", "days_sym": 5, "n_doses": 0,
    "gestant": 6, "VACINA": 2,
}  # fmt: skip
EXAMPLES = (
    ("Mulher de 72 com doença do coração",
     {"age": 72, "days_sym": 3, "n_doses": 1, "VACINA": 1},
     ("FEBRE", "TOSSE", "DISPNEIA", "SATURACAO", "CARDIOPATI")),
    ("Homem de 45 com obesidade",
     {"age": 45, "sex": 1, "days_sym": 7, "n_doses": 2},
     ("FEBRE", "TOSSE", "DISPNEIA", "OBESIDADE")),
    ("Jovem de 18 sem doença",
     {"age": 18, "days_sym": 3, "n_doses": 2},
     ("FEBRE", "TOSSE")),
    ("Homem de 95 com várias doenças",
     {"age": 95, "sex": 1, "days_sym": 2},
     ("FEBRE", "TOSSE", "GARGANTA", "DISPNEIA", "DESC_RESP", "SATURACAO", "DIARREIA", "VOMITO",
      "DOR_ABD", "FADIGA", "PERD_OLFT", "PERD_PALA", "CARDIOPATI", "HEMATOLOGI", "SIND_DOWN",
      "HEPATICA", "ASMA", "DIABETES", "NEUROLOGIC", "PNEUMOPATI", "IMUNODEPRE", "RENAL",
      "OBESIDADE")),
)  # fmt: skip
# Only for the test: corners of the form.
CORNERS = (
    ({"age": 18, "n_doses": 4, "VACINA": 1, "region": "S", "days_sym": 0}, ()),
    ({"age": 100, "sex": 1, "region": "N", "days_sym": 30, "VACINA": 9},
     ("DISPNEIA", "DESC_RESP", "SATURACAO", "HEPATICA", "IMUNODEPRE", "RENAL", "OBESIDADE")),
    ({"age": 48, "region": "CO", "n_doses": 1, "days_sym": 12}, ("PERD_OLFT", "PERD_PALA")),
    ({"age": 87, "region": "NE", "n_doses": 4, "days_sym": 1}, ("NEUROLOGIC", "PNEUMOPATI")),
)  # fmt: skip


def patient(answers: dict, present: tuple[str, ...]) -> dict:
    row = {c: 2 for c in SOURCE_COLUMNS} | BASE | answers
    row |= dict.fromkeys(present, 1)
    row["covid_vax"] = 1 if row["n_doses"] else 2
    return row


def rounded(x, digits: int):
    return np.round(np.asarray(x, dtype=float), digits).tolist()


def pipeline_params(pipe: FeaturePipeline) -> dict:
    return {
        "variaveis": pipe.feature_names_,
        "nos": pipe.knots_.tolist(),
        "idade": [pipe.age_mean_, pipe.age_std_],
        "curva_media": pipe.nl_mean_.tolist(),
        "curva_desvio": pipe.nl_std_.tolist(),
        "dias": [pipe.days_sym_mean_, pipe.days_sym_std_],
        "doses": [pipe.n_doses_mean_, pipe.n_doses_std_],
    }


def finegray_params(model) -> dict:
    p = model.part_
    if len(p.idx) != len(p.beta):
        raise ValueError("unexpected Fine-Gray part")
    base = p.cumhaz[np.clip(np.searchsorted(p.times, GRID, side="right") - 1, 0, None)]
    return {
        "posicao": p.idx.tolist(),
        "coef": rounded(p.beta, 7),
        "media": rounded(p.mean, 7),
        "base": rounded(np.where(GRID >= p.times[0], base, 0.0), 8),
    }


def deephit_params(model) -> dict:
    """Weights of the network, with each batch normalisation written as ``scale * x + shift``."""
    s = {k: v.numpy().astype(float) for k, v in model.net_.state_dict().items()}
    layers = []
    for i in range(model.depth):
        k = f"mlp.net.{i}."
        scale = s[k + "batch_norm.weight"] / np.sqrt(s[k + "batch_norm.running_var"] + 1e-5)
        shift = s[k + "batch_norm.bias"] - s[k + "batch_norm.running_mean"] * scale
        layers.append(
            {
                "w": rounded(s[k + "linear.weight"], 5),
                "b": rounded(s[k + "linear.bias"], 5),
                "escala": rounded(scale, 5),
                "desloca": rounded(shift, 5),
            }
        )
    k = f"mlp.net.{model.depth}."
    layers.append({"w": rounded(s[k + "weight"], 5), "b": rounded(s[k + "bias"], 5)})
    return {"camadas": layers, "cortes": model.cuts_.tolist()}


def observed_bands(pred28: np.ndarray, time: np.ndarray, event: np.ndarray) -> list[dict]:
    """Observed deaths over the stay for test patients in each band of predicted risk."""
    out = []
    band = np.clip(np.digitize(pred28, BANDS) - 1, 0, len(BANDS) - 2)
    for k in range(len(BANDS) - 1):
        m = band == k
        out.append(
            {
                "de": BANDS[k],
                "ate": BANDS[k + 1],
                "n": int(m.sum()),
                "curva": rounded(aalen_johansen(time[m], event[m], GRID), 4),
            }
        )
    return out


def observed_ages(age: np.ndarray, time: np.ndarray, event: np.ndarray) -> list[dict]:
    """Observed 28-day deaths of test patients in each age group, whatever their condition."""
    out = []
    group = np.digitize(age, AGES) - 1
    for k, first in enumerate(AGES):
        m = group == k
        dead = aalen_johansen(time[m], event[m], np.asarray([config.CALIB_TIME], dtype=float))
        out.append({"de": first, "n": int(m.sum()), "mortes": round(float(dead[0]), 4)})
    return out


def comparison() -> list[dict]:
    """Test metrics per model and differences to Fine-Gray, over ten training samples.

    The Random Survival Forest has one fit, on the original sample.
    """
    t = config.TABLES
    runs = pd.read_csv(t / "check_samples.csv").set_index(["model", "sample"])
    diffs = pd.read_csv(t / "samples_vs_finegray.csv").set_index(["model", "metric"])
    single = pd.read_csv(t / "cluster_differences.csv").set_index(["model", "metric"])
    forest = pd.read_csv(t / "model_comparison.csv", keep_default_na=False).set_index("model")
    out = []
    for m in MODELS:
        row: dict = {"modelo": m}
        for name, key in (("c", "uno_c"), ("semana", "auc_7"), ("erro", "ici")):
            if m == "rsf":
                row[name] = round(float(forest.loc[m, key]), 6)
                d, runs_diff = single.loc[(m, key), ["diff", "lo", "hi"]], []
            else:
                row[name] = round(float(runs.loc[m, key].mean()), 6)
                d = None if m == "finegray" else diffs.loc[(m, key), ["mean_diff", "lo", "hi"]]
                runs_diff = [] if d is None else runs.loc[m, key] - runs.loc["finegray", key]
            row[f"{name}_dif"] = None if d is None else rounded(d.to_numpy(dtype=float), 6)
            row[f"{name}_treinos"] = rounded(runs_diff, 6)
        out.append(row)
    return out


def gains() -> list[dict]:
    """Extra pairs in the right order, against the Fine-Gray of 2020 and 2021, with 95% limits."""
    net = pd.read_csv(config.TABLES / "samples_vs_finegray.csv").set_index(["model", "metric"])
    net = net.loc[("deephit", "uno_c"), ["mean_diff", "lo", "hi"]].to_numpy(dtype=float)
    new = pd.read_csv(config.TABLES / "check_period.csv").iloc[0]
    new = -new[["uno_c_change_model", "uno_c_change_model_hi", "uno_c_change_model_lo"]]
    return [
        {"nome": "rede", "ganho": rounded(net, 6)},
        {"nome": "recente", "ganho": rounded(new.to_numpy(dtype=float), 6)},
    ]


def periods() -> list[dict]:
    """Expected and observed deaths by tenth of the patients, for the three fits of the check."""
    deciles = pd.read_csv(config.TABLES / "check_period_deciles.csv")
    errors = pd.read_csv(config.TABLES / "check_period.csv").set_index("fit")["ici"]
    return [
        {
            "erro": round(float(errors[fit]), 4),
            "grupos": rounded(deciles.loc[deciles["fit"] == fit, ["mean_pred", "obs"]], 4),
        }
        for fit in errors.index
    ]


def error_range() -> list[float]:
    """Smallest and largest Fine-Gray error over the ten other training samples."""
    runs = pd.read_csv(config.TABLES / "check_samples.csv")
    error = runs.loc[runs["model"] == "finegray", "ici"]
    return rounded([error.min(), error.max()], 4)


def build() -> dict:
    from sobrevida.data.splits import load_split
    from sobrevida.evaluate import get_predictions, load_trained

    pipe = FeaturePipeline.load(ROOT / "app" / "assets" / "feature_pipeline.joblib")
    fg, dh = load_trained("finegray"), load_trained("deephit")
    j = int(np.flatnonzero(GRID == config.CALIB_TIME)[0])
    _, t, e, meta = load_split("test")
    test28 = get_predictions("test", "finegray")[:, j].astype(float)

    cases = [(n, patient(a, p)) for n, a, p in EXAMPLES]
    cases += [("", patient(a, p)) for a, p in CORNERS]
    x = pipe.transform(pd.DataFrame([row for _, row in cases])).to_numpy(dtype=np.float32)
    curves = {"finegray": fg.predict_cif(x, GRID), "deephit": dh.predict_cif(x, GRID)}
    return {
        "dias": GRID.astype(int).tolist(),
        "entrada": pipeline_params(pipe),
        "finegray": finegray_params(fg),
        "deephit": deephit_params(dh),
        "observado": observed_bands(test28, t, e),
        "idades": observed_ages(meta["age"].to_numpy(), t, e),
        "n_teste": len(t),
        "periodos": periods(),
        "erro_amostras": error_range(),
        "comparacao": comparison(),
        "ganhos": gains(),
        "exemplos": [
            {"nome": n, "respostas": row, **{m: rounded(c[i], 6) for m, c in curves.items()}}
            for i, (n, row) in enumerate(cases)
        ],
    }


def main() -> None:
    text = json.dumps(build(), ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(text + "\n", encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(text) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
