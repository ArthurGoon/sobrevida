PY ?= .venv/bin/python
export PYTHONPATH := src

# Optional prefix for the heavy stages, e.g. make all HEAVY='flock /path/to/.heavy.lock' to share
# the machine with other jobs. Empty by default.
HEAVY ?=

.PHONY: all data cohort train evaluate conformal explain report robustness checks page ablations test lint app app-assets space

all: data cohort train evaluate conformal explain report

data:
	$(PY) -m sobrevida.data.download

cohort:
	$(HEAVY) $(PY) -m sobrevida.data.cohort

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check src tests app scripts

train:
	$(HEAVY) $(PY) -m sobrevida.train --models coxcs,finegray,rsf,deepsurv,deephit,loghaz

evaluate:
	$(HEAVY) env OMP_NUM_THREADS=2 SOBREVIDA_TORCH_THREADS=2 $(PY) -m sobrevida.evaluate

conformal:
	$(HEAVY) env OMP_NUM_THREADS=2 SOBREVIDA_TORCH_THREADS=2 $(PY) -m sobrevida.conformal

# Copies the fitted feature pipeline (parameters only, no patient rows) next to the app, so the
# app never reads data/processed at runtime. Run once after `make cohort`.
app-assets:
	mkdir -p app/assets
	cp data/processed/feature_pipeline.joblib app/assets/feature_pipeline.joblib

app:
	OMP_NUM_THREADS=2 SOBREVIDA_TORCH_THREADS=2 $(PY) app/app.py

# Self-contained copy of the demo in dist/space/ (local files only, nothing is uploaded).
space:
	$(PY) scripts/build_space.py

explain:
	$(HEAVY) env OMP_NUM_THREADS=2 SOBREVIDA_TORCH_THREADS=2 $(PY) -m sobrevida.explain

# Main figure from the result tables, then the check that every README number comes from a table.
report:
	$(PY) -m sobrevida.plots
	$(PY) scripts/check_readme_numbers.py

# Ten seeds per network, bootstrap by municipality and sensitivity analyses (the tables behind the
# main comparison). Resumable: runs already in seed_runs.csv and sensitivity_runs.csv are kept, so
# delete those two files to train everything again.
robustness:
	$(HEAVY) env OMP_NUM_THREADS=2 SOBREVIDA_TORCH_THREADS=2 $(PY) -m sobrevida.robustness

# Fine-Gray trained on recent years, new training samples and other penalties (check_*.csv).
checks:
	$(HEAVY) env OMP_NUM_THREADS=2 SOBREVIDA_TORCH_THREADS=2 $(PY) -m sobrevida.checks

# docs/dados.json, read by the public page. Needs the trained models and the tables above.
page:
	$(PY) scripts/build_page.py

# Not part of `all`: 63 training runs take hours (about 76 s per run on 2 threads), so it is
# run on demand (resumable) or on Kaggle (notebooks/kaggle_ablations.ipynb).
ablations:
	OMP_NUM_THREADS=2 SOBREVIDA_TORCH_THREADS=2 $(PY) -m sobrevida.ablations
