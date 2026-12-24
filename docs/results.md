# Detailed results

Every number with three or more decimals below is checked against the table cited next to it (`make report`). Test set: the 194,612 admissions of 2023 and 2024. The definitions are in [design.md](design.md).

How to read the metrics:

- **Uno C-index:** share of pairs of patients ranked in the right order of risk (0.5 is chance). Harrell C agrees with it to three decimals, because no one is censored before day 60.
- **IBS and Brier score:** squared error of the predicted probability of death, over days 1 to 59 or at one day. Lower is better.
- **AUC at 7 and 28 days:** separation between patients who have died by that day and the others.
- **Calibration error:** mean absolute difference between predicted and observed 28-day risk of death over ten groups of predicted risk. The tables call it `ici`.

## 1. Models on the test set

From `results/tables/model_comparison.csv`. Networks: mean ± standard deviation over ten training seeds. The other models are one fit each.

| Model | Uno C | IBS | Brier 7d | Brier 14d | AUC 7d | AUC 28d | Calibration error |
|---|---|---|---|---|---|---|---|
| DeepHit | 0.666 ± 0.003 | 0.152 ± 0.001 | 0.099 ± 0.001 | 0.139 ± 0.001 | 0.677 ± 0.003 | 0.689 ± 0.004 | 0.062 ± 0.008 |
| DeepSurv | 0.661 ± 0.003 | 0.151 ± 0.000 | 0.097 ± 0.000 | 0.137 ± 0.000 | 0.661 ± 0.003 | 0.683 ± 0.003 | 0.055 ± 0.006 |
| Logistic hazard | 0.651 ± 0.003 | 0.152 ± 0.001 | 0.097 ± 0.000 | 0.138 ± 0.001 | 0.667 ± 0.003 | 0.672 ± 0.004 | 0.055 ± 0.008 |
| Fine-Gray | 0.659 | 0.151 | 0.097 | 0.137 | 0.658 | 0.681 | 0.060 |
| Cox (cause-specific) | 0.657 | 0.152 | 0.097 | 0.138 | 0.655 | 0.679 | 0.061 |
| Random Survival Forest | 0.650 | 0.161 | 0.100 | 0.144 | 0.658 | 0.671 | 0.110 |
| No covariates (Aalen-Johansen) | 0.500 | 0.162 | 0.101 | 0.145 | 0.500 | 0.500 | 0.065 |

## 2. Differences against Fine-Gray

Networks (`results/tables/network_vs_finegray.csv`): mean over ten seeds, with a 95% interval that adds the variation between seeds to the sampling of the test set by municipality (1,613 of them). For IBS, Brier and calibration error, negative is better.

| Network | Uno C | IBS | Brier 7d | Brier 14d | AUC 7d | AUC 28d | Calibration error |
|---|---|---|---|---|---|---|---|
| DeepHit | +0.0069 [+0.0037, +0.0101] | +0.0001 [-0.0009, +0.0011] | +0.0012 [+0.0004, +0.0021] | +0.0012 [+0.0003, +0.0021] | +0.0182 [+0.0124, +0.0240] | +0.0071 [+0.0037, +0.0106] | +0.0022 [-0.0076, +0.0119] |
| DeepSurv | +0.0014 [-0.0014, +0.0042] | -0.0003 [-0.0012, +0.0005] | -0.0001 [-0.0004, +0.0002] | -0.0003 [-0.0009, +0.0004] | +0.0025 [-0.0008, +0.0057] | +0.0012 [-0.0019, +0.0043] | -0.0050 [-0.0127, +0.0027] |
| Logistic hazard | -0.0080 [-0.0116, -0.0045] | +0.0005 [-0.0015, +0.0025] | -0.0000 [-0.0005, +0.0004] | +0.0006 [-0.0005, +0.0018] | +0.0091 [+0.0025, +0.0157] | -0.0092 [-0.0132, -0.0053] | -0.0052 [-0.0225, +0.0120] |

Classical models (`results/tables/cluster_differences.csv`): one fit each, 95% interval of the bootstrap by municipality.

