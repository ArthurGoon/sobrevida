# Study design

Definitions and protocol of the study. The section names are the ones the source files cite. The protocol was not registered in advance. The test set is reported in several analyses (main comparison, ablations, sensitivity) and is never used to choose a model, a hyperparameter or a seed.

## Cohort

Unit: one SRAG notification in SIVEP-Gripe. The cohort year is the year of the file (epidemiological year of symptom onset).

Inclusion, in this order (the pipeline writes the count after each step to `results/tables/cohort_flow.csv`):

1. Files 2020, 2021, 2022, 2023 and 2024. The 2022 file is processed but kept out of training and testing; it is used only for the optional conformal recalibration.
2. `HOSPITAL = 1` and `DT_INTERNA` filled in.
3. Adults: `TP_IDADE = 3` and `18 <= NU_IDADE_N <= 110`. In 2023 and 2024 paediatric SRAG (RSV) dominates; mixing children in would change the question.
4. Coherent dates: `0 <= DT_INTERNA - DT_SIN_PRI <= 30` days.
5. Known outcome: `EVOLUCAO in (1, 2, 3)`, `DT_EVOLUCA` filled in and `DT_EVOLUCA >= DT_INTERNA`. Admissions with an unknown outcome or without its date (10.8% to 12.5% per year of the adults with coherent dates) are dropped, and the excluded share is reported as a limitation.
6. Exact duplicates of `NU_NOTIFIC` within a year: keep the first one and report how many.

Time zero: `DT_INTERNA`. Time: `los = DT_EVOLUCA - DT_INTERNA` in whole days and `time = los + 0.5` (the event happens during the day; this avoids time zero).

Outcomes (competing risks):

- `event = 1`: in-hospital death from any cause (`EVOLUCAO` 2 or 3).
- `event = 2`: discharge (`EVOLUCAO` 1).
- `event = 0`: administrative censoring. If `time > TAU = 60`, then `time = 60` and `event = 0`. This is the only censoring in the cohort.

Main estimand: the cumulative incidence of in-hospital death `F1(t | x) = P(T <= t, cause = death | x)` at 7, 14, 28 and 60 days. Secondary: `F2(t | x)` (discharge), shown in the app.

### The subdistribution data set

Since all censoring is administrative at `TAU`, the censoring survival function is `G(t) = 1` for `t < TAU`. The Fine-Gray risk set (patients discharged stay "at risk" until the end of follow-up with weight `G(t)/G(T_i) = 1`) is then exactly the data set in which discharge becomes censoring at `TAU`:

```
time_sd  = time if event == 1, else TAU
event_sd = 1    if event == 1, else 0
```

Consequences used throughout:

- Fine-Gray is a Cox model on this data set (exactly, not as an approximation).
- Kaplan-Meier on this data set equals 1 minus the Aalen-Johansen estimate for death.
- Any single-event model trained on it (RSF, DeepSurv, logistic hazard) estimates `1 - F1(t | x)` directly.
- C-index, Brier score, IBS and time-dependent AUC computed on it are the competing-risk versions (Wolbers; Graf and Schoemaker Brier with G = 1).

`to_subdistribution(time, event, tau)` lives in `sobrevida.data.cohort` and has its own test (Kaplan-Meier on the transformed data matches the lifelines Aalen-Johansen estimate).

## Predictors

The same matrix `X` for every model, built by `sobrevida.data.features`, with every transformation (means, standard deviations, spline knots) fitted on the training split only. The inputs are meant to be known at admission. Two groups of fields are completed later in the source: vaccination, which follows the rule below, and `NOSOCOMIAL`, which may be filled in during the stay and is covered by a sensitivity analysis.

- Age: standardized, plus a restricted cubic spline basis (4 degrees of freedom, knots at training quantiles), so the Cox models are not tied to linearity.
- Sex, race, zone (urban, rural, periurban) and macro-region of the hospital (from `SG_UF_INTE`, falling back to `SG_UF_NOT`), each with an unknown level.
- Days from symptom onset to admission (0 to 30), standardized.
- Symptoms: `FEBRE, TOSSE, GARGANTA, DISPNEIA, DESC_RESP, SATURACAO, DIARREIA, VOMITO, DOR_ABD, FADIGA, PERD_OLFT, PERD_PALA`.
- Risk factors: `CARDIOPATI, HEMATOLOGI, SIND_DOWN, HEPATICA, ASMA, DIABETES, NEUROLOGIC, PNEUMOPATI, IMUNODEPRE, RENAL, OBESIDADE, PUERPERA`, pregnancy (`CS_GESTANT` 1 to 4) and `NOSOCOMIAL`.
- Binary SIVEP fields (1 yes, 2 no, 9 or empty unknown) become two indicators, `_yes` and `_unk` (reference: no).

### Vaccination rule

The vaccine fields are completed after the admission, by linkage with the national vaccination register, so they can contain doses given after discharge. Only doses that were already protecting the patient when the illness began count:

- A covid dose is valid only if its date (`DOSE_1_COV, DOSE_2_COV, DOSE_REF, DOSE_2REF`) is between 2021-01-17 (start of vaccination in Brazil) and 14 days before `DT_SIN_PRI`. `n_doses` counts valid doses (0 to 4).
- Covid status is yes if `n_doses >= 1` and no otherwise. The raw field `VACINA_COV` and doses dated after symptom onset are never used. Cost: vaccinated people without a recorded date count as unvaccinated. Among patients flagged as vaccinated, the share without any date is similar for deaths and discharges (8.3% and 9.5% in 2021, 0.7% and 0.8% in 2023, `results/tables/vaccine_dates_by_outcome.csv`). People missing from the vaccination register altogether cannot be seen in these data, so a dependence on the outcome is not ruled out.
- Flu vaccine: yes only if `VACINA = 1` and `DT_UT_DOSE` is empty or not after `DT_SIN_PRI`.
- `results/tables/vaccine_lethality.csv` shows lethality by vaccine status and age band per year, as a check of the rule.

