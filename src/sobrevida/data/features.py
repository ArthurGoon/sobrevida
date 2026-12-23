"""Predictor matrix (docs/design.md, Predictors). Everything is fitted on the training split only.

Age: standardized age plus a restricted (natural) cubic spline basis of Harrell with 5 knots at
the 5, 27.5, 50, 72.5 and 95 percent quantiles of the training ages. The basis has 4 degrees of
freedom: the linear term (the standardized age) and 3 nonlinear terms, each standardized with
training mean and standard deviation. It is implemented by hand (not sklearn's SplineTransformer,
which builds B-splines without the linear tail restriction).

Binary SIVEP fields (1 yes, 2 no, 9 or empty unknown) become `<name>_yes` and `<name>_unk`
(reference: no). Categorical fields use fixed category lists with the reference left out.
Columns that are constant in the training data are dropped at `fit`, and the column list is then
frozen, so `transform` returns the same sorted names for any input.
"""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sobrevida.data.cohort import BINARY_COLUMNS

FORBIDDEN_SOURCE_COLUMNS = (
    "UTI", "DT_ENTUTI", "DT_SAIDUTI", "SUPORT_VEN", "CLASSI_FIN", "CRITERIO",
    "ANTIVIRAL", "TRAT_COV", "EVOLUCAO", "DT_EVOLUCA", "DT_ENCERRA", "DT_DIGITA",
    "VACINA_COV", "DOSE_1_COV", "DOSE_2_COV", "DOSE_REF", "DOSE_2REF", "vacina_cov_raw",
    "n_doses_discarded_late", "n_doses_discarded_early",
    "year", "ano", "semana", "time", "event", "los",
)  # fmt: skip
FORBIDDEN_PREFIXES = ("PCR_", "AN_", "RES_", "POS_", "RAIOX_", "TOMO_", "DT_", "SEM_")


def is_forbidden(column: str) -> bool:
    """True for post admission fields, the period (year, week) and any date field.

    The raw vaccine fields are forbidden as direct sources: they are completed after the admission.
    The pipeline uses the derived `n_doses` and `covid_vax` (see `sobrevida.data.cohort`).
    """
    return column in FORBIDDEN_SOURCE_COLUMNS or column.startswith(FORBIDDEN_PREFIXES)


AGE_QUANTILES = (0.05, 0.275, 0.5, 0.725, 0.95)
RACE_LEVELS = (2, 3, 4, 5, "unk")  # reference: 1 (white)
ZONE_LEVELS = (2, 3, "unk")  # reference: 1 (urban)
REGION_LEVELS = ("N", "NE", "CO", "S", "unk")  # reference: SE

SOURCE_COLUMNS = (
    "age",
    "sex",
    "race",
    "zone",
    "region",
    "days_sym",
    "n_doses",
    "covid_vax",
    "gestant",
) + BINARY_COLUMNS


def _num(series: pd.Series) -> np.ndarray:
    """Numeric codes as float with NaN for missing (nullable ints included)."""
    return pd.to_numeric(series, errors="coerce").to_numpy(dtype=float, na_value=np.nan)


def _rcs_terms(age: np.ndarray, knots: np.ndarray) -> np.ndarray:
    """Nonlinear terms of the restricted cubic spline (Harrell), shape (n, len(knots) - 2)."""
    k = knots
    last, prev = k[-1], k[-2]

    def plus3(x):
        return np.maximum(x, 0.0) ** 3

    scale = (last - k[0]) ** 2
    cols = []
    for j in range(len(k) - 2):
        term = (
            plus3(age - k[j])
            - plus3(age - prev) * (last - k[j]) / (last - prev)
            + plus3(age - last) * (prev - k[j]) / (last - prev)
        )
        cols.append(term / scale)
    return np.column_stack(cols)


