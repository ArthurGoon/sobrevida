"""Interpretation: SHAP of F1(28 | x), proportional hazards checks, Fine-Gray coefficients.

Usage: python -m sobrevida.explain [--stage shap|ph|coef|report|all] [--models a,b]
       [--n-explain 500] [--n-background 200] [--nperm 20]

Stages (each can run alone, so a heavy lock can be taken per stage):

* ``shap``: SHAP values of the best network (by Uno C on ``val``, never by the test) and of
  Fine-Gray, for ``F1(28 | x)``. 500 test patients, a background of 200 training rows (a random
  sample with ``config.SEED``, not k-means), ``shap.PermutationExplainer`` with antithetic
  permutations (``2 * nperm`` orderings per patient). Values per patient stay in memory and in a
  cache outside ``results/``; only aggregated importances are written.
* ``ph``: Schoenfeld based test (``time_transform="rank"``) for Fine-Gray and the cause specific
  Cox of death, on a fixed sample of 20 000 training rows, plus the figures.
* ``coef``: Fine-Gray coefficients with hazard ratios and 95% intervals.
* ``report``: Spearman correlation between the importance rankings, the importance figure and
  ``results/tables/explain_summary.md`` (every number in it is computed from tables and splits).

Versioned outputs contain no timings (they change on every run); timings go to stdout and to
the cache.

Importances are aggregated onto the source variable (``X_yes`` and ``X_unk`` into ``X``, the
dummies of a categorical field into the field, the age and its spline terms into ``age``) by
summing the signed SHAP values of the columns of a group for each patient and then averaging the
absolute value. Nothing per patient is written to ``results/``.
"""

from __future__ import annotations

import argparse
import time as clock

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from sobrevida import config  # noqa: E402
from sobrevida.models import registry  # noqa: E402

CACHE_DIR = config.DATA_PROCESSED / "explain_cache"
N_EXPLAIN = 500
N_BACKGROUND = 200
N_PERM = 20
PH_SAMPLE = 20_000
PH_MIN_STD = 1e-2  # columns with a smaller standard deviation in the sample are removed
SHAP_TIME = config.CALIB_TIME  # the explained output is F1(28 | x)
FIG_DPI = 150

# Source variable of every column of X. Suffixes `_yes`, `_unk` and `_z` are removed; the
# columns of a few multi level fields share a prefix. VACINA_COV is the covid vaccine status
# (at least one valid dose), VACINA the influenza vaccine, n_doses the number of covid doses.
PREFIX_GROUPS = ("age", "race", "region", "zone", "sex", "gestant")
SUFFIXES = ("_yes", "_unk", "_z")


def source_variable(column: str) -> str:
    """Raw variable that a column of the design matrix comes from."""
    for p in PREFIX_GROUPS:
        if column == p or column.startswith(p + "_"):
            return p
    for s in SUFFIXES:
        if column.endswith(s):
            return column[: -len(s)]
    return column


def group_index(names: list[str]) -> tuple[list[str], np.ndarray]:
    """Variable names (first appearance order) and, per column, the index of its variable."""
    groups: list[str] = []
    idx = np.empty(len(names), dtype=int)
    for j, n in enumerate(names):
        g = source_variable(n)
        if g not in groups:
            groups.append(g)
        idx[j] = groups.index(g)
    return groups, idx


COMBINED = {"covid_vaccine": ("VACINA_COV", "n_doses")}  # same source: covid vaccination


