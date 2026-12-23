"""Neural survival models (pycox, torch CPU): DeepSurv, DeepHit (competing risks), logistic hazard.

All three share a small MLP (batch norm, dropout, Adam) trained with early stopping on the
validation loss. With ``tune=True`` (the default, used by ``sobrevida.train``) each network runs
a declared search of at most ``len(SEARCH_GRID) = 6`` configurations and keeps the one with the
lowest validation loss; the search is logged to ``results/tables/nn_search.csv``. Ablations and
tests pass ``tune=False`` to train exactly the hyperparameters given to the constructor.

Time handling. Times are whole days plus 0.5 with administrative censoring at ``TAU``.
* DeepSurv and logistic hazard use the subdistribution data set (death keeps its time, discharge
  and censoring are censored at TAU), so they estimate F1 directly (a neural Fine-Gray).
  Their grid is ``num_durations`` quantiles of the training death times.
* DeepHit works on the cause specific data (events 1 and 2); its grid is ``num_durations``
  quantiles of all training event times (death and discharge). ``np.unique`` collapses repeated
  quantiles, so fewer cuts than ``num_durations`` can result (logged as ``n_cuts``). Cuts are
  observed times (``method="lower"``), always of the form k + 0.5.
* Bins are right closed with right edges ``cuts``. A CIF known at the cuts is evaluated at a
  requested day t using the largest k + 0.5 <= t (``floor(t - 0.5) + 0.5``), so day t counts the
  events observed up to day t and not half of the next day. Between sparse cuts the CIF is
  linearly interpolated (an approximation: uniform mass inside the interval); it is 0 before
  0.5 and constant after the last cut.
* DeepHit has one extra bin after the last cut that only holds administratively censored
  patients (time TAU). The pycox loss and ``predict_pmf`` add a zero logit column to the softmax
  (``pad_col``), so the "no event" mass is explicit; ``_cifs`` does the same and never gives that
  mass to F1 or F2. The extra bin keeps the censored patients out of the bin of the last event.

DeepHit search. The combined loss (likelihood plus ``alpha`` times ranking) is not comparable
across ``alpha``, so the six configurations (alpha in {0.2, 0.5, 1.0} x sigma in {0.1, 1.0}, other
hyperparameters fixed) are chosen by the integrated Brier score of F1 on the validation set over
``config.GRID`` (``sobrevida.metrics.integrated_brier``). IBS and Harrell C are logged for each.

The thread count is ``config.TORCH_THREADS`` unless the environment variable
``SOBREVIDA_TORCH_THREADS`` is set (used to share the machine during development).
"""

from __future__ import annotations

import os
import tempfile
import time as clock
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torchtuples as tt
from pycox.models import CoxPH, DeepHit
from pycox.models import LogisticHazard as _PycoxLogisticHazard
from pycox.models.utils import pad_col
from torch import nn

from sobrevida import config
from sobrevida.data.cohort import to_subdistribution
from sobrevida.metrics import harrell_c, integrated_brier
from sobrevida.models.base import SurvivalModel

# Declared hyperparameter search (first entry is the constructor's own configuration).
SEARCH_GRID: tuple[dict, ...] = (
    {},
    {"hidden": 128},
    {"depth": 3},
    {"dropout": 0.3},
    {"lr": 3e-3},
    {"hidden": 128, "depth": 3, "dropout": 0.2},
)
# DeepHit search: loss is not comparable across alpha, so the choice uses the validation IBS.
DEEPHIT_GRID: tuple[dict, ...] = tuple(
    {"hidden": 64, "depth": 2, "dropout": 0.3, "lr": 1e-3, "alpha": a, "sigma": sg}
    for a in (0.2, 0.5, 1.0)
    for sg in (0.1, 1.0)
)
HPARAM_KEYS = (
    "hidden",
    "depth",
    "dropout",
    "lr",
    "batch_size",
    "epochs",
    "patience",
    "num_durations",
    "alpha",
    "sigma",
)


def _threads() -> int:
    return int(os.environ.get("SOBREVIDA_TORCH_THREADS", config.TORCH_THREADS))


