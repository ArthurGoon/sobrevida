| Model | Harrell C | Uno C | IBS | AUC 7d | AUC 14d | AUC 28d | ICI 28d |
|---|---|---|---|---|---|---|---|
| Null (Aalen-Johansen) | 0.500 [0.500, 0.500] | 0.500 [0.500, 0.500] | 0.185 [0.182, 0.186] | 0.500 [0.500, 0.500] | 0.500 [0.500, 0.500] | 0.500 [0.500, 0.500] | 0.008 [0.004, 0.011] |
| Cox (cause-specific) | 0.695 [0.691, 0.700] | 0.695 [0.691, 0.700] | 0.162 [0.160, 0.164] | 0.708 [0.700, 0.716] | 0.721 [0.714, 0.728] | 0.726 [0.720, 0.732] | 0.013 [0.010, 0.019] |
| Fine-Gray | 0.695 [0.691, 0.700] | 0.695 [0.691, 0.700] | 0.162 [0.160, 0.164] | 0.710 [0.702, 0.718] | 0.721 [0.715, 0.729] | 0.726 [0.720, 0.732] | 0.019 [0.015, 0.024] |
| Random Survival Forest | 0.695 [0.690, 0.699] | 0.695 [0.690, 0.699] | 0.162 [0.160, 0.164] | 0.714 [0.706, 0.723] | 0.722 [0.715, 0.729] | 0.724 [0.719, 0.730] | 0.010 [0.009, 0.017] |
| DeepSurv | 0.704 [0.700, 0.709] | 0.704 [0.700, 0.709] | 0.160 [0.158, 0.162] | 0.722 [0.714, 0.730] | 0.732 [0.726, 0.739] | 0.735 [0.730, 0.741] | 0.009 [0.007, 0.016] |
| DeepHit | 0.705 [0.700, 0.710] | 0.705 [0.700, 0.710] | 0.159 [0.157, 0.161] | 0.727 [0.720, 0.736] | 0.733 [0.727, 0.740] | 0.736 [0.731, 0.742] | 0.009 [0.007, 0.015] |
| Logistic hazard | 0.704 [0.699, 0.709] | 0.704 [0.699, 0.709] | 0.160 [0.158, 0.162] | 0.726 [0.718, 0.734] | 0.733 [0.727, 0.740] | 0.735 [0.730, 0.741] | 0.012 [0.011, 0.019] |

Validation 2020 and 2021 (in distribution). Intervals: 95% percentile bootstrap, 200 resamples of the 25,000 validation rows. The validation set was used for tuning and early stopping of every model and to choose the DeepHit configuration by IBS, so the DeepHit validation numbers are slightly optimistic. The best network and the best classical model were chosen by validation Uno C, but the differences within each group are far smaller than the interval widths, so the choice is within the noise.
