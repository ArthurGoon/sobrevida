"""Gather the demo in one folder, ready for a Hugging Face Space. Nothing is uploaded.

Usage:  PYTHONPATH=src .venv/bin/python scripts/build_space.py [OUT]   (default: dist/space)

Only an explicit list of files is copied: the app, the package, the six trained models, the fitted
feature pipeline and two aggregate tables. No patient-level file is ever on that list.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from sobrevida.models import registry

ROOT = Path(__file__).resolve().parents[1]
MODEL_NAMES = ("finegray", "coxcs", "rsf", "deepsurv", "deephit", "loghaz")
TABLES = ("in_distribution.csv", "conformal_coverage.csv")
# Spaces on free hardware have no GPU: the CPU build of torch is about ten times smaller.
TORCH_INDEX = "--extra-index-url https://download.pytorch.org/whl/cpu"


def bundle_files(root: Path = ROOT) -> dict[str, Path]:
    """Path inside the bundle -> source file."""
    files = {
        "README.md": root / "app" / "README.md",
        "LICENSE": root / "LICENSE",
        "app/app.py": root / "app" / "app.py",
        "app/assets/feature_pipeline.joblib": root / "app" / "assets" / "feature_pipeline.joblib",
    }
    for path in sorted((root / "src" / "sobrevida").rglob("*.py")):
        files[path.relative_to(root).as_posix()] = path
    for name in MODEL_NAMES:
        rel = f"results/models/{registry.model_path(name)}"
        files[rel] = root / rel
    for name in TABLES:
        files[f"results/tables/{name}"] = root / "results" / "tables" / name
    return files


def build(out: Path, root: Path = ROOT) -> list[str]:
    """Write the bundle in ``out`` (replaced if it is an earlier bundle). Returns its files."""
    files = bundle_files(root)
    missing = [rel for rel, src in files.items() if not src.is_file()]
    if missing:
        raise SystemExit(
            "missing files (run `make train` and `make app-assets` first): " + ", ".join(missing)
        )
    if out.exists():
        if any(out.iterdir()) and not (out / "app" / "app.py").is_file():
            raise SystemExit(f"{out} exists and is not a demo bundle; remove it or choose another")
        shutil.rmtree(out)
    for rel, src in files.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
    pins = (root / "app" / "requirements.txt").read_text(encoding="utf-8")
    (out / "requirements.txt").write_text(f"{TORCH_INDEX}\n{pins}", encoding="utf-8")
    return sorted([*files, "requirements.txt"])


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "space"
    files = build(out)
    size = sum((out / rel).stat().st_size for rel in files)
    print(f"{len(files)} files, {size / 1e6:.0f} MB in {out}")


if __name__ == "__main__":
    main()
