"""Classical competing risks models: cause specific Cox, Fine-Gray and Random Survival Forest.

All three return the cumulative incidence of death F1(t | x). Only the cause specific Cox also
estimates the cumulative incidence of discharge.
"""

from __future__ import annotations

import time as clock

import joblib
import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.data.cohort import to_subdistribution
from sobrevida.models.base import SurvivalModel

CHUNK = 20_000


def _step_eval(grid: np.ndarray, values: np.ndarray, times: np.ndarray) -> np.ndarray:
    """Right continuous step function: values[..., k] holds from grid[k] on, zero before grid[0]."""
    idx = np.searchsorted(grid, np.asarray(times, dtype=float), side="right") - 1
    out = np.take(values, np.clip(idx, 0, None), axis=-1)
    return np.where(idx >= 0, out, 0.0)


def _frame(X: np.ndarray, time: np.ndarray, event: np.ndarray) -> pd.DataFrame:
    cols = [f"x{i}" for i in range(X.shape[1])]
    df = pd.DataFrame(np.asarray(X, dtype=np.float64), columns=cols)
    df["T"] = np.asarray(time, dtype=np.float64)
    df["E"] = np.asarray(event, dtype=int)
    return df


def _fit_cox(df: pd.DataFrame, penalizer: float, dropped: list[str]):
    """Fit a lifelines Cox model. If it fails to converge, drop near constant columns and retry.

    The penalizer is never changed; dropped column names are appended to `dropped`.
    """
    from lifelines import CoxPHFitter
    from lifelines.exceptions import ConvergenceError

    cols = [c for c in df.columns if c not in ("T", "E")]
    try:
        cph = CoxPHFitter(penalizer=penalizer)
        cph.fit(df, duration_col="T", event_col="E", show_progress=False)
        return cph, cols
    except ConvergenceError:
        std = df[cols].std()
        keep = [c for c in cols if std[c] > 1e-2]
        dropped.extend(c for c in cols if c not in keep and c not in dropped)
        cph = CoxPHFitter(penalizer=penalizer)
        cph.fit(df[[*keep, "T", "E"]], duration_col="T", event_col="E", show_progress=False)
        return cph, keep


class _CoxPart:
    """Minimal fitted Cox part: coefficients, centering means and Breslow baseline."""

    def __init__(self, cph, used: list[str]):
        self.idx = np.array([int(c[1:]) for c in used])
        self.beta = cph.params_[used].to_numpy()
        self.mean = cph._norm_mean[used].to_numpy()
        bh = cph.baseline_cumulative_hazard_.iloc[:, 0]
        self.times = bh.index.to_numpy(dtype=float)
        self.cumhaz = bh.to_numpy(dtype=float)

    def lp(self, X: np.ndarray) -> np.ndarray:
        return (np.asarray(X, dtype=np.float64)[:, self.idx] - self.mean) @ self.beta

    def coef(self, n_features: int) -> np.ndarray:
        out = np.zeros(n_features)
        out[self.idx] = self.beta
        return out


