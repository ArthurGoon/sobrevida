# Sobrevida

[![CI](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml/badge.svg)](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml)

**Redes neurais preveem melhor que a estatística clássica quem corre risco de morrer no hospital?** Em internações respiratórias graves no Brasil, uma das três redes testadas ordena melhor os pacientes por risco, com vantagem pequena, e nenhuma acerta claramente mais as probabilidades de óbito.

- **DeepHit** ordena um pouco melhor que o Fine-Gray, o melhor modelo clássico (C de Uno de 0,666 contra 0,659), nas dez sementes de treino. Em troca, erra um pouco mais as probabilidades em 7 e 14 dias.
- **DeepSurv** empata com o Fine-Gray. O **logistic hazard** ordena pior.
- **A mudança de período pesa mais que a escolha do modelo.** De 2020 e 2021 para 2023 e 2024, todos perdem pelo menos 0,036 de C, cerca de cinco vezes a vantagem do DeepHit.

![C de Uno e erro de calibração de cada modelo no teste](results/figures/main_figure.png)

*Teste em 2023 e 2024. Cada ponto é uma semente de treino de uma rede. As barras são intervalos de 95% por bootstrap de municípios.*

**Conclusão.** Neste problema, o Fine-Gray continua uma escolha competitiva: é mais simples, treina em segundos e perde pouco. A rede só se justifica se o objetivo for ordenar pacientes.

## O estudo

**Dados.** Internações de adultos por síndrome respiratória aguda grave no SIVEP-Gripe, base pública do Ministério da Saúde: 2,4 milhões nos quatro anos usados. O desfecho é o óbito no hospital em até 60 dias, com a alta como risco competitivo.

**Treino e teste.** Os modelos aprendem com 100 mil internações de 2020 e 2021 e são testados em todas as de 2023 e 2024, cerca de 195 mil, quando a letalidade já tinha caído de 32% para 25%.

**Modelos.** Três clássicos (Cox, Fine-Gray e Random Survival Forest) contra três redes (DeepSurv, DeepHit e logistic hazard), cada rede com dez sementes.

**Também no projeto.** Limite conformal para o tempo até o óbito, SHAP, teste de riscos proporcionais, testes automatizados e um app local com paciente sintético.

---

# In English

**Do survival neural networks beat classical statistical models on real hospital data?** On adult admissions for severe acute respiratory illness in Brazil, one of the three networks tested ranks patients better, by a small margin, and none gives clearly better probabilities of death. Models are trained on 100,000 admissions of 2020 and 2021 and tested on all 194,612 of 2023 and 2024.

- **DeepHit** ranks patients slightly better than Fine-Gray, the best classical model (Uno C-index 0.666 against 0.659), in all ten training seeds. Its 7 and 14-day probabilities are slightly worse.
- **DeepSurv** cannot be told apart from Fine-Gray. **The logistic hazard network** ranks patients worse overall.
- **The change of period matters more than the choice of model.** From 2020 and 2021 to 2023 and 2024, every model loses at least 0.036 of C-index, about five times the DeepHit advantage.

*Test set, 2023 and 2024. Each dot is one training seed of a network. Bars are 95% intervals from a bootstrap by municipality, for each model alone. Differences between models are measured on the same patients and are more precise than the bars suggest (see Results). Source: `results/tables/seed_runs.csv` and `cluster_bootstrap.csv`; the numbers above are in `model_comparison.csv`.*

## Results

Test set, from `results/tables/model_comparison.csv`. Networks: mean ± standard deviation over ten training seeds.

| Model | Uno C (higher is better) | Integrated Brier score (lower is better) | AUC at 28 days (higher is better) | Calibration error (lower is better) |
|---|---|---|---|---|
| DeepHit | **0.666** ± 0.003 | 0.152 ± 0.001 | **0.689** ± 0.004 | 0.062 ± 0.008 |
| DeepSurv | 0.661 ± 0.003 | 0.151 ± 0.000 | 0.683 ± 0.003 | 0.055 ± 0.006 |
| Logistic hazard | 0.651 ± 0.003 | 0.152 ± 0.001 | 0.672 ± 0.004 | 0.055 ± 0.008 |
| Fine-Gray | 0.659 | 0.151 | 0.681 | 0.060 |
| Cox (cause-specific) | 0.657 | 0.152 | 0.679 | 0.061 |
| Random Survival Forest | 0.650 | 0.161 | 0.671 | 0.110 |
| No covariates | 0.500 | 0.162 | 0.500 | 0.065 |

Bold marks a clear difference in favour of a network against Fine-Gray (`results/tables/network_vs_finegray.csv`, 95% intervals):

