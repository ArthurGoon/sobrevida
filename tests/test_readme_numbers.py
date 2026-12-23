import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_readme_numbers as crn  # noqa: E402


def test_readme_numbers_come_from_tables():
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_readme_numbers.py")],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr


def _setup(tmp_path, readme_text):
    tables = tmp_path / "t"
    tables.mkdir()
    (tables / "a.csv").write_text("x\n0.65912\n-0.0065\n")
    (tables / "b.csv").write_text("x\n0.777\n")
    readme = tmp_path / "R.md"
    readme.write_text(readme_text)
    return readme, tables


def test_checker_accepts_cited_numbers(tmp_path):
    readme, tables = _setup(tmp_path, "From `a.csv`: 0.659 and +0.0065 and 0.5.\n")
    assert crn.check(readme, tables) == []


def test_checker_flags_number_in_other_table_only(tmp_path):
    readme, tables = _setup(tmp_path, "From `a.csv`: 0.659 but also 0.777.\n")
    assert [(p[0], p[1]) for p in crn.check(readme, tables)] == [(1, "0.777")]


def test_checker_flags_number_without_citation(tmp_path):
    readme, tables = _setup(tmp_path, "# Title\n\nNo source here: 0.659.\n")
    assert [(p[0], p[1]) for p in crn.check(readme, tables)] == [(3, "0.659")]


def test_checker_uses_paragraph_then_section(tmp_path):
    text = "# S\n\nSource `a.csv`.\n\n| m | v |\n|---|---|\n| x | 0.659 |\n\nAfter break 0.659.\n"
    readme, tables = _setup(tmp_path, text)
    assert crn.check(readme, tables) == []


def test_checker_reads_decimal_comma_but_not_thousands(tmp_path):
    text = "De `a.csv`: 0,659, depois 0,777, em 194,612 admissions e 194.612 internações.\n"
    assert [n[1] for n in crn.readme_numbers(text)] == ["0.659", "0.777"]
    readme, tables = _setup(tmp_path, "De `a.csv`: 0,659 e 0,777.\n")
    assert [p[1] for p in crn.check(readme, tables)] == ["0.777"]
