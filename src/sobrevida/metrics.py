"""Evaluation metrics for competing risks, built on the subdistribution trick.

Conventions
-----------
* ``time`` is a float > 0 and ``event`` an integer in {0 censored, 1 death, 2 discharge}.
* ``cif`` is the ``(n, len(times))`` matrix of predicted ``F1(t | x)``, the cumulative
  incidence of death.
* All censoring is administrative at ``tau``. Every metric that needs a single-event
  data set uses the subdistribution transform (``time_sd = time`` if death, else ``tau``;
  ``event_sd = event == 1``). In that data set ``1 - KM`` equals Aalen-Johansen for death
  and the censoring distribution ``G`` is 1 before ``tau``.
* The transform is valid only when censoring is administrative at ``tau``. It raises
  ``ValueError`` if any ``event == 0`` has ``time < tau``. The IPCW weights are still
  estimated by Kaplan-Meier (``_censoring_km`` and ``_uno_weights``), and only that helper
  is tested against sksurv with real censoring before ``tau``; the public functions are not
  meant for such data.
* At ``t >= tau`` the censoring survival is 0 (everyone not dead is censored at ``tau``),
  so Brier and AUC are undefined there and raise ``ValueError``. Use grids below ``tau``.

All functions are pure numpy and avoid ``n x n`` matrices, so they run on 200 thousand
rows within the memory of the project machine.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd

_BLOCK = 1024  # block size of the offline dominance counting in _weighted_concordance


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _as_arrays(time, event):
    time = np.asarray(time, dtype=float)
    event = np.asarray(event).astype(int)
    if time.shape != event.shape or time.ndim != 1:
        raise ValueError("time and event must be 1-D arrays of the same length")
    return time, event


def _to_subdistribution(time, event, tau):
    """Subdistribution transform: deaths keep their time, everything else goes to tau."""
    time, event = _as_arrays(time, event)
    if np.any((event == 0) & (time < tau - 1e-9)):
        raise ValueError(
            "censoring before tau: the subdistribution transform requires administrative "
            "censoring only at tau"
        )
    is_death = event == 1
    return np.where(is_death, time, float(tau)), is_death


def _default_tau(time):
    """Default horizon: the largest observed time (administrative censoring point)."""
    return float(np.max(time))


def _censoring_km(time_sd, event_sd):
    """Kaplan-Meier of the censoring distribution G(t) = P(C > t) (right-continuous).

    The roles are flipped: a censoring (``event_sd`` False) is the "event". Returns the
    sorted unique times and ``G`` just after each of them.
    """
    uniq, inv = np.unique(time_sd, return_inverse=True)
    n_total = np.bincount(inv, minlength=len(uniq))
    n_cens = np.bincount(inv, weights=(~event_sd).astype(float), minlength=len(uniq))
    at_risk = len(time_sd) - np.concatenate(([0], np.cumsum(n_total)[:-1]))
    return uniq, np.cumprod(1.0 - n_cens / at_risk)


def _eval_step(uniq, values, t):
    """Evaluate a right-continuous step function (1 before the first time)."""
    t = np.asarray(t, dtype=float)
    idx = np.searchsorted(uniq, t, side="right") - 1
    return np.where(idx >= 0, values[np.clip(idx, 0, None)], 1.0)


def _check_times_below_tau(uniq, g, times, tau):
    if np.any(np.asarray(times) >= tau) or np.any(_eval_step(uniq, g, times) <= 0):
        raise ValueError(
            "evaluation times must be < tau (censoring survival G is 0 at tau); "
            "Brier and AUC are undefined there"
        )


def _col_at(cif, grid, t):
    """Column of ``cif`` at time ``t``, which must be one of the grid points."""
    grid = np.asarray(grid, dtype=float)
    j = int(np.argmin(np.abs(grid - t)))
    if not np.isclose(grid[j], t):
        raise ValueError(f"time {t} is not in the time grid")
    return np.asarray(cif)[:, j]


# ---------------------------------------------------------------------------
# Aalen-Johansen
# ---------------------------------------------------------------------------


def aalen_johansen(time, event, times) -> np.ndarray:
    """Nonparametric cumulative incidence of death (cause 1) at ``times``.

    ``F1(t) = sum_{t_k <= t} S(t_k-) d1_k / n_k`` with ``S`` the Kaplan-Meier of "any
    event" (death or discharge). Ties between causes at the same time are handled by the
    usual convention (both counted at that time, no jitter).
    """
    time, event = _as_arrays(time, event)
    times = np.asarray(times, dtype=float)
    uniq, inv = np.unique(time, return_inverse=True)
    k = len(uniq)
    n_total = np.bincount(inv, minlength=k)
    d_any = np.bincount(inv, weights=(event > 0).astype(float), minlength=k)
    d_death = np.bincount(inv, weights=(event == 1).astype(float), minlength=k)
    at_risk = len(time) - np.concatenate(([0], np.cumsum(n_total)[:-1]))
    surv = np.cumprod(1.0 - d_any / at_risk)
    surv_before = np.concatenate(([1.0], surv[:-1]))
    cif = np.cumsum(surv_before * d_death / at_risk)
    return _eval_step_zero(uniq, cif, times)


def _eval_step_zero(uniq, values, t):
    idx = np.searchsorted(uniq, t, side="right") - 1
    return np.where(idx >= 0, values[np.clip(idx, 0, None)], 0.0)


# ---------------------------------------------------------------------------
# Concordance
# ---------------------------------------------------------------------------


def _weighted_concordance(time, event, risk, weights) -> float:
    """Weighted concordance of event-indexed pairs in O(n log n + n^2 / BLOCK).

    A pair (i, j) is comparable when ``i`` is an event and ``t_j > t_i``, or ``j`` is
    censored at the same time. It is concordant when ``risk_i > risk_j`` and counts 1/2
    on exact ties. The pair weight is ``weights[i]``. Counting is done offline: after
    sorting by (time, events first) the comparable set of ``i`` is a suffix of the
    order, and the suffix counts of smaller ranks come from a running histogram per
    block of rows plus a small within-block matrix.
    """
    time = np.asarray(time, dtype=float)
    event = np.asarray(event, dtype=bool)
    weights = np.asarray(weights, dtype=float)
    n = len(time)
    order = np.lexsort((~event, time))
    t, e, w = time[order], event[order], weights[order]
    _, rank = np.unique(np.asarray(risk, dtype=float), return_inverse=True)
    r = rank[order]
    n_rank = int(r.max()) + 1

    g_start = np.searchsorted(t, t, side="left")
    g_end = np.searchsorted(t, t, side="right")
    ce = np.concatenate(([0], np.cumsum(e)))
    suffix_start = g_start + (ce[g_end] - ce[g_start])  # first comparable position

    query = np.flatnonzero(e & (w > 0))
    if len(query) == 0:
        return float("nan")
    denominator = float(np.sum(w[query] * (n - suffix_start[query])))
    query = query[suffix_start[query] < n]
    if denominator == 0:
        return float("nan")

    q_block = suffix_start[query] // _BLOCK
    numerator = 0.0
    hist = np.zeros(n_rank, dtype=np.int64)  # ranks of rows after the current block
    for b in range((n - 1) // _BLOCK, -1, -1):
        lo, hi = b * _BLOCK, min((b + 1) * _BLOCK, n)
        sel = query[q_block == b]
        if len(sel):
            rq = r[sel]
            cum = np.concatenate(([0], np.cumsum(hist)))
            less = cum[rq].astype(np.int64)
            eq = hist[rq].astype(np.int64)
            in_block = np.arange(lo, hi)[None, :] >= suffix_start[sel][:, None]
            br = r[lo:hi][None, :]
            less += ((br < rq[:, None]) & in_block).sum(axis=1)
            eq += ((br == rq[:, None]) & in_block).sum(axis=1)
            numerator += float(np.sum(w[sel] * (less + 0.5 * eq)))
        hist += np.bincount(r[lo:hi], minlength=n_rank)
    return numerator / denominator


def harrell_c(time, event, risk, tau=None) -> float:
    """Harrell C on the subdistribution data set (death is the event, others censored).

    ``risk`` is a score where larger means more risk, e.g. ``F1(t | x)``. Ties in the
    score count 1/2 (exact equality; sksurv uses a tolerance of 1e-8).
    """
    time, event = _as_arrays(time, event)
    tau = _default_tau(time) if tau is None else tau
    time_sd, event_sd = _to_subdistribution(time, event, tau)
    return _weighted_concordance(time_sd, event_sd, risk, np.ones(len(time_sd)))


def _uno_weights(time_sd, event_sd, tau_trunc):
    """Uno weights ``1 / G(t_i)^2`` for events with ``t_i < tau_trunc``, 0 otherwise."""
    uniq, g = _censoring_km(time_sd, event_sd)
    g_i = _eval_step(uniq, g, time_sd)
    weights = np.zeros(len(time_sd))
    use = event_sd & (time_sd < tau_trunc) & (g_i > 0)
    weights[use] = 1.0 / np.square(g_i[use])
    return weights


def uno_c(time, event, risk, tau_trunc, tau=None) -> float:
    """Uno C with IPCW weights ``1 / G(t_i)^2`` on the subdistribution data set.

    ``G`` is the Kaplan-Meier of the censoring distribution fitted on the transformed
    data (equal to 1 before ``tau``). Pairs whose earlier member has ``t_i >= tau_trunc``
    get weight zero (truncation), as in ``sksurv.metrics.concordance_index_ipcw``.
    """
    time, event = _as_arrays(time, event)
    tau = _default_tau(time) if tau is None else tau
    time_sd, event_sd = _to_subdistribution(time, event, tau)
    weights = _uno_weights(time_sd, event_sd, tau_trunc)
    return _weighted_concordance(time_sd, event_sd, risk, weights)


# ---------------------------------------------------------------------------
# Brier and integrated Brier
# ---------------------------------------------------------------------------


def brier_scores(time, event, cif, times, tau=None) -> np.ndarray:
    """IPCW Brier score of ``S* = 1 - F1`` at each of ``times`` (Graf et al.).

    ``cif`` has shape ``(n, len(times))``. Cases are deaths with ``t_i <= t`` (weight
    ``1 / G(t_i)``), controls have ``t_i > t`` in the subdistribution data set (weight
    ``1 / G(t)``); discharges are controls until ``tau``. Same formula as
    ``sksurv.metrics.brier_score``.
    """
    time, event = _as_arrays(time, event)
    times = np.asarray(times, dtype=float)
    cif = np.asarray(cif, dtype=float)
    if cif.shape != (len(time), len(times)):
        raise ValueError("cif must have shape (n, len(times))")
    tau = _default_tau(time) if tau is None else tau
    time_sd, event_sd = _to_subdistribution(time, event, tau)
    uniq, g = _censoring_km(time_sd, event_sd)
    _check_times_below_tau(uniq, g, times, tau)
    g_y = _eval_step(uniq, g, time_sd)
    g_t = _eval_step(uniq, g, times)
    inv_gy = np.where(g_y > 0, 1.0 / np.where(g_y > 0, g_y, 1.0), 0.0)
    out = np.empty(len(times))
    for j, t in enumerate(times):
        surv = 1.0 - cif[:, j]
        case = event_sd & (time_sd <= t)
        control = time_sd > t
        inv_gt = 1.0 / g_t[j] if g_t[j] > 0 else 0.0
        out[j] = np.mean(np.square(surv) * case * inv_gy + np.square(1.0 - surv) * control * inv_gt)
    return out


def _ibs_from_scores(scores, grid):
    return float(np.trapezoid(scores, grid) / (grid[-1] - grid[0]))


def integrated_brier(time, event, cif_fn_or_matrix, grid, tau=None) -> float:
    """Integrated Brier score over ``grid``.

    Convention (as in ``sksurv.metrics.integrated_brier_score``): the Brier scores on
    ``grid`` are integrated with the trapezoidal rule and the result is divided by
    ``grid[-1] - grid[0]``, so the IBS is an average Brier score over the interval.
    ``cif_fn_or_matrix`` is either the ``(n, len(grid))`` matrix of ``F1`` or a callable
    taking ``grid`` and returning that matrix.
    """
    grid = np.asarray(grid, dtype=float)
    if len(grid) < 2:
        raise ValueError("at least two grid points are needed")
    cif = cif_fn_or_matrix(grid) if callable(cif_fn_or_matrix) else cif_fn_or_matrix
    scores = brier_scores(time, event, cif, grid, tau=tau)
    return _ibs_from_scores(scores, grid)


# ---------------------------------------------------------------------------
# Time-dependent AUC
# ---------------------------------------------------------------------------


def time_dependent_auc(time, event, cif, times, tau=None, tied_tol=1e-8) -> np.ndarray:
    """Cumulative/dynamic AUC at each of ``times`` using ``F1(t)`` as the score.

    Cases at ``t`` are deaths with ``t_i <= t`` weighted by ``1 / G(t_i)``; controls are
    subjects with ``t_i > t`` in the subdistribution data set (alive in hospital or
    discharged). ``cif`` has shape ``(n, len(times))``; column ``j`` scores time ``j``.
    The ROC curve keeps the last point of each run of tied scores, as sksurv does.
    """
    time, event = _as_arrays(time, event)
    times = np.asarray(times, dtype=float)
    cif = np.asarray(cif, dtype=float)
    if cif.shape != (len(time), len(times)):
        raise ValueError("cif must have shape (n, len(times))")
    tau = _default_tau(time) if tau is None else tau
    time_sd, event_sd = _to_subdistribution(time, event, tau)
    uniq, g = _censoring_km(time_sd, event_sd)
    _check_times_below_tau(uniq, g, times, tau)
    g_i = _eval_step(uniq, g, time_sd)
    ipcw = np.where(event_sd & (g_i > 0), 1.0 / np.where(g_i > 0, g_i, 1.0), 0.0)
    out = np.full(len(times), np.nan)
    for j, t in enumerate(times):
        score = cif[:, j]
        case = event_sd & (time_sd <= t)
        control = time_sd > t
        n_ctrl = control.sum()
        if not case.any() or n_ctrl == 0:
            continue
        o = np.argsort(-score, kind="stable")
        s = score[o]
        tp = np.cumsum(case[o] * ipcw[o])
        tp = tp / tp[-1]
        fp = np.cumsum(control[o]) / n_ctrl
        tied = np.concatenate(([False], np.abs(np.diff(s)) <= tied_tol))
        drop = np.flatnonzero(tied) - 1
        tp = np.concatenate(([0.0], np.delete(tp, drop)))
        fp = np.concatenate(([0.0], np.delete(fp, drop)))
        out[j] = np.trapezoid(tp, fp)
    return out


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------


def _greenwood_cif_var(time, event, t):
    """Greenwood variance of the death CIF at ``t`` through the subdistribution set.

    With no censoring before ``t`` (administrative censoring only), ``1 - KM`` of the
    subdistribution data set equals Aalen-Johansen and Greenwood's formula
    ``S^2 * sum d / (n (n - d))`` gives its variance. If real censoring happened before
    ``t`` this ignores it, so read the interval as approximate in that case.
    """
    event_sd = event == 1
    time_sd = np.where(event_sd, time, np.max(time) + 1.0)  # not censored before t
    uniq, inv = np.unique(time_sd, return_inverse=True)
    n_total = np.bincount(inv, minlength=len(uniq))
    d = np.bincount(inv, weights=event_sd.astype(float), minlength=len(uniq))
    at_risk = len(time_sd) - np.concatenate(([0], np.cumsum(n_total)[:-1]))
    keep = uniq <= t
    d, at_risk = d[keep], at_risk[keep]
    surv = np.prod(1.0 - d / at_risk)
    denom = at_risk * (at_risk - d)
    terms = np.where(denom > 0, d / np.where(denom > 0, denom, 1.0), 0.0)
    return float(surv**2 * terms.sum())


def calibration_deciles(time, event, cif_at_t, t, n_bins=10) -> pd.DataFrame:
    """Calibration table by bins of predicted ``F1(t)`` (deciles by default).

    Rows are split into ``n_bins`` groups of (almost) equal size by the rank of
    ``cif_at_t``. Columns: ``bin``, ``n``, ``mean_pred``, ``obs`` (Aalen-Johansen at
    ``t`` inside the bin), ``obs_lo`` and ``obs_hi`` (95% normal interval from the
    Greenwood variance, see ``_greenwood_cif_var``, clipped to [0, 1]).
    """
    time, event = _as_arrays(time, event)
    pred = np.asarray(cif_at_t, dtype=float)
    order = np.argsort(pred, kind="stable")
    rows = []
    for b, idx in enumerate(np.array_split(order, n_bins)):
        if len(idx) == 0:
            continue
        obs = float(aalen_johansen(time[idx], event[idx], [t])[0])
        se = np.sqrt(_greenwood_cif_var(time[idx], event[idx], t))
        rows.append(
            {
                "bin": b + 1,
                "n": len(idx),
                "mean_pred": float(pred[idx].mean()),
                "obs": obs,
                "obs_lo": max(0.0, obs - 1.96 * se),
                "obs_hi": min(1.0, obs + 1.96 * se),
            }
        )
    return pd.DataFrame(rows)


def ici(df: pd.DataFrame) -> float:
    """Integrated calibration index: mean of ``|mean_pred - obs|`` weighted by bin size."""
    err = np.abs(df["mean_pred"].to_numpy() - df["obs"].to_numpy())
    return float(np.average(err, weights=df["n"].to_numpy()))


# ---------------------------------------------------------------------------
# Bootstrap and the full evaluation
# ---------------------------------------------------------------------------


def _resample_metrics(metric_fn, arrays, n_boot, seed):
    """Estimate on the data and on ``n_boot`` row resamples; dict or scalar results."""
    n = len(arrays[0])
    est = metric_fn(*arrays)
    is_dict = isinstance(est, dict)
    est = est if is_dict else {"value": est}
    rng = np.random.default_rng(seed)
    reps = {k: np.empty(n_boot) for k in est}
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        out = metric_fn(*[a[idx] for a in arrays])
        out = out if is_dict else {"value": out}
        for k in est:
            reps[k][b] = out[k]
    return est, reps, is_dict


def _summarize(est, reps, is_dict, what):
    result = {}
    for k, r in reps.items():
        n_nan = int(np.isnan(r).sum())
        if n_nan:
            warnings.warn(
                f"{what} '{k}': {n_nan} of {len(r)} bootstrap replicates are NaN", stacklevel=3
            )
        lo, hi = np.nanpercentile(r, [2.5, 97.5])
        result[k] = (float(est[k]), float(lo), float(hi))
    return result if is_dict else result["value"]


def bootstrap_ci(metric_fn: Callable, n_boot: int, seed: int, *arrays):
    """Percentile bootstrap (resampling rows with replacement).

    ``metric_fn(*arrays)`` returns a scalar or a dict of scalars. For a scalar, returns
    ``(estimate, lo, hi)``; for a dict, returns ``{key: (estimate, lo, hi)}`` computing
    ``metric_fn`` once per resample. ``lo`` and ``hi`` are the 2.5% and 97.5% percentiles
    of the replicates. NaN replicates are ignored in the percentiles and reported with a
    ``UserWarning`` giving their count.
    """
    arrays = [np.asarray(a) for a in arrays]
    est, reps, is_dict = _resample_metrics(metric_fn, arrays, n_boot, seed)
    return _summarize(est, reps, is_dict, "metric")


def bootstrap_eval(time, event, cif, n_boot, seed, **eval_kwargs) -> dict:
    """Bootstrap CI of every ``evaluate_all`` metric, one evaluation per resample.

    ``eval_kwargs`` are the remaining arguments of ``evaluate_all`` (``times_grid``,
    ``eval_times``, ``calib_time``, ``tau`` and optionally ``tau_trunc``). Returns
    ``{key: (estimate, lo, hi)}``.
    """

    def fn(t, e, c):
        return evaluate_all(t, e, c, **eval_kwargs)

    return bootstrap_ci(fn, n_boot, seed, time, event, cif)


def bootstrap_paired_diff(time, event, cif_a, cif_b, n_boot, seed, **eval_kwargs) -> dict:
    """Bootstrap CI of ``metric(A) - metric(B)`` for every ``evaluate_all`` key.

    Both models are evaluated on the same resampled rows, so the interval reflects the
    paired difference. Returns ``{key: (estimate, lo, hi)}`` where the estimate is the
    difference on the original data. NaN replicates are counted and warned about.
    """

    def fn(t, e, ca, cb):
        a = evaluate_all(t, e, ca, **eval_kwargs)
        b = evaluate_all(t, e, cb, **eval_kwargs)
        return {k: a[k] - b[k] for k in a}

    arrays = [np.asarray(x) for x in (time, event, cif_a, cif_b)]
    est, reps, is_dict = _resample_metrics(fn, arrays, n_boot, seed)
    return _summarize(est, reps, is_dict, "paired difference")


def evaluate_all(time, event, cif, times_grid, eval_times, calib_time, tau, tau_trunc=None) -> dict:
    """All headline metrics for one model.

    ``cif`` is ``(n, len(times_grid))``; ``eval_times`` and ``calib_time`` must be grid
    points. The risk score of the concordance metrics is ``F1(calib_time)``. Uno C is
    truncated at ``tau_trunc`` (default ``tau - 1``, e.g. 59 days for tau = 60).

    Keys: ``harrell_c``, ``uno_c``, ``ibs`` (over the whole grid), ``brier_<t>`` and
    ``auc_<t>`` for each eval time, and ``ici`` at ``calib_time`` (deciles).
    """
    time, event = _as_arrays(time, event)
    times_grid = np.asarray(times_grid, dtype=float)
    cif = np.asarray(cif, dtype=float)
    tau_trunc = tau - 1.0 if tau_trunc is None else tau_trunc
    if np.any(times_grid >= tau):
        raise ValueError("times_grid must have all points < tau (use e.g. 1..59 for tau = 60)")
    risk = _col_at(cif, times_grid, calib_time)

    bs = brier_scores(time, event, cif, times_grid, tau=tau)
    out = {
        "harrell_c": harrell_c(time, event, risk, tau=tau),
        "uno_c": uno_c(time, event, risk, tau_trunc, tau=tau),
        "ibs": _ibs_from_scores(bs, times_grid),
    }
    for t in eval_times:
        j = int(np.argmin(np.abs(times_grid - t)))
        if not np.isclose(times_grid[j], t):
            raise ValueError(f"eval time {t} is not in the time grid")
        out[f"brier_{t:g}"] = float(bs[j])
    eval_cif = np.column_stack([_col_at(cif, times_grid, t) for t in eval_times])
    auc = time_dependent_auc(time, event, eval_cif, eval_times, tau=tau)
    for t, a in zip(eval_times, auc, strict=True):
        out[f"auc_{t:g}"] = float(a)
    out["ici"] = ici(calibration_deciles(time, event, risk, calib_time))
    return out