def _seed_everything(seed: int) -> None:
    np.random.seed(seed)  # noqa: NPY002 (pycox and torchtuples draw from the global state)
    torch.manual_seed(seed)
    torch.set_num_threads(_threads())


def make_cuts(times: np.ndarray, num: int) -> np.ndarray:
    """Right edges of ``num`` bins at quantiles of ``times`` (last edge is the maximum)."""
    q = np.quantile(np.asarray(times, dtype=float), np.linspace(0.0, 1.0, num), method="lower")
    return np.unique(q)


def to_bins(times: np.ndarray, cuts: np.ndarray) -> np.ndarray:
    """Index of the right closed bin of each time; times past the last cut get ``len(cuts)``."""
    return np.searchsorted(cuts, np.asarray(times, dtype=float), side="left").astype(np.int64)


def interp_to_grid(values: np.ndarray, cuts: np.ndarray, times: np.ndarray) -> np.ndarray:
    """CIF known at ``cuts`` (rows are patients) evaluated at ``times``.

    Each time t is replaced by the largest k + 0.5 <= t (``floor(t - 0.5) + 0.5``), so that day t
    holds the events observed until day t. Between cuts the CIF is linear (uniform mass in the
    interval, an approximation when cuts are sparse); it is 0 for t < 0.5.
    """
    knots = np.concatenate([[0.0], cuts])
    times = np.asarray(times, dtype=float)
    t_eff = np.floor(times - 0.5) + 0.5
    idx = np.clip(np.searchsorted(knots, t_eff, side="right") - 1, 0, len(knots) - 2)
    lo, hi = knots[idx], knots[idx + 1]
    w = np.clip((t_eff - lo) / (hi - lo), 0.0, 1.0)
    full = np.concatenate([np.zeros((values.shape[0], 1)), values], axis=1)
    out = full[:, idx] * (1.0 - w) + full[:, idx + 1] * w
    return np.where(times[None, :] < 0.5, 0.0, out)


class _CRNet(nn.Module):
    """MLP with output reshaped to (batch, n_risks, n_durations), as pycox DeepHit expects."""

    def __init__(self, in_features, nodes, n_risks, n_durations, dropout):
        super().__init__()
        self.n_risks, self.n_durations = n_risks, n_durations
        self.mlp = tt.practical.MLPVanilla(
            in_features, nodes, n_risks * n_durations, batch_norm=True, dropout=dropout
        )

    def forward(self, x):
        return self.mlp(x).view(-1, self.n_risks, self.n_durations)