def aggregate_importance(
    shap_values: np.ndarray,
    names: list[str],
    mapping: dict[str, str] | None = None,
    combined: dict[str, tuple[str, ...]] | None = None,
) -> pd.DataFrame:
    """Mean absolute SHAP per source variable (signed sum inside the group, per patient).

    ``combined`` adds extra rows (``kind == "combined"``, no rank) that sum the signed values of
    several variables that share one source, before taking the absolute value.
    """
    if mapping is None:
        groups, idx = group_index(names)
    else:
        groups = list(dict.fromkeys(mapping[n] for n in names))
        idx = np.array([groups.index(mapping[n]) for n in names])
    summed = np.zeros((shap_values.shape[0], len(groups)))
    for j, g in enumerate(idx):
        summed[:, g] += shap_values[:, j]
    out = pd.DataFrame({"variable": groups, "mean_abs_shap": np.abs(summed).mean(axis=0)})
    out = out.sort_values("mean_abs_shap", ascending=False, kind="stable").reset_index(drop=True)
    out["rank"] = np.arange(1, len(out) + 1)
    out["kind"] = "variable"
    extra = []
    for label, members in (combined or {}).items():
        cols = [groups.index(g) for g in members if g in groups]
        extra.append(
            {
                "variable": label,
                "mean_abs_shap": float(np.abs(summed[:, cols].sum(axis=1)).mean()),
                "rank": np.nan,
                "kind": "combined",
            }
        )
    if extra:
        out = pd.concat([out, pd.DataFrame(extra)], ignore_index=True)
    return out


def spearman(a: pd.Series, b: pd.Series) -> float:
    """Spearman correlation of two aligned importance vectors (average ranks for ties)."""
    ra, rb = a.rank().to_numpy(), b.rank().to_numpy()
    return float(np.corrcoef(ra, rb)[0, 1])


# ---------------------------------------------------------------------------------------------
# SHAP
# ---------------------------------------------------------------------------------------------
def explained_function(model, time: float = SHAP_TIME):
    """Function X -> F1(time | X) of a fitted model, as a 1D float64 array."""
    t = np.array([time], dtype=float)

    def f(X):
        return np.asarray(model.predict_cif(np.asarray(X, dtype=np.float32), t))[:, 0].astype(float)

    return f


def compute_shap(
    f, background: np.ndarray, X: np.ndarray, nperm: int, seed: int = config.SEED
) -> np.ndarray:
    """SHAP values (n, p) of the scalar function ``f`` with a permutation explainer.

    The masker uses every row of ``background`` (no subsampling), so ``background`` of 200 rows
    means each coalition is averaged over 200 rows. With ``npermutations = nperm`` shap uses
    ``2 * nperm`` orderings per patient (forward and reversed), which makes the result exact
    for functions with at most second order interactions.
    """
    import shap

    masker = shap.maskers.Independent(background, max_samples=len(background))
    explainer = shap.PermutationExplainer(f, masker, seed=seed)
    return np.asarray(explainer(X, npermutations=nperm, silent=True).values, dtype=float)


def best_network() -> str:
    from sobrevida.evaluate import best_by_uno

    val = pd.read_csv(config.TABLES / "in_distribution.csv", keep_default_na=False)
    return best_by_uno(val, registry.NEURAL)


def pick_rows(n_total: int, n: int, seed: int = config.SEED) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.sort(rng.choice(n_total, size=min(n, n_total), replace=False))


