---
title: Sobrevida
emoji: 🏥
colorFrom: blue
colorTo: gray
sdk: gradio
sdk_version: 6.33.0
python_version: "3.12"
app_file: app/app.py
license: mit
pinned: false
---

# Sobrevida demo

Research demo, not a clinical tool. It shows the cumulative incidence of in-hospital death
(and discharge, for the models that estimate it) for a synthetic patient, from six survival
models trained on SIVEP-Gripe (OpenDataSUS) hospitalizations of 2020 and 2021, plus a conformal
lower bound on the time to death from the best model by validation Uno C.

Run locally from the repository root:

```
make app-assets   # once: copies the fitted feature pipeline (parameters only) to app/assets/
make app          # serves on http://127.0.0.1:7860 (set PORT to change)
```

The app needs the trained models in `results/models/` (not versioned) and two tables in
`results/tables/`. `make space` gathers exactly what the demo needs in `dist/space/`, ready to be
uploaded to a Hugging Face Space. It only writes local files.