- DeepHit: Uno C +0.0069 [+0.0037, +0.0101], AUC at 7 days +0.0182 [+0.0124, +0.0240]. Brier score at 7 days +0.0012 [+0.0004, +0.0021], where positive is worse. Integrated Brier score and calibration error: no clear difference.
- DeepSurv: Uno C +0.0014 [-0.0014, +0.0042]. No metric shows a clear difference.
- Logistic hazard: Uno C -0.0080 [-0.0116, -0.0045]. It is better at 7 days (AUC +0.0091) and worse at 28 (-0.0092).

The DeepHit lead does not depend on the two groups of fields that are completed after admission: it is +0.0055 [+0.0023, +0.0086] without the nosocomial infection field and +0.0101 [+0.0074, +0.0128] without vaccination (`results/tables/sensitivity_vs_finegray.csv`).

All metrics, the change between periods, ablations, conformal bounds and interpretation are in [docs/results.md](docs/results.md).

## Decisions that shape the study

- **Temporal split.** Training uses 2020 and 2021 and the test uses 2023 and 2024, as a model would be used in practice. A random split would hide the change of period.
- **Discharge is a competing event, not censoring.** A discharged patient can no longer die in hospital in that stay. Follow-up is cut at 60 days, which censors under 2% of the patients in each year.
- **Vaccination counts only if it could protect.** Only doses given at least 14 days before the first symptoms count, because the vaccine fields are completed after the admission.
- **Ten seeds per network, none selected.** The variation between seeds is about half the size of the advantage measured for DeepHit, so a single training is not enough to compare models this close.
- **Intervals by municipality.** Patients of the same city share hospitals and recording habits, so the bootstrap resamples whole municipalities.
- **The same 76 inputs for every model**, including a spline of age, so that the classical models are not held back by a linear effect.

Cohort, variables, splits and protocol: [docs/design.md](docs/design.md).

## App

A local Gradio app shows the six models side by side for a synthetic patient, with the conformal lower bound. It is a research demo, not a clinical tool, and it contains no patient records. There is no public deployment yet.

![App with a synthetic patient and the predicted curves of the six models](docs/app.png)

## How to reproduce

Python 3.12, CPU only. Developed on 4 cores and 6 GB of RAM.

```
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
make all          # download, cohort, six models, evaluation, conformal, SHAP (about 1 h 15 min)
make robustness   # ten seeds, bootstrap by municipality, sensitivity (about 40 min; see below)
make report       # main figure and check of the numbers in the text
make app-assets   # once, then `make app` serves the demo at http://127.0.0.1:7860
make test lint
```

`make all` downloads about 300 MB of public files and checks their hashes. `make robustness` keeps the training runs already listed in `results/tables/seed_runs.csv` and `sensitivity_runs.csv`; delete the two files to train the 50 networks again, which takes about two more hours. `make ablations` trains another 63 networks, and `notebooks/` has a Kaggle version of it.

## Repository

```
src/sobrevida/   data pipeline, models, metrics, evaluation, robustness, conformal, SHAP
tests/           data rules, metrics, models, conformal coverage, app, numbers in the text
results/         tables and figures, all generated by the code (aggregates only)
docs/            design.md (protocol) and results.md (detailed results)
app/             Gradio demo
data/            data source, file hashes and field codes (the raw data are not versioned)
notebooks/       ablations on Kaggle
```

## Limitations

- **One data set and one temporal split.** Model quality and change of period cannot be separated, and nothing here shows how the models would do in another country or disease.
- **Training sample.** All models are trained on the same 100,000 admissions out of 2.2 million, to fit the available machine. The networks could gain more than the classical models from more data. This was not tested.
- **Selection.** Admissions with an unknown outcome are dropped (11% to 12% of the adults, depending on the year). Deaths after discharge are not seen. There is no patient identifier, so readmissions count as separate patients.
- **Fields completed after admission.** Vaccinated people without a recorded dose date count as unvaccinated, and the nosocomial infection field may be filled in during the stay. Section 4 of the [detailed results](docs/results.md) measures the effect of both.
- **Calibration in the new period is poor.** Apart from the Random Survival Forest, which is worse, the models are only slightly better than the same curve for everyone. They would need recalibration before any use.
- **The protocol was not registered in advance.** The test set was never used to choose a model, a hyperparameter or a seed, but it is reported in several analyses, without correction for multiple comparisons.
- **Interpretation is descriptive.** SHAP values and coefficients are not causal effects.

## Data source and licence

SIVEP-Gripe, "Banco de dados da SRAG 2019 a 2026", Ministry of Health of Brazil (Datasus), public and anonymised, [CC-BY](https://dadosabertos.saude.gov.br/dataset/srag-2019-a-2026), accessed on 2026-12-06. Details in [data/README.md](data/README.md). Code under the [MIT License](LICENSE).
