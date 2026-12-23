"""Check that every number with 3 or more decimals in the README and docs/results.md is in the
table it cites.

For each such number the cited tables are the file names (CSV or Markdown, existing in the tables
directory) found in the same line; if the line cites none, in the same paragraph (block of lines
between blank lines); if the paragraph cites none, in the same section (since the last heading).
The number must then appear, rounded to its own number of decimals (absolute value), in one of
those files only. A number with no cited table in scope, or found only in other tables, fails.
Only numbers below 1 are read (every metric is), with a decimal point or, in Portuguese, a comma:
`0.659` or `0,659`. This way `194,612` and `194.612` stay counts.
Run: python scripts/check_readme_numbers.py [--readme FILE ...] [--tables results/tables]
"""

from __future__ import annotations

import argparse
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ("README.md", "docs/results.md")
NUMBER = re.compile(r"(?<![\w.,])[-+]?0[.,](\d{3,})(?!\w|[.,]\d)")
ANY_NUMBER = re.compile(r"\d+\.\d+(?:[eE][-+]?\d+)?|\d+[eE][-+]?\d+")
FILENAME = re.compile(r"[\w.-]+\.(?:csv|md)")


def file_numbers(path: Path) -> list[Decimal]:
    out: list[Decimal] = []
    for tok in ANY_NUMBER.findall(path.read_text(encoding="utf-8")):
        try:
            out.append(abs(Decimal(tok)))
        except ArithmeticError:
            continue
    return out


def cited(text: str, tables: Path) -> set[str]:
    return {n for n in FILENAME.findall(text) if (tables / n).exists()}


def _round(x: Decimal, decimals: int) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def readme_numbers(text: str) -> list[tuple[int, str, int]]:
    found = []
    for i, line in enumerate(text.splitlines(), 1):
        for m in NUMBER.finditer(line):
            found.append((i, m.group(0).lstrip("+").replace(",", "."), len(m.group(1))))
    return found


def scopes(lines: list[str]) -> list[tuple[int, int]]:
    """For each line index, the (start, end) of its paragraph, as line index bounds."""
    out = []
    for i in range(len(lines)):
        a = i
        while a > 0 and lines[a - 1].strip():
            a -= 1
        b = i
        while b + 1 < len(lines) and lines[b + 1].strip():
            b += 1
        out.append((a, b))
    return out


def section_bounds(lines: list[str], i: int) -> tuple[int, int]:
    a = i
    while a > 0 and not lines[a].startswith("#"):
        a -= 1
    b = i
    while b + 1 < len(lines) and not lines[b + 1].startswith("#"):
        b += 1
    return a, b


def check(readme: Path, tables: Path) -> list[tuple[int, str, str]]:
    lines = readme.read_text(encoding="utf-8").splitlines()
    para = scopes(lines)
    cache: dict[str, list[Decimal]] = {}
    problems = []
    for line_no, tok, dec in readme_numbers("\n".join(lines)):
        i = line_no - 1
        files = cited(lines[i], tables)
        if not files:
            a, b = para[i]
            files = cited("\n".join(lines[a : b + 1]), tables)
        if not files:
            a, b = section_bounds(lines, i)
            files = cited("\n".join(lines[a : b + 1]), tables)
        if not files:
            problems.append((line_no, tok, "no table cited in line, paragraph or section"))
            continue
        target = _round(abs(Decimal(tok)), dec)
        ok = False
        for f in files:
            if f not in cache:
                cache[f] = file_numbers(tables / f)
            if any(_round(x, dec) == target for x in cache[f]):
                ok = True
                break
        if not ok:
            problems.append((line_no, tok, f"not in cited {sorted(files)}"))
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--readme", type=Path, nargs="+", default=[ROOT / name for name in DOCUMENTS])
    ap.add_argument("--tables", type=Path, default=ROOT / "results" / "tables")
    args = ap.parse_args()
    failed = False
    for doc in args.readme:
        for line, tok, why in check(doc, args.tables):
            failed = True
            print(f"{doc.name} line {line}: {tok}: {why}")
    if failed:
        return 1
    n = sum(len(readme_numbers(doc.read_text(encoding="utf-8"))) for doc in args.readme)
    print(f"ok: {n} numbers with 3+ decimals, each found in a table cited in its scope")
    return 0


if __name__ == "__main__":
    sys.exit(main())