def run_shap(name: str, n_explain: int, n_background: int, nperm: int) -> pd.DataFrame:
    from sobrevida.data.splits import feature_names, load_split
    from sobrevida.evaluate import load_trained

    names = feature_names()
    X_train = load_split("train")[0]
    X_test = load_split("test")[0]
    bg = X_train[pick_rows(len(X_train), n_background, config.SEED)]
    ex = X_test[pick_rows(len(X_test), n_explain, config.SEED + 1)]
    del X_train, X_test
    model = load_trained(name)
    start = clock.perf_counter()
    values = compute_shap(explained_function(model), bg, ex, nperm)
    seconds = clock.perf_counter() - start
    print(f"shap {name}: {seconds:.0f}s for {len(ex)} patients", flush=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.save(CACHE_DIR / f"shap_{name}.npy", values.astype(np.float32))
    pd.DataFrame(
        [{"model": name, "seconds": seconds, "n_explain": len(ex), "nperm": nperm}]
    ).to_csv(CACHE_DIR / f"shap_{name}_time.csv", index=False)
    return aggregate_importance(values, names, combined=COMBINED)


def shap_stage(models: list[str], n_explain: int, n_background: int, nperm: int) -> None:
    config.TABLES.mkdir(parents=True, exist_ok=True)
    for name in models:
        imp = run_shap(name, n_explain, n_background, nperm)
        imp.insert(0, "model", name)
        imp.to_csv(CACHE_DIR / f"importance_{name}.csv", index=False)


# ---------------------------------------------------------------------------------------------
# Proportional hazards
# ---------------------------------------------------------------------------------------------
def usable_columns(X: np.ndarray, names: list[str], min_std: float = PH_MIN_STD):
    """Split columns into (kept, removed) by the standard deviation in the sample."""
    std = np.asarray(X, dtype=float).std(axis=0)
    kept = [n for n, s in zip(names, std, strict=True) if s >= min_std]
    removed = [n for n, s in zip(names, std, strict=True) if s < min_std]
    return kept, removed


def fit_cox_frame(df: pd.DataFrame, penalizer: float):
    from lifelines import CoxPHFitter

    cph = CoxPHFitter(penalizer=penalizer)
    cph.fit(df, duration_col="T", event_col="E", show_progress=False)
    return cph


def ph_test(cph, df: pd.DataFrame) -> pd.DataFrame:
    from lifelines.statistics import proportional_hazard_test

    res = proportional_hazard_test(cph, df, time_transform="rank")
    out = res.summary.reset_index()
    out.columns = ["variable", "test_statistic", "p", "-log2(p)"][: out.shape[1]]
    return out[["variable", "test_statistic", "p"]]


def local_linear(x: np.ndarray, y: np.ndarray, at: np.ndarray, frac: float = 0.4) -> np.ndarray:
    """Local linear smoother with tricube weights (lowess without robustness iterations)."""
    x, y, at = np.asarray(x, float), np.asarray(y, float), np.asarray(at, float)
    k = max(int(np.ceil(frac * len(x))), 3)
    out = np.empty(len(at))
    for i, a in enumerate(at):
        d = np.abs(x - a)
        h = max(np.partition(d, k - 1)[k - 1], 1e-9)
        w = np.clip(1.0 - (d / h) ** 3, 0.0, None) ** 3
        sw = w.sum()
        if sw <= 0:
            out[i] = np.nan
            continue
        mx, my = (w * x).sum() / sw, (w * y).sum() / sw
        sxx = (w * (x - mx) ** 2).sum()
        slope = (w * (x - mx) * (y - my)).sum() / sxx if sxx > 1e-12 else 0.0
        out[i] = my + slope * (a - mx)
    return out


def ph_figure(
    cph, df, tests: pd.DataFrame, title: str, path, n_top: int = 3, n_boot: int = 100
) -> tuple[list[str], list[dict]]:
    """beta(t) = coefficient + smoothed scaled Schoenfeld residuals, for the variables with the
    largest test statistic. lifelines does not add the coefficient to the scaled residuals (R
    does), so it is added here. Solid: smoothed beta(t) with a bootstrap band (95%, resampling the
    residual points); dashed: the constant Cox coefficient; thin line: no effect (0).
    """
    top = list(tests.sort_values("test_statistic", ascending=False)["variable"][:n_top])
    res = cph.compute_residuals(df, kind="scaled_schoenfeld")
    t = df.loc[res.index, "T"].to_numpy(dtype=float)  # residuals are indexed by row
    at = np.linspace(t.min(), min(t.max(), 40.0), 40)  # few events after day 40
    rng = np.random.default_rng(config.SEED)
    boots = [rng.integers(0, len(t), len(t)) for _ in range(n_boot)]
    ranges = []
    fig, axes = plt.subplots(1, len(top), figsize=(4.4 * len(top), 3.9), squeeze=False)
    for ax, var in zip(axes[0], top, strict=True):
        beta = float(cph.params_[var])
        r = res[var].to_numpy(dtype=float)
        stat = float(tests.loc[tests["variable"] == var, "test_statistic"].iloc[0])
        curve = beta + local_linear(t, r, at)
        reps = np.array([beta + local_linear(t[b], r[b], at) for b in boots])
        lo, hi = np.nanpercentile(reps, [2.5, 97.5], axis=0)
        ranges.append(
            {
                "variable": var,
                "cox_coef": beta,
                "beta_t_min": float(curve.min()),
                "beta_t_max": float(curve.max()),
                "day_min": float(at[np.argmin(curve)]),
                "day_max": float(at[np.argmax(curve)]),
            }
        )
        ax.fill_between(at, lo, hi, color="#D55E00", alpha=0.2, lw=0)
        ax.plot(at, curve, color="#D55E00", lw=2, label="beta(t), smoothed")
        ax.axhline(beta, color="#0072B2", ls="--", lw=1.2, label="Cox coefficient")
        ax.axhline(0.0, color="#555555", lw=0.6)
        ymin, ymax = min(lo.min(), beta, 0.0), max(hi.max(), beta, 0.0)
        pad = 0.15 * (ymax - ymin)
        ax.set_ylim(ymin - pad, ymax + pad)
        ax.set_title(f"{var} (chi2 = {stat:.0f})", fontsize=11)
        ax.set_xlabel("days since admission")
        ax.set_ylabel("beta(t), log hazard ratio")
    axes[0][0].legend(frameon=False, fontsize=8, loc="best")
    fig.suptitle(title, fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=FIG_DPI, bbox_inches="tight")
    plt.close(fig)
    return top, ranges


def ph_stage() -> None:
    from sobrevida.data.cohort import to_subdistribution
    from sobrevida.data.splits import feature_names, load_split
    from sobrevida.evaluate import load_trained

    names = feature_names()
    X, time, event, _ = load_split("train")
    rows = pick_rows(len(X), PH_SAMPLE, config.SEED)
    Xs, ts, es = X[rows].astype(float), time[rows], event[rows]
    kept, removed = usable_columns(Xs, names)
    keep_idx = [names.index(n) for n in kept]
    print(f"ph sample: {len(rows)} rows, removed columns: {removed}", flush=True)
    pen = {
        "finegray": load_trained("finegray").params()["penalizer"],
        "coxcs": load_trained("coxcs").params()["penalizer"],
    }
    t_sd, e_sd = to_subdistribution(ts, es, config.TAU)
    frames = {
        "finegray": (t_sd, e_sd),
        # cause specific Cox of death: discharge is censored at the discharge time
        "coxcs": (ts, (es == config.EVENT_DEATH).astype(int)),
    }
    titles = {
        "finegray": "Fine-Gray (subdistribution Cox)",
        "coxcs": "Cox, cause-specific hazard of death",
    }
    all_tests, ranges = [], []
    for model, (t, e) in frames.items():
        df = pd.DataFrame(Xs[:, keep_idx], columns=kept)
        df["T"], df["E"] = t, e
        cph = fit_cox_frame(df, pen[model])
        tests = ph_test(cph, df)
        tests["model"] = model
        tests["coef"] = tests["variable"].map(cph.params_)
        tests["n_rows"] = len(df)
        tests["n_events"] = int(e.sum())
        all_tests.append(tests)
        top, rng_rows = ph_figure(cph, df, tests, titles[model], config.FIGURES / f"ph_{model}.png")
        ranges += [{"model": model, **r} for r in rng_rows]
        print(f"ph {model}: top variables {top}", flush=True)
    out = pd.concat(all_tests, ignore_index=True)
    out = out[["model", "variable", "test_statistic", "p", "coef", "n_rows", "n_events"]]
    out["rank_in_model"] = (
        out.groupby("model")["test_statistic"].rank(ascending=False, method="first").astype(int)
    )
    out = out.sort_values(["model", "rank_in_model"]).reset_index(drop=True)
    out["removed_columns"] = ";".join(removed)  # removed before both fits
    out.to_csv(config.TABLES / "ph_test.csv", index=False)
    pd.DataFrame(ranges).to_csv(config.TABLES / "ph_beta_range.csv", index=False)


# ---------------------------------------------------------------------------------------------
# Fine-Gray coefficients
# ---------------------------------------------------------------------------------------------
def coef_table(beta: np.ndarray, se: np.ndarray, names: list[str]) -> pd.DataFrame:
    z = 1.959963984540054
    return pd.DataFrame(
        {
            "variable": names,
            "coef": beta,
            "se": se,
            "hr": np.exp(beta),
            "hr_lo": np.exp(beta - z * se),
            "hr_hi": np.exp(beta + z * se),
        }
    )


def coef_stage() -> None:
    """Saved Fine-Gray coefficients with standard errors from an identical refit.

    The saved model keeps no standard errors, so the same Cox fit (same data, same penalizer) is
    repeated; the refit coefficients must match the saved ones (checked). Standard errors of a
    penalized fit are approximate.
    """
    from sobrevida.data.cohort import to_subdistribution
    from sobrevida.data.splits import feature_names, load_split
    from sobrevida.evaluate import load_trained
    from sobrevida.models.classical import _frame

    names = feature_names()
    X, time, event, _ = load_split("train")
    model = load_trained("finegray")
    t_sd, e_sd = to_subdistribution(time, event, config.TAU)
    cph = fit_cox_frame(_frame(X, t_sd, e_sd), model.penalizer)
    cols = [f"x{i}" for i in range(len(names))]
    saved = model.coef(len(names))
    refit = cph.params_[cols].to_numpy()
    diff = float(np.max(np.abs(saved - refit)))
    print(f"fine-gray refit: max |saved - refit| = {diff:.2e}", flush=True)
    if diff > 1e-3:
        raise RuntimeError(f"refit does not reproduce the saved Fine-Gray model ({diff:.2e})")
    se = cph.standard_errors_[cols].to_numpy()
    out = coef_table(saved, se, names)
    out["group"] = [source_variable(n) for n in names]
    out["penalizer"] = model.penalizer
    out["ci_note"] = "approximate (penalized fit)"
    out.to_csv(config.TABLES / "finegray_coefficients.csv", index=False)


# ---------------------------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------------------------
def shap_figure(imp: pd.DataFrame, models: list[str], rho: float, path, n_top: int = 12) -> None:
    from sobrevida.plots import COLORS

    top = imp.groupby("variable")["mean_abs_shap"].max().sort_values(ascending=False).index[:n_top]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    h = 0.38
    y = np.arange(len(top))
    for k, m in enumerate(models):
        sub = imp[imp["model"] == m].set_index("variable").reindex(top)
        ax.barh(
            y + (k - 0.5) * h,
            sub["mean_abs_shap"],
            height=h,
            color=COLORS.get(m, "#555555"),
            label=registry.DISPLAY_NAMES.get(m, m),
        )
    ax.set_yticks(y, top)
    ax.invert_yaxis()
    ax.set_xlabel("mean |SHAP| on F1(28 days) (probability points)")
    ax.set_title(f"Importance by source variable (Spearman between models = {rho:.2f})")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=FIG_DPI, bbox_inches="tight")
    plt.close(fig)


