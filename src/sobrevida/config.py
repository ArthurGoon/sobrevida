"""Single source of truth for paths, seeds and study constants."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
RESULTS = ROOT / "results"
TABLES = RESULTS / "tables"
FIGURES = RESULTS / "figures"
MODELS_DIR = RESULTS / "models"

SEED = 2026

# Source files (frozen releases, dataset "srag-2019-a-2026" on dadosabertos.saude.gov.br)
S3_BASE = "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SRAG"
RELEASE = "23-03-2026"
YEARS = (2020, 2021, 2022, 2023, 2024)
TRAIN_YEARS = (2020, 2021)
TEST_YEARS = (2023, 2024)

# Outcome coding used everywhere in the project
EVENT_CENSORED = 0
EVENT_DEATH = 1
EVENT_DISCHARGE = 2

TAU = 60.0  # administrative censoring horizon, days since admission
EVAL_TIMES = (7.0, 14.0, 28.0)  # horizons for time-dependent AUC and calibration
CALIB_TIME = 28.0  # horizon for decile calibration and the risk score used in C-index
# Prediction and evaluation grid: whole days 1..59. Day 60 (= TAU) is excluded because the
# censoring survival G(TAU) is 0 in the subdistribution data, which breaks IPCW Brier and AUC.
GRID = tuple(float(d) for d in range(1, int(TAU)))

# Sample sizes drawn from the 2020-2021 pool (stratified by year x event)
N_TRAIN = 100_000
N_VAL = 25_000
N_CALIB = 25_000

# Resource limits for a 4 core, 6 GB RAM machine
DUCKDB_MEMORY_LIMIT = "1500MB"
DUCKDB_THREADS = 2
TORCH_THREADS = 2  # shared machine: see docs/design.md (Compute)

# Data layer
N_GAP2022 = 25_000
COHORT_PATH = DATA_PROCESSED / "cohort.parquet"
SPLITS_DIR = DATA_PROCESSED / "splits"
PIPELINE_PATH = DATA_PROCESSED / "feature_pipeline.joblib"
SPLIT_NAMES = ("train", "val", "calib", "test", "gap2022")