class _NeuralBase(SurvivalModel):
    name = "neural"

    def __init__(
        self,
        seed: int = config.SEED,
        hidden: int = 64,
        depth: int = 2,
        dropout: float = 0.1,
        lr: float = 1e-3,
        batch_size: int = 512,
        epochs: int = 100,
        patience: int = 5,
        num_durations: int = 30,
        alpha: float = 0.2,
        sigma: float = 0.1,
        tune: bool = True,
        search_log: str | Path | None = None,
        verbose: bool = False,
    ):
        self.seed = seed
        self.hidden, self.depth, self.dropout, self.lr = hidden, depth, dropout, lr
        self.batch_size, self.epochs, self.patience = batch_size, epochs, patience
        self.num_durations, self.alpha, self.sigma = num_durations, alpha, sigma
        self.tune = tune
        self.search_log = search_log
        self.verbose = verbose
        self.cuts_: np.ndarray | None = None
        self.net_: nn.Module | None = None
        self.n_features_: int | None = None
        self.n_train_: int | None = None
        self.epochs_trained_: int | None = None
        self.val_loss_: float | None = None
        self.search_: list[dict] = []

    # hooks ---------------------------------------------------------------------------------
    def _prepare(self, X, time, event):
        """Fit time-grid state (cuts) and return the training target."""
        raise NotImplementedError

    def _target(self, time, event):
        raise NotImplementedError

    def _out_features(self) -> int:
        return len(self.cuts_)

    def _make_net(self, in_features: int, cfg: dict) -> nn.Module:
        nodes = [int(cfg["hidden"])] * int(cfg["depth"])
        return tt.practical.MLPVanilla(
            in_features, nodes, self._out_features(), batch_norm=True, dropout=cfg["dropout"]
        )

    def _make_pycox(self, net: nn.Module, cfg: dict):
        raise NotImplementedError

    def _after_fit(self, X, target) -> None:
        """Compute training-set quantities needed for prediction (e.g. Breslow baseline)."""

    search_grid: tuple[dict, ...] = SEARCH_GRID
    criterion_name = "val_loss"
    val_batch_size = 8192

    def _criterion(self, row, val_loss, X_val, time_val, event_val) -> float:
        """Value to minimise when choosing among search configurations."""
        return val_loss

    def _extra_state(self) -> dict:
        return {}

    def _load_extra(self, state: dict) -> None:
        pass

    # shared --------------------------------------------------------------------------------
    def _config(self, override: dict) -> dict:
        cfg = {k: getattr(self, k) for k in HPARAM_KEYS}
        cfg.update(override)
        return cfg

    def fit(self, X, time, event, X_val=None, time_val=None, event_val=None):
        X = np.asarray(X, dtype=np.float32)
        time = np.asarray(time, dtype=float)
        event = np.asarray(event)
        if X_val is None:
            rng = np.random.default_rng(self.seed)
            idx = rng.permutation(len(X))
            n_val = max(1, int(0.15 * len(X)))
            vi, ti = idx[:n_val], idx[n_val:]
            X_val, time_val, event_val = X[vi], time[vi], event[vi]
            X, time, event = X[ti], time[ti], event[ti]
        X_val = np.asarray(X_val, dtype=np.float32)
        self.n_features_ = X.shape[1]
        self.n_train_ = len(X)
        _seed_everything(self.seed)
        target = self._prepare(X, time, event)
        target_val = self._target(np.asarray(time_val, dtype=float), np.asarray(event_val))
        grid = self.search_grid if self.tune else ({},)
        best = None
        self.search_ = []
        for i, override in enumerate(grid):
            cfg = self._config(override)
            _seed_everything(self.seed)
            net = self._make_net(self.n_features_, cfg)
            model = self._make_pycox(net, cfg)
            start = clock.perf_counter()
            with tempfile.TemporaryDirectory() as tmp:
                cb = [
                    tt.callbacks.EarlyStopping(
                        patience=cfg["patience"], file_path=str(Path(tmp) / "w.pt")
                    )
                ]
                log = model.fit(
                    X,
                    target,
                    batch_size=int(cfg["batch_size"]),
                    epochs=int(cfg["epochs"]),
                    callbacks=cb,
                    verbose=self.verbose,
                    val_data=(X_val, target_val),
                    val_batch_size=self.val_batch_size,
                )
            seconds = clock.perf_counter() - start
            hist = log.to_pandas()
            val_loss = float(hist["val_loss"].min())
            row = {
                "model": self.name,
                "config": i,
                **{k: cfg[k] for k in ("hidden", "depth", "dropout", "lr", "batch_size")},
                "alpha": cfg["alpha"],
                "sigma": cfg["sigma"],
                "val_loss": val_loss,
                "epochs_run": int(len(hist)),
                "best_epoch": int(hist["val_loss"].values.argmin() + 1),
                "seconds": round(seconds, 1),
                "chosen": False,
            }
            self.net_ = net.eval()
            self._after_fit(X, target)
            crit = self._criterion(row, val_loss, X_val, time_val, event_val)
            row["criterion"] = self.criterion_name
            self.search_.append(row)
            if best is None or crit < best[0]:
                best = (crit, cfg, net, row)
        _, cfg, net, row = best
        val_loss = row["val_loss"]
        row["chosen"] = True
        for k in HPARAM_KEYS:
            setattr(self, k, cfg[k])
        self.net_ = net.eval()
        self.val_loss_ = val_loss
        self.epochs_trained_ = row["best_epoch"]
        self._after_fit(X, target)
        self._write_search_log()
        return self

    def _write_search_log(self) -> None:
        if not self.tune:
            return
        path = Path(self.search_log) if self.search_log else config.TABLES / "nn_search.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        new = pd.DataFrame(self.search_)
        if path.exists():
            old = pd.read_csv(path)
            new = pd.concat([old[old["model"] != self.name], new], ignore_index=True)
        new.to_csv(path, index=False)

    def params(self) -> dict:
        out = {k: getattr(self, k) for k in HPARAM_KEYS}
        out.update(
            seed=self.seed,
            tune=self.tune,
            best_epoch=self.epochs_trained_,
            val_loss=self.val_loss_,
            n_cuts=None if self.cuts_ is None else len(self.cuts_),
        )
        return out

    def _predict_net(self, X, batch_size: int = 8192) -> np.ndarray:
        """Raw network output in eval mode."""
        torch.set_num_threads(_threads())
        net = self.net_.eval()
        X = np.asarray(X, dtype=np.float32)
        outs = []
        with torch.no_grad():
            for s in range(0, len(X), batch_size):
                outs.append(net(torch.from_numpy(X[s : s + batch_size])).numpy())
        return np.concatenate(outs, axis=0)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        state = {
            "class": type(self).__name__,
            "hparams": {k: getattr(self, k) for k in HPARAM_KEYS},
            "seed": self.seed,
            "n_features": self.n_features_,
            "n_train": self.n_train_,
            "cuts": self.cuts_,
            "best_epoch": self.epochs_trained_,
            "val_loss": self.val_loss_,
            "search": self.search_,
            "extra": self._extra_state(),
            "state_dict": self.net_.state_dict(),
        }
        torch.save(state, path)

    @classmethod
    def load(cls, path):
        state = torch.load(Path(path), map_location="cpu", weights_only=False)
        obj = cls(seed=state["seed"], tune=False, **state["hparams"])
        obj.n_features_ = state["n_features"]
        obj.n_train_ = state["n_train"]
        obj.cuts_ = state["cuts"]
        obj.epochs_trained_ = state["best_epoch"]
        obj.val_loss_ = state["val_loss"]
        obj.search_ = state["search"]
        obj._load_extra(state["extra"])
        obj.net_ = obj._make_net(obj.n_features_, obj._config({}))
        obj.net_.load_state_dict(state["state_dict"])
        obj.net_.eval()
        return obj


