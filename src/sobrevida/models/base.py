"""Common interface for every survival model in the study.

All models receive the cohort coding (event 0 censored, 1 death, 2 discharge) and must
return the cumulative incidence of in-hospital death F1(t | x) on a requested time grid.
"""

from __future__ import annotations

import abc
from pathlib import Path

import numpy as np


class SurvivalModel(abc.ABC):
    """Base class. Subclasses implement fit, predict_cif, save and load."""

    name: str = "base"

    @abc.abstractmethod
    def fit(
        self,
        X: np.ndarray,
        time: np.ndarray,
        event: np.ndarray,
        X_val: np.ndarray | None = None,
        time_val: np.ndarray | None = None,
        event_val: np.ndarray | None = None,
    ) -> SurvivalModel:
        """Fit on training data. Validation data may be used for early stopping or tuning."""

    @abc.abstractmethod
    def predict_cif(self, X: np.ndarray, times: np.ndarray) -> np.ndarray:
        """Cumulative incidence of death, shape (n, len(times)), in [0, 1], non decreasing."""

    def predict_cif_discharge(self, X: np.ndarray, times: np.ndarray) -> np.ndarray | None:
        """Cumulative incidence of discharge when the model estimates it, else None."""
        return None

    @abc.abstractmethod
    def save(self, path: str | Path) -> None:
        """Persist the fitted model."""

    @classmethod
    @abc.abstractmethod
    def load(cls, path: str | Path) -> SurvivalModel:
        """Load a model saved with save()."""

    def params(self) -> dict:
        """Hyperparameters to log. Override when relevant."""
        return {}


def check_cif(cif: np.ndarray, n: int | None = None, n_times: int | None = None) -> None:
    """Raise ValueError if cif is not a valid matrix of cumulative incidences."""
    cif = np.asarray(cif)
    if cif.ndim != 2:
        raise ValueError(f"cif must be 2D, got shape {cif.shape}")
    if n is not None and cif.shape[0] != n:
        raise ValueError(f"expected {n} rows, got {cif.shape[0]}")
    if n_times is not None and cif.shape[1] != n_times:
        raise ValueError(f"expected {n_times} columns, got {cif.shape[1]}")
    if not np.all(np.isfinite(cif)):
        raise ValueError("cif has non finite values")
    if cif.min() < -1e-9 or cif.max() > 1 + 1e-9:
        raise ValueError(f"cif outside [0, 1]: min {cif.min()}, max {cif.max()}")
    if cif.shape[1] > 1 and np.any(np.diff(cif, axis=1) < -1e-7):
        raise ValueError("cif decreases over time")
