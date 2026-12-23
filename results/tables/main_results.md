| Model | Harrell C | Uno C | IBS | AUC 7d | AUC 14d | AUC 28d | ICI 28d |
|---|---|---|---|---|---|---|---|
| Null (Aalen-Johansen) | 0.500 [0.500, 0.500] | 0.500 [0.500, 0.500] | 0.162 [0.161, 0.163] | 0.500 [0.500, 0.500] | 0.500 [0.500, 0.500] | 0.500 [0.500, 0.500] | 0.065 [0.063, 0.067] |
| Cox (cause-specific) | 0.657 [0.655, 0.659] | 0.657 [0.655, 0.659] | 0.152 [0.151, 0.153] | 0.655 [0.651, 0.658] | 0.672 [0.669, 0.675] | 0.679 [0.676, 0.682] | 0.061 [0.059, 0.063] |
| Fine-Gray | 0.659 [0.657, 0.662] | 0.659 [0.657, 0.662] | 0.151 [0.151, 0.152] | 0.658 [0.655, 0.662] | 0.675 [0.671, 0.677] | 0.681 [0.679, 0.684] | 0.060 [0.058, 0.061] |
| Random Survival Forest | 0.650 [0.647, 0.652] | 0.650 [0.647, 0.652] | 0.161 [0.160, 0.161] | 0.658 [0.655, 0.661] | 0.667 [0.664, 0.670] | 0.671 [0.668, 0.673] | 0.110 [0.108, 0.112] |
| DeepSurv | 0.655 [0.653, 0.658] | 0.655 [0.653, 0.658] | 0.151 [0.150, 0.152] | 0.653 [0.650, 0.657] | 0.670 [0.666, 0.673] | 0.677 [0.674, 0.679] | 0.049 [0.048, 0.051] |
| DeepHit | 0.666 [0.664, 0.668] | 0.666 [0.664, 0.668] | 0.152 [0.151, 0.152] | 0.676 [0.672, 0.679] | 0.683 [0.680, 0.687] | 0.688 [0.685, 0.691] | 0.060 [0.059, 0.062] |
| Logistic hazard | 0.654 [0.651, 0.656] | 0.654 [0.651, 0.656] | 0.150 [0.149, 0.151] | 0.674 [0.671, 0.678] | 0.676 [0.673, 0.679] | 0.675 [0.672, 0.677] | 0.042 [0.040, 0.044] |

Intervals: 95% percentile bootstrap, 200 resamples, on the full test set (194,612 admissions). Harrell C and Uno C agree to three decimals because all censoring is administrative at 60 days: the censoring survival G is 1 before 60, so the Uno weights are 1, and the two only differ in deaths at day 59 or later, which the Uno truncation excludes. Networks: the saved models (seed 2026), the ones behind the app, the calibration curves, the conformal bound and SHAP. The comparison between models uses ten seeds per network: see `model_comparison.csv` and `network_vs_finegray.csv`.