class DeepSurv(_NeuralBase):
    """Cox partial likelihood MLP on the subdistribution data set (a neural Fine-Gray)."""

    name = "deepsurv"

    def _out_features(self) -> int:
        return 1

    def _make_net(self, in_features, cfg):
        nodes = [int(cfg["hidden"])] * int(cfg["depth"])
        return tt.practical.MLPVanilla(
            in_features, nodes, 1, batch_norm=True, dropout=cfg["dropout"], output_bias=False
        )

    def _target(self, time, event):
        t, e = to_subdistribution(time, event)
        return t.astype(np.float32), e.astype(np.float32)

    def _prepare(self, X, time, event):
        return self._target(time, event)

    def _make_pycox(self, net, cfg):
        return CoxPH(net, tt.optim.Adam(cfg["lr"]))

    def _after_fit(self, X, target):
        """Breslow baseline cumulative hazard on the training set."""
        lp = self._lp(X)
        t, e = np.asarray(target[0], dtype=float), np.asarray(target[1])
        order = np.argsort(t, kind="stable")
        t, e, w = t[order], e[order], np.exp(lp[order])
        risk = np.cumsum(w[::-1])[::-1]  # sum of exp(lp) over {i : t_i >= t_j}
        ut, first = np.unique(t, return_index=True)
        deaths = np.add.reduceat(e, first)
        h = np.where(deaths > 0, deaths / risk[first], 0.0)
        keep = deaths > 0
        self.base_times_ = ut[keep]
        self.base_cumhaz_ = np.cumsum(h)[keep]

    def _lp(self, X) -> np.ndarray:
        return np.clip(self._predict_net(X).reshape(-1).astype(np.float64), -30, 30)

    def _extra_state(self):
        return {"base_times": self.base_times_, "base_cumhaz": self.base_cumhaz_}

    def _load_extra(self, state):
        self.base_times_, self.base_cumhaz_ = state["base_times"], state["base_cumhaz"]

    def predict_cif(self, X, times):
        times = np.asarray(times, dtype=float)
        idx = np.searchsorted(self.base_times_, times, side="right") - 1
        h0 = np.where(idx >= 0, self.base_cumhaz_[np.clip(idx, 0, None)], 0.0)
        surv = np.exp(-np.exp(self._lp(X))[:, None] * h0[None, :])
        return np.clip(1.0 - surv, 0.0, 1.0)