class CoxCauseSpecific(SurvivalModel):
    """Two Cox models (death, discharge) with Breslow baselines.

    F1(t) = sum over event times s <= t of S(s-) h1(s) / (h1(s) + h2(s)) * min(h1 + h2, 1),
    with S the product limit of 1 - min(h1 + h2, 1) and h_k(s) = dH0_k(s) exp(x beta_k).
    Without covariates this reproduces Aalen-Johansen.
    """

    name = "coxcs"

    def __init__(self, seed: int = config.SEED, penalizer: float = 0.01):
        self.seed = seed
        self.penalizer = penalizer
        self.dropped_columns_: dict[str, list[str]] = {"death": [], "discharge": []}

    def fit(self, X, time, event, X_val=None, time_val=None, event_val=None):
        self.n_train_ = len(X)
        event = np.asarray(event)
        self.dropped_columns_ = {"death": [], "discharge": []}
        self.parts_: dict[int, _CoxPart] = {}
        for cause, label in ((1, "death"), (2, "discharge")):
            df = _frame(X, time, (event == cause).astype(int))
            cph, used = _fit_cox(df, self.penalizer, self.dropped_columns_[label])
            self.parts_[cause] = _CoxPart(cph, used)
        # common event time grid and Breslow increments of each cause on it
        self.grid_ = np.unique(np.concatenate([p.times for p in self.parts_.values()]))
        self.dh_ = {}
        for cause, p in self.parts_.items():
            full = _step_eval(p.times, p.cumhaz, self.grid_)
            self.dh_[cause] = np.diff(np.concatenate([[0.0], full]))
        return self

    def _cifs(self, X: np.ndarray, times: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        times = np.asarray(times, dtype=float)
        f1 = np.empty((len(X), len(times)))
        f2 = np.empty_like(f1)
        for lo in range(0, len(X), CHUNK):
            xs = X[lo : lo + CHUNK]
            h1 = np.exp(self.parts_[1].lp(xs))[:, None] * self.dh_[1][None, :]
            h2 = np.exp(self.parts_[2].lp(xs))[:, None] * self.dh_[2][None, :]
            htot = h1 + h2
            # product limit form with discrete hazards (riskRegression product.limit = TRUE):
            # S(s) = prod (1 - h), mass leaving at s is S(s-) h split by h1 / htot. Without
            # covariates this equals Aalen-Johansen exactly; F1 + F2 = 1 - S <= 1.
            step = np.minimum(htot, 1.0)
            surv = np.cumprod(1.0 - step, axis=1)
            surv_before = np.concatenate([np.ones((len(xs), 1)), surv[:, :-1]], axis=1)
            leaving = surv_before * step
            share = np.divide(h1, htot, out=np.zeros_like(h1), where=htot > 0)
            c1 = np.cumsum(leaving * share, axis=1)
            c2 = np.cumsum(leaving * (1.0 - share) * (htot > 0), axis=1)
            f1[lo : lo + CHUNK] = np.clip(_step_eval(self.grid_, c1, times), 0, 1)
            f2[lo : lo + CHUNK] = np.clip(_step_eval(self.grid_, c2, times), 0, 1)
        return f1, f2

    def predict_cif(self, X, times):
        return self._cifs(np.asarray(X), times)[0]

    def predict_cif_discharge(self, X, times):
        return self._cifs(np.asarray(X), times)[1]

    def save(self, path):
        joblib.dump(self, path)

    @classmethod
    def load(cls, path):
        return joblib.load(path)

    def params(self):
        return {
            "penalizer": self.penalizer,
            "dropped_columns": self.dropped_columns_,
            "n_features_death": len(self.parts_[1].idx),
            "n_features_discharge": len(self.parts_[2].idx),
        }


class FineGray(SurvivalModel):
    """Cox model on the subdistribution data set: F1 = 1 - exp(-H0*(t) exp(xb))."""

    name = "finegray"

    def __init__(self, seed: int = config.SEED, penalizer: float = 0.01):
        self.seed = seed
        self.penalizer = penalizer
        self.dropped_columns_: list[str] = []

    def fit(self, X, time, event, X_val=None, time_val=None, event_val=None):
        self.n_train_ = len(X)
        self.dropped_columns_ = []
        t_sd, e_sd = to_subdistribution(time, event, config.TAU)
        cph, used = _fit_cox(_frame(X, t_sd, e_sd), self.penalizer, self.dropped_columns_)
        self.part_ = _CoxPart(cph, used)
        return self

    def coef(self, n_features: int) -> np.ndarray:
        """Coefficients in the original column order (zero for dropped columns)."""
        return self.part_.coef(n_features)

    def predict_cif(self, X, times):
        times = np.asarray(times, dtype=float)
        h0 = _step_eval(self.part_.times, self.part_.cumhaz, times)
        X = np.asarray(X)
        out = np.empty((len(X), len(times)))
        for lo in range(0, len(X), CHUNK):
            r = np.exp(self.part_.lp(X[lo : lo + CHUNK]))[:, None]
            out[lo : lo + CHUNK] = 1.0 - np.exp(-h0[None, :] * r)
        return out

    def save(self, path):
        joblib.dump(self, path)

    @classmethod
    def load(cls, path):
        return joblib.load(path)

    def params(self):
        return {
            "penalizer": self.penalizer,
            "dropped_columns": self.dropped_columns_,
            "n_features": len(self.part_.idx),
        }


class RSF(SurvivalModel):
    """Random Survival Forest on the subdistribution data set.

    `min_samples_leaf` and `max_features` are chosen among `grid` (at most 4 combinations) by
    Harrell C of F1(28) on a subsample of `val`, using smaller forests; the winner is refit with
    `n_estimators` trees. If `max_train` is smaller than the training set, a stratified
    subsample is used and its size is exposed as `n_train_`. The hyperparameter search uses
    forests of `n_estimators_tune` (50) trees; only the final fit uses `n_estimators` (200).
    F1 = 1 - S*(t) from the forest survival function.
    """

    name = "rsf"

    def __init__(
        self,
        seed: int = config.SEED,
        n_estimators: int = 200,
        n_jobs: int = 2,
        max_train: int | None = 100_000,
        grid: tuple = ((50, "sqrt"), (50, 0.5), (200, "sqrt"), (200, 0.5)),
        n_val_tune: int = 10_000,
        n_estimators_tune: int = 50,
    ):
        self.seed = seed
        self.n_estimators = n_estimators
        self.n_jobs = n_jobs
        self.max_train = max_train
        self.grid = tuple(grid)
        self.n_val_tune = n_val_tune
        self.n_estimators_tune = n_estimators_tune
        self.tuning_: list[dict] = []

    def _forest(self, leaf, max_features, n_estimators):
        from sksurv.ensemble import RandomSurvivalForest

        return RandomSurvivalForest(
            n_estimators=n_estimators,
            min_samples_leaf=leaf,
            max_features=max_features,
            n_jobs=self.n_jobs,
            random_state=self.seed,
        )

    @staticmethod
    def _y(time, event):
        t_sd, e_sd = to_subdistribution(time, event, config.TAU)
        y = np.empty(len(t_sd), dtype=[("event", "?"), ("time", "<f8")])
        y["event"] = e_sd.astype(bool)
        y["time"] = t_sd
        return y

    def _subsample(self, event) -> np.ndarray:
        n = len(event)
        if self.max_train is None or n <= self.max_train:
            return np.arange(n)
        from sobrevida.data.splits import stratified_pick

        rng = np.random.default_rng(self.seed)
        return stratified_pick(np.asarray(event), self.max_train, rng)

    def fit(self, X, time, event, X_val=None, time_val=None, event_val=None):
        from sobrevida.metrics import harrell_c

        idx = self._subsample(event)
        Xs, ts, es = np.asarray(X)[idx], np.asarray(time)[idx], np.asarray(event)[idx]
        self.n_train_ = len(idx)
        y = self._y(ts, es)
        self.tuning_ = []
        best = self.grid[0]
        if X_val is not None and len(self.grid) > 1:
            rng = np.random.default_rng(self.seed + 1)
            v = np.sort(rng.choice(len(X_val), min(self.n_val_tune, len(X_val)), replace=False))
            Xv, tv, ev = np.asarray(X_val)[v], np.asarray(time_val)[v], np.asarray(event_val)[v]
            best_c = -np.inf
            for leaf, mf in self.grid:
                start = clock.perf_counter()
                small = self._forest(leaf, mf, self.n_estimators_tune).fit(Xs, y)
                risk = self._predict(Xv, np.array([config.CALIB_TIME]), small)[:, 0]
                c = float(harrell_c(tv, ev, risk, tau=config.TAU))
                del small
                self.tuning_.append(
                    {
                        "min_samples_leaf": leaf,
                        "max_features": mf,
                        "harrell_c_val": round(c, 4),
                        "seconds": round(clock.perf_counter() - start, 1),
                    }
                )
                if c > best_c:
                    best, best_c = (leaf, mf), c
        self.min_samples_leaf_, self.max_features_ = best
        self.model_ = self._forest(*best, self.n_estimators).fit(Xs, y)
        return self

    @staticmethod
    def _predict(X, times, model) -> np.ndarray:
        times = np.asarray(times, dtype=float)
        grid = np.asarray(model.unique_times_, dtype=float)
        X = np.asarray(X)
        out = np.empty((len(X), len(times)))
        for lo in range(0, len(X), 5000):
            surv = model.predict_survival_function(X[lo : lo + 5000], return_array=True)
            ev = _step_eval(grid, surv, times)
            out[lo : lo + 5000] = 1.0 - np.where(times[None, :] < grid[0], 1.0, ev)
        return out

    def predict_cif(self, X, times):
        return np.maximum.accumulate(self._predict(X, times, self.model_), axis=1)

    def save(self, path):
        joblib.dump(self, path, compress=3)

    @classmethod
    def load(cls, path):
        return joblib.load(path)

    def params(self):
        return {
            "n_estimators": self.n_estimators,
            "min_samples_leaf": self.min_samples_leaf_,
            "max_features": self.max_features_,
            "n_jobs": self.n_jobs,
            "tuning": self.tuning_,
        }
