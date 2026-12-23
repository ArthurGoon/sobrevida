"""Name to class mapping. Classes are imported lazily so optional heavy deps load on demand."""

from __future__ import annotations

import importlib

from sobrevida.models.base import SurvivalModel

MODELS: dict[str, str] = {
    "coxcs": "sobrevida.models.classical:CoxCauseSpecific",
    "finegray": "sobrevida.models.classical:FineGray",
    "rsf": "sobrevida.models.classical:RSF",
    "deepsurv": "sobrevida.models.neural:DeepSurv",
    "deephit": "sobrevida.models.neural:DeepHitCR",
    "loghaz": "sobrevida.models.neural:LogisticHazard",
}

CLASSICAL = ("coxcs", "finegray", "rsf")
NEURAL = ("deepsurv", "deephit", "loghaz")

DISPLAY_NAMES = {
    "null": "Null (Aalen-Johansen)",
    "coxcs": "Cox (cause-specific)",
    "finegray": "Fine-Gray",
    "rsf": "Random Survival Forest",
    "deepsurv": "DeepSurv",
    "deephit": "DeepHit",
    "loghaz": "Logistic hazard",
}


def get_class(name: str) -> type[SurvivalModel]:
    if name not in MODELS:
        raise KeyError(f"unknown model {name!r}; options: {sorted(MODELS)}")
    module, cls = MODELS[name].split(":")
    return getattr(importlib.import_module(module), cls)


def model_path(name: str) -> str:
    """File name under config.MODELS_DIR. Neural models use .pt, classical .joblib."""
    return f"{name}.pt" if name in NEURAL else f"{name}.joblib"