class LogisticHazard(_NeuralBase):
    """Discrete time logistic hazard (Nnet-survival) on the subdistribution data set."""

    name = "loghaz"

    def _prepare(self, X, time, event):
        t, e = to_subdistribution(time, event)
        self.cuts_ = make_cuts(t[e == 1], self.num_durations)
        return self._target(time, event)

    def _target(self, time, event):
        t, e = to_subdistribution(time, event)
        idx = np.minimum(to_bins(t, self.cuts_), len(self.cuts_) - 1)
        return idx, e.astype(np.float32)

    def _make_pycox(self, net, cfg):
        return _PycoxLogisticHazard(net, tt.optim.Adam(cfg["lr"]), duration_index=self.cuts_)

    def predict_cif(self, X, times):
        logits = torch.from_numpy(self._predict_net(X).astype(np.float64))
        surv = torch.cumprod(1.0 - torch.sigmoid(logits), dim=1).numpy()
        return np.clip(interp_to_grid(1.0 - surv, self.cuts_, times), 0.0, 1.0)


class DeepHitCR(_NeuralBase):
    """DeepHit for two competing risks (1 death, 2 discharge), censoring at TAU."""

    name = "deephit"
    search_grid = DEEPHIT_GRID
    criterion_name = "val_ibs"
    val_batch_size = 1024  # the ranking loss builds batch x batch matrices

    def _criterion(self, row, val_loss, X_val, time_val, event_val) -> float:
        cif = self.predict_cif(X_val, np.asarray(config.GRID))
        t, e = np.asarray(time_val, dtype=float), np.asarray(event_val)
        ibs = integrated_brier(t, e, cif, config.GRID, tau=config.TAU)
        row["val_ibs"] = float(ibs)
        row["val_c"] = float(harrell_c(t, e, cif[:, int(config.CALIB_TIME) - 1], tau=config.TAU))
        return float(ibs)

    def __init__(self, *args, batch_size: int = 256, **kwargs):
        super().__init__(*args, batch_size=batch_size, **kwargs)

    def _out_features(self) -> int:
        return len(self.cuts_) + 1

    def _make_net(self, in_features, cfg):
        nodes = [int(cfg["hidden"])] * int(cfg["depth"])
        return _CRNet(in_features, nodes, 2, self._out_features(), cfg["dropout"])

    def _prepare(self, X, time, event):
        self.cuts_ = make_cuts(time[event > 0], self.num_durations)
        return self._target(time, event)

    def _target(self, time, event):
        idx = to_bins(time, self.cuts_)
        return idx, np.asarray(event, dtype=np.int64)

    def _make_pycox(self, net, cfg):
        return DeepHit(
            net,
            tt.optim.Adam(cfg["lr"]),
            alpha=cfg["alpha"],
            sigma=cfg["sigma"],
            duration_index=np.append(self.cuts_, config.TAU),
        )

    def _cifs(self, X) -> np.ndarray:
        """(n, 2, n_cuts) cause specific CIFs at the cuts."""
        logits = torch.from_numpy(self._predict_net(X).astype(np.float64))
        n = logits.shape[0]
        pmf = pad_col(logits.reshape(n, -1)).softmax(1)[:, :-1].reshape(logits.shape)
        return pmf.cumsum(dim=2).numpy()[:, :, : len(self.cuts_)]

    def predict_cif(self, X, times):
        cif = self._cifs(X)[:, 0, :]
        return np.clip(interp_to_grid(cif, self.cuts_, times), 0.0, 1.0)

    def predict_cif_discharge(self, X, times):
        cif = self._cifs(X)[:, 1, :]
        return np.clip(interp_to_grid(cif, self.cuts_, times), 0.0, 1.0)