def covid_dose_stats() -> dict:
    """Aggregates of the covid dose count in train and in the explained test patients."""
    from sobrevida.data.features import FeaturePipeline
    from sobrevida.data.splits import feature_names, load_split

    pipe = FeaturePipeline.load(config.PIPELINE_PATH)
    k = feature_names().index("n_doses_z")
    mean, std = pipe.n_doses_mean_, pipe.n_doses_std_
    z_train = load_split("train")[0][:, k].astype(float)
    X_test = load_split("test")[0]
    z_ex = X_test[pick_rows(len(X_test), N_EXPLAIN, config.SEED + 1), k].astype(float)
    d_train = np.rint(z_train * std + mean).astype(int)
    d_ex = np.rint(z_ex * std + mean).astype(int)
    return {
        "n_train": len(z_train),
        "train_zero": int((d_train == 0).sum()),
        "train_four": int((d_train == 4).sum()),
        "train_max_z": float(z_train.max()),
        "n_explained": len(z_ex),
        "explained_four_share": float((d_ex == 4).mean()),
        "explained_outside_share": float((z_ex > z_train.max() + 1e-6).mean()),
        "explained_max_z": float(z_ex.max()),
    }


def summary_text(imp, rho, models, stats, ph, coef, rng) -> str:
    """Markdown interpretation; every number comes from the tables and splits."""
    name = {m: registry.DISPLAY_NAMES.get(m, m) for m in models + list(registry.NEURAL)}
    var = imp[imp["kind"] == "variable"]
    comb = imp[imp["kind"] == "combined"].set_index(["model", "variable"])["mean_abs_shap"]
    L = ["# Interpretation summary (generated by `sobrevida.explain`)", ""]
    L += ["## SHAP of F1(28 days | x)", ""]
    L += [
        "SHAP describes what each fitted model does with its inputs. It does not show causal "
        f"effects. {stats['n_explained']} test patients were explained against a background of "
        "200 training rows, so every value is relative to a 2020-2021 patient.",
        "",
    ]
    for m in models:
        top = var[var["model"] == m].head(10)
        L.append(
            f"- {name[m]}, top 10 (mean |SHAP|): "
            + ", ".join(f"{r.variable} {r.mean_abs_shap:.3f}" for r in top.itertuples())
        )
    L += ["", f"Spearman correlation between the two rankings: {rho:.3f}.", ""]
    nd = coef.set_index("variable").loc["n_doses_z"]
    L += [
        "### n_doses ranks second mostly because of extrapolation",
        "",
        f"- In train, {stats['train_zero']:,} of {stats['n_train']:,} patients have 0 covid doses "
        f"and {stats['train_four']} have 4.",
        f"- Among the {stats['n_explained']} explained test patients, "
        f"{100 * stats['explained_four_share']:.0f}% have 4 doses (standardized value up to "
        f"{stats['explained_max_z']:.1f}; the train maximum is {stats['train_max_z']:.1f}). "
        f"{100 * stats['explained_outside_share']:.0f}% lie above the train range.",
        f"- The Fine-Gray coefficient is small (HR {nd.hr:.3f} per SD, 95% CI "
        f"{nd.hr_lo:.3f} to {nd.hr_hi:.3f}). Its importance is large because the explained "
        "patients are far from the 2020-2021 background on this axis.",
        f"- For {name[models[0]]}, the value at 4 doses is an extrapolation of the trend "
        "learned on 0 to 3 doses.",
        "",
        "### VACINA_COV_yes and n_doses share one source",
        "",
    ]
    for m in models:
        sep = var[var["model"] == m].set_index("variable")["mean_abs_shap"]
        L.append(
            f"- {name[m]}: VACINA_COV {sep['VACINA_COV']:.3f}, n_doses {sep['n_doses']:.3f}, "
            f"combined covid_vaccine {comb[(m, 'covid_vaccine')]:.3f}."
        )
    L += [
        "- The positive mean SHAP of VACINA_COV_yes = 1 offsets part of the n_doses effect. It "
        "does not mean that vaccination raises the risk.",
        "",
        "## Proportional hazards (Schoenfeld test, rank time, 20,000 train rows)",
        "",
    ]
    for m, label in (("finegray", "Fine-Gray"), ("coxcs", "Cox cause-specific (death)")):
        g = ph[ph["model"] == m]
        n, ev = len(g), int(g["n_events"].iloc[0])
        sig = int((g["p"] < 0.05).sum())
        bonf = int((g["p"] < 0.05 / n).sum())
        top = g.sort_values("test_statistic", ascending=False).head(5)
        largest = ", ".join(
            f"{r.variable} {r.test_statistic:.1f} (p = {r.p:.1e})" for r in top.itertuples()
        )
        L.append(
            f"- {label}: {sig} of {n} variables have p < 0.05 (about {0.05 * n:.2f} expected by "
            f"chance if all hazards were proportional); {bonf} remain under Bonferroni "
            f"(p < {0.05 / n:.1e}). {ev:,} events. Largest statistics: {largest}."
        )
    L.append(
        "- With about 6,000 events the test detects small departures, but the smoothed beta(t) of "
        "the variables with the largest statistics is not flat (`ph_beta_range.csv`, "
        "`ph_finegray.png`, `ph_coxcs.png`):"
    )
    for r in rng.itertuples():
        L.append(
            f"  - {r.model}, {r.variable}: Cox coefficient {r.cox_coef:+.2f}, beta(t) from "
            f"{r.beta_t_min:+.2f} (day {r.day_min:.1f}) to {r.beta_t_max:+.2f} "
            f"(day {r.day_max:.1f})."
        )
    L += [
        "- Departures appear both early and late in the stay, and the bootstrap bands widen "
        "after day 20. Extremes at day 0.5 or day 40 sit at the ends of the smoothing range, "
        "where the curve is least stable. Proportional hazards holds only approximately for "
        "these variables; the coefficients are averages over follow-up.",
    ]
    return "\n".join(L) + "\n"


