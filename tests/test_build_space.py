"""The Space bundle: an explicit list of files, no patient data, and a reachable address."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


space = _load("build_space", ROOT / "scripts" / "build_space.py")
app = _load("sobrevida_app_address", ROOT / "app" / "app.py")


@pytest.fixture
def fake_root(tmp_path):
    """A repository with every needed file plus some that must stay out of the bundle."""
    root = tmp_path / "repo"
    wanted = [src.relative_to(ROOT) for src in space.bundle_files().values()]
    extra = ["data/processed/cohort.parquet", "results/models/novax_deephit.pt", "plan/PLAN.md"]
    for rel in [*wanted, "app/requirements.txt", *map(Path, extra)]:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("gradio==6.33.0\n")
    return root


def test_same_models_as_the_app():
    assert set(space.MODEL_NAMES) == set(app.MODEL_NAMES)


def test_bundle_has_only_the_listed_files(fake_root, tmp_path):
    out = tmp_path / "space"
    files = space.build(out, fake_root)
    found = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert found == files
    assert {"README.md", "requirements.txt", "app/app.py"} <= set(files)
    assert not any(f.startswith(("data/", "plan/")) or "novax" in f for f in files)
    reqs = (out / "requirements.txt").read_text().splitlines()
    assert reqs[0].startswith("--extra-index-url") and "gradio==6.33.0" in reqs
    (out / "stale.txt").write_text("x")
    space.build(out, fake_root)
    assert not (out / "stale.txt").exists()


def test_refuses_missing_files_and_foreign_folders(fake_root, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "mine.txt").write_text("keep")
    with pytest.raises(SystemExit, match="not a demo bundle"):
        space.build(other, fake_root)
    assert (other / "mine.txt").read_text() == "keep"
    (fake_root / "app/assets/feature_pipeline.joblib").unlink()
    with pytest.raises(SystemExit, match="feature_pipeline"):
        space.build(tmp_path / "space", fake_root)
    assert not (tmp_path / "space").exists()


def test_card_matches_the_pinned_versions():
    card = (ROOT / "app" / "README.md").read_text()
    pins = (ROOT / "app" / "requirements.txt").read_text().splitlines()
    version = next(line.split("==")[1] for line in pins if line.startswith("gradio=="))
    assert f"sdk_version: {version}\n" in card and "app_file: app/app.py\n" in card


def test_address_follows_the_host(monkeypatch):
    for name in ("HOST", "PORT", "GRADIO_SERVER_NAME", "GRADIO_SERVER_PORT"):
        monkeypatch.delenv(name, raising=False)
    assert app.server_address() == ("127.0.0.1", 7860)
    monkeypatch.setenv("GRADIO_SERVER_NAME", "0.0.0.0")  # what HF Spaces sets
    assert app.server_address() == ("0.0.0.0", 7860)
    monkeypatch.setenv("HOST", "127.0.0.1")
    monkeypatch.setenv("PORT", "7999")
    assert app.server_address() == ("127.0.0.1", 7999)
