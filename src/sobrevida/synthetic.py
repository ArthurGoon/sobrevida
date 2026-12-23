"""Synthetic competing risks data with a known true CIF, for tests only.

Cause specific hazards are constant in time given x:
    h1(x) = lam1 * exp(x @ beta1)   (death)
    h2(x) = lam2 * exp(x @ beta2)   (discharge)
so the true CIF of death is F1(t | x) = h1 / (h1 + h2) * (1 - exp(-(h1 + h2) t)).
Follow up is censored administratively at tau, as in the real cohort.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class SyntheticData:
    X: np.ndarray
    time: np.ndarray
    event: np.ndarray
    h1: np.ndarray
    h2: np.ndarray
    beta1: np.ndarray
    beta2: np.ndarray
    tau: float

    def true_cif(self, times: np.ndarray, cause: int = 1) -> np.ndarray:
        times = np.asarray(times, dtype=float)[None, :]
        h = (self.h1 + self.h2)[:, None]
        share = (self.h1 if cause == 1 else self.h2)[:, None] / h
        return share * (1.0 - np.exp(-h * times))


def make_competing_risks(
    n: int = 5000,
    p: int = 6,
    seed: int = 0,
    tau: float = 60.0,
    lam1: float = 0.01,
    lam2: float = 0.08,
    beta1: np.ndarray | None = None,
    beta2: np.ndarray | None = None,
    discretize: bool = True,
) -> SyntheticData:
    """Generate data. With discretize=True times become whole days plus 0.5, like the cohort."""
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, p)).astype(np.float32)
    if beta1 is None:
        beta1 = np.zeros(p)
        beta1[:2] = [0.8, -0.5]
    if beta2 is None:
        beta2 = np.zeros(p)
        beta2[:2] = [-0.3, 0.2]
    h1 = lam1 * np.exp(X @ beta1)
    h2 = lam2 * np.exp(X @ beta2)
    t1 = rng.exponential(1.0 / h1)
    t2 = rng.exponential(1.0 / h2)
    t = np.minimum(t1, t2)
    event = np.where(t1 <= t2, 1, 2)
    if discretize:
        t = np.floor(t) + 0.5
    censored = t > tau
    t = np.where(censored, tau, t)
    event = np.where(censored, 0, event)
    return SyntheticData(
        X=X,
        time=t.astype(np.float64),
        event=event.astype(np.int64),
        h1=h1,
        h2=h2,
        beta1=np.asarray(beta1),
        beta2=np.asarray(beta2),
        tau=tau,
    )