class FeaturePipeline:
    """Fit on the training split, then `transform` any split without changing parameters."""

    source_columns: tuple[str, ...] = SOURCE_COLUMNS

    def __init__(self) -> None:
        self.fitted = False

    # ---- construction of the raw (untransformed) design -------------------------------
    def _design(self, df: pd.DataFrame) -> pd.DataFrame:
        out: dict[str, np.ndarray] = {}
        age = df["age"].to_numpy(dtype=float)
        out["age"] = age
        out["days_sym"] = df["days_sym"].to_numpy(dtype=float)
        out["n_doses"] = df["n_doses"].to_numpy(dtype=float)

        sex = _num(df["sex"])
        out["sex_M"] = (sex == 1).astype(float)
        out["sex_unk"] = (~np.isin(sex, [1, 2])).astype(float)

        race = _num(df["race"])
        for lvl in RACE_LEVELS:
            m = ~np.isin(race, [1, 2, 3, 4, 5]) if lvl == "unk" else race == lvl
            out[f"race_{lvl}"] = m.astype(float)
        zone = _num(df["zone"])
        for lvl in ZONE_LEVELS:
            m = ~np.isin(zone, [1, 2, 3]) if lvl == "unk" else zone == lvl
            out[f"zone_{lvl}"] = m.astype(float)
        region = df["region"].astype(str).to_numpy()
        for lvl in REGION_LEVELS:
            m = ~np.isin(region, ["N", "NE", "CO", "SE", "S"]) if lvl == "unk" else region == lvl
            out[f"region_{lvl}"] = m.astype(float)

        gest = _num(df["gestant"])
        out["gestant_yes"] = np.isin(gest, [1, 2, 3, 4]).astype(float)
        out["gestant_unk"] = (~np.isin(gest, [1, 2, 3, 4, 5, 6])).astype(float)

        out["VACINA_COV_yes"] = (_num(df["covid_vax"]) == 1).astype(float)

        for col in BINARY_COLUMNS:
            v = _num(df[col])
            out[f"{col}_yes"] = (v == 1).astype(float)
            out[f"{col}_unk"] = (~np.isin(v, [1, 2])).astype(float)
        return pd.DataFrame(out, index=df.index)

    # ---- fit / transform ----------------------------------------------------------------
    def fit(self, df: pd.DataFrame) -> FeaturePipeline:
        d = self._design(df)
        age = d["age"].to_numpy()
        self.knots_ = np.quantile(age, AGE_QUANTILES)
        if np.any(np.diff(self.knots_) <= 0):
            raise ValueError("Age knots are not strictly increasing; check the training data.")
        nl = _rcs_terms(age, self.knots_)
        self.age_mean_, self.age_std_ = float(age.mean()), float(age.std(ddof=0))
        self.nl_mean_, self.nl_std_ = nl.mean(axis=0), nl.std(axis=0, ddof=0)
        for c in ("days_sym", "n_doses"):
            setattr(self, f"{c}_mean_", float(d[c].mean()))
            setattr(self, f"{c}_std_", float(d[c].to_numpy().std(ddof=0)) or 1.0)
        full = self._assemble(d)
        keep = [c for c in full.columns if full[c].std(ddof=0) > 0]
        self.dropped_constant_ = sorted(set(full.columns) - set(keep))
        self.feature_names_ = sorted(keep)
        self.fitted = True
        return self

    def _assemble(self, d: pd.DataFrame) -> pd.DataFrame:
        age = d["age"].to_numpy()
        out = d.drop(columns=["age", "days_sym", "n_doses"]).copy()
        out["age_z"] = (age - self.age_mean_) / self.age_std_
        nl = (_rcs_terms(age, self.knots_) - self.nl_mean_) / self.nl_std_
        for j in range(nl.shape[1]):
            out[f"age_rcs{j + 1}"] = nl[:, j]
        for c in ("days_sym", "n_doses"):
            out[f"{c}_z"] = (d[c].to_numpy() - getattr(self, f"{c}_mean_")) / getattr(
                self, f"{c}_std_"
            )
        return out

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        if not self.fitted:
            raise RuntimeError("FeaturePipeline is not fitted.")
        full = self._assemble(self._design(df))
        return full[self.feature_names_].astype(np.float32)

    # ---- persistence -----------------------------------------------------------------------
    def save(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> FeaturePipeline:
        return joblib.load(path)