| Model | Uno C | IBS | Brier 7d | Brier 14d | AUC 7d | AUC 28d | Calibration error |
|---|---|---|---|---|---|---|---|
| Cox (cause-specific) | -0.0023 [-0.0029, -0.0016] | +0.0006 [+0.0004, +0.0008] | +0.0000 [-0.0001, +0.0002] | +0.0004 [+0.0001, +0.0005] | -0.0035 [-0.0053, -0.0015] | -0.0023 [-0.0029, -0.0016] | +0.0011 [+0.0004, +0.0021] |
| Random Survival Forest | -0.0097 [-0.0135, -0.0047] | +0.0092 [+0.0066, +0.0117] | +0.0022 [+0.0011, +0.0032] | +0.0066 [+0.0045, +0.0086] | -0.0007 [-0.0069, +0.0078] | -0.0104 [-0.0143, -0.0052] | +0.0505 [+0.0469, +0.0536] |

These tables hold for one draw of the 100,000 training admissions. Section 5 repeats the comparison on ten other draws, and there the lead of DeepHit in Uno C cannot be told apart from zero. What the two tables show for this draw:

- **DeepHit ranks patients slightly better.** It is above Fine-Gray in Uno C in all ten seeds, and in AUC at 7 and 28 days as well. Its probabilities are slightly worse at 7 and 14 days, also in all ten seeds. IBS and calibration error show no clear difference.
- **DeepSurv is not distinguishable from Fine-Gray** in any of the seven metrics. The calibration error is lower in seven of ten seeds, but the interval includes zero.
- **The logistic hazard ranks patients worse overall.** It is better at 7 days and worse at 28.
- **The Random Survival Forest is the worst calibrated model**, worse than predicting the same curve for everyone.
- There is no correction for the number of comparisons, so intervals that barely exclude zero deserve caution.

## 3. From 2020 and 2021 to 2023 and 2024

From `results/tables/model_comparison.csv`. Validation patients come from the training years.

| Model | Uno C validation | Uno C test | Change | Calibration error validation | Calibration error test |
|---|---|---|---|---|---|
| DeepHit | 0.704 | 0.666 | -0.038 | 0.009 | 0.062 |
| DeepSurv | 0.704 | 0.661 | -0.043 | 0.009 | 0.055 |
| Logistic hazard | 0.703 | 0.651 | -0.051 | 0.012 | 0.055 |
| Fine-Gray | 0.695 | 0.659 | -0.036 | 0.019 | 0.060 |
| Cox (cause-specific) | 0.695 | 0.657 | -0.038 | 0.013 | 0.061 |
| Random Survival Forest | 0.695 | 0.650 | -0.045 | 0.010 | 0.110 |
| No covariates | 0.500 | 0.500 | +0.000 | 0.008 | 0.065 |

- Every model loses more Uno C between the two periods than separates any two models on the test set.
- On validation the three networks are above the three classical models. On the test set only DeepHit stays ahead, and by less than the difference between training draws allows to confirm (section 5).
- Lethality fell from about 32% to 25%, so models trained on the earlier years tend to predict too much death. Only DeepHit does so strongly at 7 days: its predicted 7-day risk is 0.028 above the observed one on average, against 0.008 for Fine-Gray, 0.004 for DeepSurv and 0.002 for the logistic hazard.
- No model was recalibrated for the new period.

### How much of the fall belongs to the model

The patients changed too: the median age was 63 and 58 in 2020 and 2021, and 70 and 69 in 2023 and 2024, and patients who are more alike are harder to rank. To separate the two effects, Fine-Gray was also trained on the test years, with 100,000 admissions per fold and five folds that never split a municipality, and scored on the municipalities left out (`results/tables/check_period.csv`).

| Fine-Gray trained on | Scored on | Uno C | AUC 28d | Calibration error |
|---|---|---|---|---|
| 2020 and 2021 | 2020 and 2021 (validation) | 0.695 | 0.726 | 0.019 |
| 2020 and 2021 | 2023 and 2024 (test) | 0.659 | 0.681 | 0.060 |
| 2023 and 2024 | 2023 and 2024, other municipalities | 0.686 | 0.710 | 0.010 |

- Of the 0.036 lost in Uno C, 0.009 is also lost by the model trained on recent data, so it comes from the patients. The other 0.027 [0.020, 0.033] comes from the age of the training data (interval by municipality, for these fits).
- No network comes close to that gain over Fine-Gray, in section 2 or in the ten draws of section 5. Recent data matter more than the choice between these models.
- The recent model learns the effect of three and four vaccine doses, which the older data cannot show. It is scored in the same years it was trained on, so it measures the cost of old training data and not the performance to expect in a following year.

The ten groups behind the three calibration errors above, drawn in the public page: `results/tables/check_period_deciles.csv`. Calibration curves: [calibration_deciles.png](../results/figures/calibration_deciles.png). Cumulative incidence: [cif_observed_vs_predicted.png](../results/figures/cif_observed_vs_predicted.png). Results by year, age band and region for the saved models: `results/tables/by_subgroup.csv`.

