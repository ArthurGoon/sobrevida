"""Sobrevida demo: competing risks curves for a synthetic SRAG inpatient.

Run from the repository root:  PYTHONPATH=src .venv/bin/python app/app.py

At runtime the app reads only saved artifacts: the trained models in `results/models/`, the
fitted feature pipeline in `app/assets/` (copied there by `make app-assets`) and two small
aggregate tables in `results/tables/`. It never opens the raw or processed data folders, and it
never shows a real patient record: every input is a synthetic slider or checkbox value.
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR.parent / "src"))

from sobrevida import config  # noqa: E402
from sobrevida.conformal import ALPHA, lower_bound, quantile_time  # noqa: E402
from sobrevida.data.features import FeaturePipeline  # noqa: E402
from sobrevida.evaluate import best_by_uno, load_trained  # noqa: E402
from sobrevida.models import registry  # noqa: E402
from sobrevida.plots import COLORS, STYLES  # noqa: E402

PIPELINE_ASSET = APP_DIR / "assets" / "feature_pipeline.joblib"
MODEL_NAMES = ("finegray", "coxcs", "rsf", "deepsurv", "deephit", "loghaz")
TABLE_DAYS = (7, 14, 28, 59)  # day 59 is the last grid day; the horizon TAU is 60
GRID = np.asarray(config.GRID, dtype=float)

REGIONS = {
    "North": "N",
    "Northeast": "NE",
    "Center-West": "CO",
    "Southeast": "SE",
    "South": "S",
}
SEXES = {"Female": 2, "Male": 1}
SYMPTOMS = {
    "Fever": "FEBRE",
    "Cough": "TOSSE",
    "Sore throat": "GARGANTA",
    "Dyspnea": "DISPNEIA",
    "Respiratory distress": "DESC_RESP",
    "Low oxygen saturation": "SATURACAO",
    "Diarrhea": "DIARREIA",
    "Vomiting": "VOMITO",
    "Abdominal pain": "DOR_ABD",
    "Fatigue": "FADIGA",
    "Loss of smell": "PERD_OLFT",
    "Loss of taste": "PERD_PALA",
}
COMORBIDITIES = {
    "Heart disease": "CARDIOPATI",
    "Blood disorder": "HEMATOLOGI",
    "Down syndrome": "SIND_DOWN",
    "Liver disease": "HEPATICA",
    "Asthma": "ASMA",
    "Diabetes": "DIABETES",
    "Neurological disease": "NEUROLOGIC",
    "Other lung disease": "PNEUMOPATI",
    "Immunosuppression": "IMUNODEPRE",
    "Kidney disease": "RENAL",
    "Obesity": "OBESIDADE",
    "Postpartum": "PUERPERA",
}
FLU_CODES = {"Yes": 1, "No": 2, "Unknown": 9}
DEFAULTS = {
    "age": 65,
    "sex": "Female",
    "region": "Southeast",
    "days_sym": 7,
    "symptoms": ["Cough", "Dyspnea", "Low oxygen saturation"],
    "comorbidities": [],
    "covid_doses": 2,
    "flu_vax": "No",
}

NOTE = (
    "**Research demo, not a clinical tool.** Models were trained on SIVEP-Gripe records "
    "(OpenDataSUS, severe acute respiratory illness hospitalizations in Brazil) from 2020 and "
    "2021. The patient below is synthetic; no real record is shown or stored."
)
DOSE_NOTE = (
    "Covid doses count valid doses before symptom onset. In the 2020 and 2021 training data "
    "3 doses is very rare and 4 never occurs, so predictions at 3 doses rest on thin support."
)


class Assets:
    """Everything loaded once at startup."""

    def __init__(self) -> None:
        self.pipeline = FeaturePipeline.load(PIPELINE_ASSET)
        self.models = {name: load_trained(name) for name in MODEL_NAMES}
        val = pd.read_csv(config.TABLES / "in_distribution.csv", keep_default_na=False)
        val = val[val["split"] == "val"]
        self.best = best_by_uno(val, MODEL_NAMES)
        cov = pd.read_csv(config.TABLES / "conformal_coverage.csv", keep_default_na=False)
        mask = (
            (cov["model"] == self.best)
            & (cov["variant"] == "marginal")
            & (cov["group_var"] == "all")
        )
        row = cov[mask]
        if len(row) != 1:
            raise ValueError(f"expected one marginal row for {self.best}, got {len(row)}")
        self.offset_days = float(row.iloc[0]["offset_days"])
        self.test_coverage = float(row.iloc[0]["coverage"])
        self.alpha = float(row.iloc[0]["alpha"]) if "alpha" in row.columns else ALPHA


@lru_cache(maxsize=1)
def get_assets() -> Assets:
    return Assets()


def build_patient(
    age: float,
    sex: str,
    region: str,
    days_sym: float,
    symptoms: list[str],
    comorbidities: list[str],
    covid_doses: int,
    flu_vax: str,
) -> pd.DataFrame:
    """One row with the raw columns that `FeaturePipeline.source_columns` expects.

    The pipeline consumes the derived `n_doses` (valid doses before symptom onset) and
    `covid_vax` (1 if any valid dose, else 2), so no dates are needed. Fields the app does not
    ask about get a neutral value: white race and urban zone (the reference levels), no
    pregnancy, not nosocomial.
    """
    n_doses = int(covid_doses)
    row = {
        "age": float(age),
        "sex": SEXES[sex],
        "race": 1,
        "zone": 1,
        "region": REGIONS[region],
        "days_sym": float(days_sym),
        "n_doses": n_doses,
        "covid_vax": 1 if n_doses >= 1 else 2,
        "gestant": 6,
        "NOSOCOMIAL": 2,
        "VACINA": FLU_CODES[flu_vax],
    }
    for label, col in SYMPTOMS.items():
        row[col] = 1 if label in symptoms else 2
    for label, col in COMORBIDITIES.items():
        row[col] = 1 if label in comorbidities else 2
    if sex == "Male":  # postpartum does not apply
        row["PUERPERA"] = 2
    df = pd.DataFrame([row])
    missing = set(FeaturePipeline.source_columns) - set(df.columns)
    if missing:
        raise ValueError(f"missing source columns: {sorted(missing)}")
    return df[list(FeaturePipeline.source_columns)]


def predict(
    age,
    sex,
    region,
    days_sym,
    symptoms,
    comorbidities,
    covid_doses,
    flu_vax,
    assets: Assets | None = None,
) -> dict:
    """Predict for one synthetic patient.

    Returns F1 (death) for the 6 models on the day grid, F2 (discharge) for the models that
    estimate it, and the conformal lower bound `L` of the best model.
    """
    a = assets or get_assets()
    X = a.pipeline.transform(
        build_patient(age, sex, region, days_sym, symptoms, comorbidities, covid_doses, flu_vax)
    ).to_numpy(dtype=np.float32)
    f1, f2 = {}, {}
    for name, model in a.models.items():
        f1[name] = np.asarray(model.predict_cif(X, GRID))[0].astype(float)
        dis = model.predict_cif_discharge(X, GRID)
        if dis is not None:
            f2[name] = np.asarray(dis)[0].astype(float)
    q = quantile_time(f1[a.best][None, :], GRID, a.alpha)
    lower = float(lower_bound(q, a.offset_days)[0])
    return {"grid": GRID, "f1": f1, "f2": f2, "q": float(q[0]), "lower": lower, "best": a.best}


# short names keep the table readable on a 375 px screen
SHORT_NAMES = {
    "coxcs": "Cox CS",
    "finegray": "Fine-Gray",
    "rsf": "RSF",
    "deepsurv": "DeepSurv",
    "deephit": "DeepHit",
    "loghaz": "LogHaz",
}


# compact F1 table so it fits a 375 px screen (passed to launch(), Gradio 6)
CSS = (
    "#f1-table table {font-size: 12px; table-layout: fixed; width: 100%;} "
    "#f1-table th, #f1-table td {padding: 2px 4px; min-width: 0;}"
)


def f1_table(result: dict) -> pd.DataFrame:
    idx = {int(t): i for i, t in enumerate(result["grid"])}
    rows = []
    for name in MODEL_NAMES:
        row = {"Model": SHORT_NAMES.get(name, name)}
        for d in TABLE_DAYS:
            row[f"d{d}"] = f"{100 * result['f1'][name][idx[d]]:.1f}"
        rows.append(row)
    return pd.DataFrame(rows)


def _style_axes(ax, ylabel: str, curves: dict) -> None:
    """The y axis fits the curves (at least 0 to 0.4), so close models can be told apart."""
    peak = max(float(np.max(c)) for c in curves.values())
    ax.set_xlabel("Days since admission")
    ax.set_ylabel(ylabel)
    ax.set_xlim(0, config.TAU)
    ax.set_ylim(0, min(1.0, max(0.4, np.ceil(12 * peak) / 10)))
    ax.grid(alpha=0.3)


def plot_f1(result: dict):
    fig, ax = plt.subplots(figsize=(6, 4.6), dpi=100)
    for name in MODEL_NAMES:
        ax.plot(
            result["grid"],
            result["f1"][name],
            color=COLORS[name],
            ls=STYLES[name],
            lw=2.2 if name == result["best"] else 1.6,
            label=registry.DISPLAY_NAMES[name],
        )
    lower = result["lower"]
    if lower > 0:
        ax.axvspan(0, lower, color="#999999", alpha=0.18, lw=0)
        ax.axvline(lower, color="#444444", lw=1.2, ls=(0, (4, 3)))
    _style_axes(ax, "Death, F1(t)", result["f1"])
    ax.text(
        min(lower + 0.8, config.TAU - 22),
        0.96 * ax.get_ylim()[1],
        f"Conformal bound L = {lower:.1f} d",
        fontsize=8,
        va="top",
        color="#333333",
    )
    ax.set_title("In-hospital death (shaded: before the lower bound L)", fontsize=10)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=8, frameon=False)
    fig.tight_layout()
    return fig


def plot_f2(result: dict):
    fig, ax = plt.subplots(figsize=(6, 4.0), dpi=100)
    for name, curve in result["f2"].items():
        ax.plot(
            result["grid"],
            curve,
            color=COLORS[name],
            ls=STYLES[name],
            lw=1.8,
            label=registry.DISPLAY_NAMES[name],
        )
    _style_axes(ax, "Discharge, F2(t)", result["f2"])
    ax.set_title("Discharge (only models that estimate it)", fontsize=10)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=8, frameon=False)
    fig.tight_layout()
    return fig


def bound_text(result: dict, a: Assets) -> str:
    lower = result["lower"]
    name = registry.DISPLAY_NAMES[result["best"]]
    level = round(100 * (1 - a.alpha))
    caveat = (
        f"In the 2023 and 2024 test data the coverage was {100 * a.test_coverage:.1f}%. "
        "It is not guaranteed under a change of regime."
    )
    if lower <= 0:
        head = (
            f"**Conformal lower bound ({name}): L = 0 days.** "
            "There is no usable bound for this patient."
        )
    else:
        head = (
            f"**Conformal lower bound ({name}): L = {lower:.1f} days.** Across the 2020 and "
            f"2021 calibration patients, bounds built this way held (no in-hospital death "
            f"before L) for {level}% of them. This is an average over patients, not a promise "
            "for this one."
        )
    return f"{head}\n\n{caveat}"


def run(age, sex, region, days_sym, symptoms, comorbidities, covid_doses, flu_vax):
    a = get_assets()
    res = predict(age, sex, region, days_sym, symptoms, comorbidities, covid_doses, flu_vax, a)
    fig1, fig2 = plot_f1(res), plot_f2(res)
    plt.close(fig1)
    plt.close(fig2)
    return fig1, fig2, f1_table(res), bound_text(res, a)


def build_ui():
    import gradio as gr

    with gr.Blocks(title="Sobrevida: SRAG survival models") as demo:
        gr.Markdown("# Sobrevida: death and discharge risk for a synthetic SRAG inpatient")
        gr.Markdown(NOTE)
        with gr.Row():
            with gr.Column(scale=1, min_width=300):
                age = gr.Slider(18, 100, value=DEFAULTS["age"], step=1, label="Age (years)")
                sex = gr.Radio(list(SEXES), value=DEFAULTS["sex"], label="Sex")
                region = gr.Dropdown(list(REGIONS), value=DEFAULTS["region"], label="Macro-region")
                days_sym = gr.Slider(
                    0,
                    30,
                    value=DEFAULTS["days_sym"],
                    step=1,
                    label="Days from symptoms to admission",
                )
                symptoms = gr.CheckboxGroup(
                    list(SYMPTOMS), value=DEFAULTS["symptoms"], label="Symptoms"
                )
                comorb = gr.CheckboxGroup(
                    list(COMORBIDITIES), value=DEFAULTS["comorbidities"], label="Comorbidities"
                )
                doses = gr.Radio(
                    [0, 1, 2, 3],
                    value=DEFAULTS["covid_doses"],
                    label="Covid-19 vaccine doses before symptoms",
                )
                gr.Markdown(DOSE_NOTE)
                flu = gr.Radio(list(FLU_CODES), value=DEFAULTS["flu_vax"], label="Flu vaccine")
                go = gr.Button("Predict", variant="primary")
            with gr.Column(scale=2, min_width=300):
                bound = gr.Markdown()
                plot1 = gr.Plot(label="Death")
                table = gr.Dataframe(
                    label="F1(t): probability (%) of in-hospital death by day d (d59 is the last "
                    "grid day before the 60 day horizon). RSF: random survival forest; LogHaz: "
                    "logistic hazard; Cox CS: cause-specific Cox.",
                    interactive=False,
                    wrap=True,
                    column_widths=["28%", "18%", "18%", "18%", "18%"],
                    elem_id="f1-table",
                )
                plot2 = gr.Plot(label="Discharge")
        inputs = [age, sex, region, days_sym, symptoms, comorb, doses, flu]
        outputs = [plot1, plot2, table, bound]
        go.click(run, inputs, outputs)
        demo.load(run, inputs, outputs)
    return demo


def server_address() -> tuple[str, int]:
    """HOST and PORT win; otherwise the address a host such as HF Spaces sets for Gradio."""
    host = os.environ.get("HOST") or os.environ.get("GRADIO_SERVER_NAME") or "127.0.0.1"
    port = os.environ.get("PORT") or os.environ.get("GRADIO_SERVER_PORT") or 7860
    return host, int(port)


def main() -> None:
    import torch

    torch.set_num_threads(int(os.environ.get("SOBREVIDA_TORCH_THREADS", config.TORCH_THREADS)))
    get_assets()  # load models once, before serving
    host, port = server_address()
    build_ui().launch(server_name=host, server_port=port, css=CSS)


if __name__ == "__main__":
    main()