### Forbidden fields

Post-admission or period information is never a predictor: `UTI, DT_ENTUTI, DT_SAIDUTI, SUPORT_VEN, CLASSI_FIN, CRITERIO`, every `PCR_*`, `AN_*`, `RES_*`, `POS_*`, `RAIOX_*`, `TOMO_*`, `ANTIVIRAL`, `TRAT_COV`, `EVOLUCAO`, `DT_EVOLUCA`, `DT_ENCERRA`, `DT_DIGITA`, the year, the week and any date. A test checks that no column of `X` comes from this list.

## Splits

Global seed `SEED = 2026` (`sobrevida.config`).

- Training pool: the 2020 and 2021 cohort (about 2.2 million). A sample of 150,000 rows stratified by year and event, split into `train` (100,000), `val` (25,000, early stopping and hyperparameters) and `calib` (25,000, conformal calibration). A test checks that they are disjoint.
- Test: the full 2023 and 2024 cohort (194,612). Never used for fitting, hyperparameter choice, standardization or early stopping.
- `gap2022`: a sample of 25,000 from 2022, only for the optional conformal recalibration.
- Files in `data/processed/` (not versioned): `cohort.parquet` and `splits/{train,val,calib,test,gap2022}.parquet` with the transformed `X` plus `time`, `event`, `year`, `age` and `region`.

## Ablations, uncertainty and interpretation

**Ablations** (`sobrevida.ablations`, 3 seeds each, mean and standard deviation, evaluated on validation and test):

- Depth: 1 to 4 hidden layers (DeepSurv and logistic hazard).
- Number of time intervals: 10, 20, 30 and 60 (logistic hazard and DeepHit).
- Ranking loss: DeepHit `alpha` in 0.2, 0.5 and 0.8 with sigma 0.1 and 1, plus `alpha = 1` (no ranking term).

**Robustness** (`sobrevida.robustness`):

- Seeds: each network is trained with seeds 0 to 9 at the hyperparameters chosen on validation. No seed is selected and all are reported (`results/tables/seed_runs.csv`). The app, the calibration curves, the conformal bound and SHAP need one fitted model each, and use the saved one (seed 2026).
- Clustering: patients of the same city share hospitals and recording habits, so a second bootstrap resamples whole municipalities of admission (200 resamples).
- Network minus Fine-Gray: mean over seeds, with variance `sd_seed^2 / 10 + se_cluster^2`.
- Sensitivity: Fine-Gray and DeepHit (seeds 0 to 9) are also fitted without `NOSOCOMIAL`, which may be filled in after admission, and without any vaccine variable, because the linkage may record fewer dates for people who died.

**Checks** (`sobrevida.checks`, none of them used to choose a model):

- Period: Fine-Gray trained on 2023 and 2024 with folds by municipality, to separate the part of the fall in C that comes from the patients from the part that comes from old training data.
- Training sample: Fine-Gray, Cox and the three networks trained again on ten new draws of 100,000 admissions of 2020 and 2021, with one network seed per draw. Model minus Fine-Gray: mean over draws, with variance `sd_draw^2 / 10 + se_cluster^2`. The conclusions rest on this comparison, because seeds alone do not show how much the result depends on the admissions drawn for training. The Random Survival Forest was not repeated.
- Penalty: Fine-Gray with four ridge penalties.

**Public page** (`docs/`): Fine-Gray and the saved DeepHit run in the browser from `docs/dados.json`, written by `scripts/build_page.py`. The file holds coefficients, network weights and aggregates of the test set, and no patient record. The last scene counts the two gains in extra pairs per 1,000, from `d.ganhos`. Predictions above 80% are not shown as a number, because only 189 of the 194,612 test patients are there and the model overestimates their risk. A test compares the browser curves with the Python ones.

**Conformal lower bound** (`sobrevida.conformal`), following Candes, Lei and Ren (2023). Target `min(T_death, TAU)`, with `T_death` infinite for patients discharged. With all censoring administrative at `TAU`, the censoring weights are 1 and the method is one-sided split conformal on a target observed for everyone. Base predictor: the `alpha` quantile of the model, `q(x) = inf{t : F1(t | x) >= alpha}` (or `TAU` if never reached). Score `q(x) - T`; bound `L(x) = q(x)` minus the corrected quantile of the scores on `calib`. Target coverage 90%. Coverage is reported on the test set, overall and by age band and region, with a Mondrian version by age band and an optional recalibration on `gap2022`. A unit test checks coverage within 1.5 points of 90% on synthetic data without shift.

**Interpretation** (`sobrevida.explain`): SHAP of `F1(28)` for DeepHit and Fine-Gray on 500 test patients with a background of 200 training rows, compared with the Fine-Gray coefficients. Proportional hazards: scaled Schoenfeld residual tests (lifelines) for Fine-Gray and the cause-specific Cox model of death on a 20,000-row subsample, with the time-varying log hazard ratio of the worst variables.

## Compute

Developed on a shared laptop CPU (4 cores, 6 GB of RAM). Heavy steps run with 2 threads (`OMP_NUM_THREADS=2` and `config.TORCH_THREADS`). The Makefile variable `HEAVY` can prefix them with a lock command to serialize them with other jobs.