## 4. Sensitivity to two fields completed after admission

The nosocomial infection field may be filled in during the stay, and the vaccine fields come from a later linkage. Fine-Gray and DeepHit (ten seeds) were therefore also fitted without each group. The table shows DeepHit minus Fine-Gray in each version (`results/tables/sensitivity_vs_finegray.csv`). The part of the interval due to the test sample is the one estimated for the complete models.

| Inputs | Uno C | IBS | Brier 7d | AUC 7d | Calibration error |
|---|---|---|---|---|---|
| All | +0.0069 [+0.0037, +0.0101] | +0.0001 [-0.0009, +0.0011] | +0.0012 [+0.0004, +0.0021] | +0.0182 [+0.0124, +0.0240] | +0.0022 [-0.0076, +0.0119] |
| Without nosocomial infection | +0.0055 [+0.0023, +0.0086] | +0.0005 [-0.0005, +0.0016] | +0.0013 [+0.0004, +0.0021] | +0.0173 [+0.0113, +0.0234] | +0.0038 [-0.0059, +0.0134] |
| Without vaccination | +0.0101 [+0.0074, +0.0128] | +0.0023 [+0.0014, +0.0033] | +0.0024 [+0.0015, +0.0033] | +0.0248 [+0.0191, +0.0304] | +0.0154 [+0.0068, +0.0239] |

- **Neither field explains the difference between the two models.** For this training draw, the Uno C of DeepHit is above Fine-Gray in all ten seeds in the three versions. These fits were not repeated on other draws.
- **Calibration depends on vaccination.** Without it, the calibration error goes from 0.060 to 0.112 for Fine-Gray and from 0.062 to 0.127 for DeepHit (`results/tables/sensitivity_summary.csv`), and DeepHit becomes clearly worse calibrated than Fine-Gray. Part of the fall in lethality between the two periods is carried by the vaccine fields.

## 5. Checks on the comparison with Fine-Gray

**Penalty.** The networks had a hyperparameter search and Fine-Gray kept a fixed ridge penalty of 0.01. Weaker and stronger penalties (0.0001 to 0.05) give a test Uno C between 0.658 and 0.659, so tuning it would not change the comparison (`results/tables/check_penalty.csv`). A weaker penalty would lower its calibration error on the test set from 0.060 to 0.049, with no visible difference in IBS on validation (0.162 in both).

**Training sample.** The ten seeds of section 2 share one draw of 100,000 admissions. Fine-Gray, Cox and the three networks were therefore trained again on ten new draws of the same size from 2020 and 2021, stratified by year and outcome, with one network seed per draw. Within a draw every model sees the same rows. The interval adds the variation between draws to the sampling of the test set by municipality (`results/tables/check_samples.csv` and `results/tables/samples_vs_finegray.csv`).

| Mean over the draws | Uno C | IBS | Brier 7d | AUC 7d | AUC 28d | Calibration error |
|---|---|---|---|---|---|---|
| Fine-Gray | 0.660 | 0.150 | 0.097 | 0.659 | 0.681 | 0.042 |
| DeepHit | 0.661 | 0.150 | 0.098 | 0.673 | 0.683 | 0.046 |
| DeepSurv | 0.657 | 0.150 | 0.098 | 0.657 | 0.678 | 0.041 |
| Logistic hazard | 0.649 | 0.151 | 0.097 | 0.666 | 0.670 | 0.044 |
| Cox (cause-specific) | 0.657 | 0.150 | 0.097 | 0.657 | 0.679 | 0.041 |

| Model minus Fine-Gray | Uno C | IBS | Brier 7d | AUC 7d | AUC 28d | Calibration error |
|---|---|---|---|---|---|---|
| DeepHit | +0.0017 [-0.0016, +0.0051] | +0.0006 [-0.0003, +0.0015] | +0.0006 [-0.0002, +0.0014] | +0.0139 [+0.0077, +0.0200] | +0.0015 [-0.0020, +0.0051] | +0.0043 [-0.0049, +0.0136] |
| DeepSurv | -0.0028 [-0.0080, +0.0025] | +0.0003 [-0.0007, +0.0014] | +0.0002 [-0.0002, +0.0006] | -0.0024 [-0.0083, +0.0034] | -0.0035 [-0.0093, +0.0023] | -0.0013 [-0.0102, +0.0076] |
| Logistic hazard | -0.0103 [-0.0149, -0.0057] | +0.0015 [-0.0005, +0.0035] | -0.0000 [-0.0005, +0.0004] | +0.0070 [-0.0001, +0.0141] | -0.0119 [-0.0170, -0.0067] | +0.0019 [-0.0159, +0.0196] |
| Cox (cause-specific) | -0.0021 [-0.0028, -0.0015] | +0.0003 [+0.0001, +0.0006] | -0.0001 [-0.0002, +0.0001] | -0.0020 [-0.0037, -0.0002] | -0.0022 [-0.0029, -0.0014] | -0.0015 [-0.0034, +0.0004] |