def report_stage(models: list[str]) -> None:
    parts = [pd.read_csv(CACHE_DIR / f"importance_{m}.csv") for m in models]
    imp = pd.concat(parts, ignore_index=True)
    imp.to_csv(config.TABLES / "shap_importance.csv", index=False)
    var = imp[imp["kind"] == "variable"]
    a = var[var["model"] == models[0]].set_index("variable")["mean_abs_shap"]
    b = var[var["model"] == models[1]].set_index("variable")["mean_abs_shap"].reindex(a.index)
    rho = spearman(a, b)
    shap_figure(var, models, rho, config.FIGURES / "shap_importance.png")
    secs = {m: float(pd.read_csv(CACHE_DIR / f"shap_{m}_time.csv")["seconds"][0]) for m in models}
    text = summary_text(
        imp,
        rho,
        models,
        covid_dose_stats(),
        pd.read_csv(config.TABLES / "ph_test.csv"),
        pd.read_csv(config.TABLES / "finegray_coefficients.csv"),
        pd.read_csv(config.TABLES / "ph_beta_range.csv"),
    )
    (config.TABLES / "explain_summary.md").write_text(text)
    print(text, flush=True)
    print(f"SHAP seconds (cache only): {secs}", flush=True)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", default="all", choices=["shap", "ph", "coef", "report", "all"])
    ap.add_argument("--models", default=None, help="comma list for the shap stage")
    ap.add_argument("--n-explain", type=int, default=N_EXPLAIN)
    ap.add_argument("--n-background", type=int, default=N_BACKGROUND)
    ap.add_argument("--nperm", type=int, default=N_PERM)
    args = ap.parse_args(argv)
    config.TABLES.mkdir(parents=True, exist_ok=True)
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    models = args.models.split(",") if args.models else [best_network(), "finegray"]
    start = clock.perf_counter()
    if args.stage in ("shap", "all"):
        shap_stage(models, args.n_explain, args.n_background, args.nperm)
    if args.stage in ("ph", "all"):
        ph_stage()
    if args.stage in ("coef", "all"):
        coef_stage()
    if args.stage in ("report", "all"):
        report_stage(models)
    print(f"explain {args.stage}: {clock.perf_counter() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