- **No network ranks patients clearly better than Fine-Gray.** DeepHit is above it in Uno C in 6 of the ten draws and DeepSurv in 4. The logistic hazard is below it in all ten, and so is Cox, by a much smaller amount.
- **DeepHit separates early deaths better.** Its AUC at 7 days is higher in all ten draws, 0.673 against 0.659 on average. At 28 days the difference cannot be told apart from zero.
- **No network has clearly better probabilities.** Every interval of IBS, Brier score and calibration error of the networks includes zero.
- **Seeds alone understate the uncertainty.** The difference in Uno C between DeepSurv and Fine-Gray goes from -0.015 to +0.009 depending on the draw. The calibration error of Fine-Gray goes from 0.033 to 0.054, and it is 0.060 for the draw used in the other sections.
- These intervals are the ones that support the conclusions of the study. Sections 1 and 2 describe the draw used by the saved models.

## 6. Ablations

Three seeds per configuration (`results/tables/ablations_summary.md`). Values are configuration means on the test set.

- **Ranking loss.** With sigma 1, DeepHit has a Uno C between 0.664 and 0.669 for every ranking weight, including no ranking term at all. With sigma 0.1 it falls to between 0.643 and 0.657. The ranking term therefore does not improve the ranking of patients here.
- **Bias at 7 days.** With sigma 1, DeepHit overestimates the 7-day incidence at every ranking weight, by 0.023 to 0.035.
- **Depth and number of intervals.** Differences are at most 0.006 in Uno C and 0.003 in IBS, close to the variation between seeds. The interval axis covers about 10 to 30 effective cuts, because repeated quantiles collapse the requested grid.

Figures: [depth](../results/figures/ablation_depth.png), [intervals](../results/figures/ablation_intervals.png), [ranking](../results/figures/ablation_ranking.png), [7-day bias](../results/figures/ablation_ranking_bias7.png).

## 7. Conformal lower bound

From `results/tables/conformal_coverage.csv`, with the saved DeepHit and Fine-Gray models. The bound L is a day before which death is not expected, with a target coverage of 90%, calibrated on 25,000 patients of 2020 and 2021 (Candes, Lei and Ren, 2023).

- Coverage on the test set is 0.917 for Fine-Gray and 0.930 for DeepHit, with a median L of 6.5 and 5.5 days. It is above 90% because lethality fell. The guarantee needs calibration and test patients to be exchangeable, which is not the case here.
- By group, Fine-Gray falls below the target for ages 40 to 59 (0.893) and in the Northeast (0.893). Calibrating separately by age band does not fix it (0.884 for ages 40 to 59).
- The bound says little for many patients: the median L of Fine-Gray is 3.5 days at 80 and over, and above 48 days at 18 to 39. No clinical use is claimed.

Figure: [conformal_coverage.png](../results/figures/conformal_coverage.png).

## 8. Interpretation

From `results/tables/explain_summary.md` and `results/tables/shap_importance.csv`, with the saved DeepHit and Fine-Gray models. SHAP values of the 28-day risk for 500 test patients.

- Age is the most important input in both models (mean absolute SHAP 0.113 for DeepHit and 0.105 for Fine-Gray). The two rankings of inputs are almost the same (Spearman correlation 0.964).
- The number of covid vaccine doses comes second (0.088 and 0.058). Part of this is extrapolation: no training patient has four doses, and about a third of the explained test patients do. It is not an estimate of vaccine effect.
- Proportional hazards holds only approximately: 14 of 75 variables in Fine-Gray and 11 of 75 in the cause-specific Cox have p below 0.05 in the Schoenfeld test, with about 4 expected by chance. After a Bonferroni correction, 3 and 5 remain. The coefficients of fever, obesity and nosocomial infection change most over the stay.

Figures: [shap_importance.png](../results/figures/shap_importance.png), [ph_finegray.png](../results/figures/ph_finegray.png), [ph_coxcs.png](../results/figures/ph_coxcs.png).
