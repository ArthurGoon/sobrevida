"""Cohort construction (docs/design.md, Cohort) from the official Parquet files, with DuckDB.

Reads only the needed columns, applies the inclusion steps in order, records the count after
each step per year, builds `time` and `event` (0 censored at TAU, 1 death, 2 discharge) and
writes `data/processed/cohort.parquet`. `python -m sobrevida.data.cohort` also builds the
splits (see `sobrevida.data.splits`).
"""

from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from sobrevida import config
from sobrevida.data.download import parquet_path

# Binary SIVEP fields (1 yes, 2 no, 9 or empty unknown). Stored as TINYINT in the cohort.
SYMPTOMS = (
    "FEBRE", "TOSSE", "GARGANTA", "DISPNEIA", "DESC_RESP", "SATURACAO",
    "DIARREIA", "VOMITO", "DOR_ABD", "FADIGA", "PERD_OLFT", "PERD_PALA",
)  # fmt: skip
RISK_FACTORS = (
    "CARDIOPATI", "HEMATOLOGI", "SIND_DOWN", "HEPATICA", "ASMA", "DIABETES",
    "NEUROLOGIC", "PNEUMOPATI", "IMUNODEPRE", "RENAL", "OBESIDADE", "PUERPERA",
)  # fmt: skip
OTHER_BINARY = ("NOSOCOMIAL", "VACINA")
BINARY_COLUMNS = SYMPTOMS + RISK_FACTORS + OTHER_BINARY
DOSE_COLUMNS = ("DOSE_1_COV", "DOSE_2_COV", "DOSE_REF", "DOSE_2REF")
RECODED = ("VACINA",)  # recoded from dates, see `_year_query`

# Raw columns read from the Parquet files (everything else is never touched).
RAW_COLUMNS = (
    "NU_NOTIFIC", "DT_UT_DOSE", "HOSPITAL", "DT_INTERNA", "DT_SIN_PRI", "TP_IDADE", "NU_IDADE_N",
    "EVOLUCAO", "DT_EVOLUCA", "VACINA_COV", "CS_SEXO", "CS_RACA", "CS_ZONA", "CS_GESTANT",
    "SG_UF_INTE", "SG_UF_NOT",
) + BINARY_COLUMNS + DOSE_COLUMNS  # fmt: skip

REGION_BY_UF = {
    **dict.fromkeys(("AC", "AP", "AM", "PA", "RO", "RR", "TO"), "N"),
    **dict.fromkeys(("AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"), "NE"),
    **dict.fromkeys(("DF", "GO", "MT", "MS"), "CO"),
    **dict.fromkeys(("ES", "MG", "RJ", "SP"), "SE"),
    **dict.fromkeys(("PR", "RS", "SC"), "S"),
}

FLOW_STEPS = (
    "1_raw_records",
    "2_hospitalized_with_admission_date",
    "3_adult_18_110_years",
    "4_coherent_symptom_to_admission_dates",
    "5_known_outcome_with_valid_date",
    "6_unique_notification_id",
)


def to_subdistribution(time, event, tau: float = config.TAU):
    """Subdistribution (Fine-Gray) data set under administrative censoring only.

    Returns `(time_sd, event_sd)`: deaths keep their time, everything else (discharge or
    censoring) is censored at `tau`. Valid because the censoring function is 1 before `tau`.
    """
    time = np.asarray(time, dtype=float)
    event = np.asarray(event)
    is_death = event == config.EVENT_DEATH
    time_sd = np.where(is_death, time, float(tau))
    event_sd = is_death.astype(int)
    return time_sd, event_sd


def _region_sql() -> str:
    whens = " ".join(f"WHEN '{uf}' THEN '{r}'" for uf, r in REGION_BY_UF.items())
    uf = (
        "COALESCE(NULLIF(TRIM(CAST(SG_UF_INTE AS VARCHAR)), ''), "
        "NULLIF(TRIM(CAST(SG_UF_NOT AS VARCHAR)), ''))"
    )
    return f"CASE UPPER({uf}) {whens} ELSE 'UNK' END"


def _binary_sql(col: str) -> str:
    return f"TRY_CAST(CAST({col} AS VARCHAR) AS TINYINT) AS {col}"


def _dose_date(col: str) -> str:
    """Dose dates are VARCHAR dd/mm/yyyy in the Parquet files."""
    return f"CAST(try_strptime(NULLIF(TRIM(CAST({col} AS VARCHAR)), ''), '%d/%m/%Y') AS DATE)"


COVID_VACCINATION_START = "2021-01-17"  # first vaccination in Brazil
PROTECTION_DELAY_DAYS = 14


def _year_query(path: Path, year: int, tau: float) -> str:
    """SQL creating TEMP table `base` for one year, with step flags.

    Vaccine fields are recoded to be known before the illness. SIVEP completes them after the
    admission (dose dates after admission are common), so the raw flags are not information
    available at admission.

    - A covid dose is valid when its date lies between 2021-01-17 (start of vaccination in
      Brazil) and `DT_SIN_PRI` minus 14 days, both inclusive (protection established before
      the illness). `n_doses` counts valid doses (0 to 4). `covid_vax` is binary: 1 if
      `n_doses` >= 1, else 2. The raw `VACINA_COV` field and later doses are never used for the
      status (they are completed later, mostly for survivors); the raw value is kept as
      `vacina_cov_raw` only for descriptive tables. Doses dated before 2021-01-17 or after the
      cutoff are counted in `n_doses_discarded_early` and `n_doses_discarded_late`.
    - `VACINA` (influenza) stays as reported, except that raw 1 with `DT_UT_DOSE` after
      `DT_SIN_PRI` becomes 2 (no).
    """
    binaries = ",\n    ".join(_binary_sql(c) for c in BINARY_COLUMNS if c not in RECODED)
    dd = ", ".join(f"{_dose_date(c)} AS dd{i}" for i, c in enumerate(DOSE_COLUMNS, 1))
    cols = ", ".join(RAW_COLUMNS)
    ok = (
        f"dd{{i}} >= DATE '{COVID_VACCINATION_START}' "
        f"AND dd{{i}} <= d_sin - {PROTECTION_DELAY_DAYS}"
    )
    valid = " + ".join(f"COALESCE({ok.format(i=i)}, false)::INTEGER" for i in range(1, 5))
    early = " + ".join(
        f"COALESCE(dd{i} < DATE '{COVID_VACCINATION_START}', false)::INTEGER" for i in range(1, 5)
    )
    late = " + ".join(
        f"COALESCE(dd{i} >= DATE '{COVID_VACCINATION_START}' "
        f"AND dd{i} > d_sin - {PROTECTION_DELAY_DAYS}, false)::INTEGER"
        for i in range(1, 5)
    )
    return f"""
CREATE OR REPLACE TEMP TABLE base AS
WITH r AS (
  SELECT {cols}, file_row_number AS frn
  FROM read_parquet('{path.as_posix()}', file_row_number = true)
), p AS (
  SELECT
    frn,
    NULLIF(TRIM(CAST(NU_NOTIFIC AS VARCHAR)), '') AS nu_notific,
    CAST(HOSPITAL AS VARCHAR) AS hosp,
    CAST(DT_INTERNA AS DATE) AS d_int,
    CAST(DT_SIN_PRI AS DATE) AS d_sin,
    CAST(DT_EVOLUCA AS DATE) AS d_evo,
    CAST(DT_UT_DOSE AS DATE) AS d_ut,
    CAST(TP_IDADE AS VARCHAR) AS tp_idade,
    CAST(NU_IDADE_N AS DOUBLE) AS age,
    TRY_CAST(CAST(EVOLUCAO AS VARCHAR) AS INTEGER) AS evo,
    CASE UPPER(CAST(CS_SEXO AS VARCHAR)) WHEN 'M' THEN 1 WHEN 'F' THEN 2 ELSE 9 END AS sex,
    TRY_CAST(CAST(CS_RACA AS VARCHAR) AS TINYINT) AS race,
    TRY_CAST(CAST(CS_ZONA AS VARCHAR) AS TINYINT) AS zone,
    TRY_CAST(CAST(CS_GESTANT AS VARCHAR) AS TINYINT) AS gestant,
    {_region_sql()} AS region,
    TRY_CAST(CAST(VACINA AS VARCHAR) AS TINYINT) AS vac_raw,
    TRY_CAST(CAST(VACINA_COV AS VARCHAR) AS TINYINT) AS vcov_raw,
    {dd},
    {binaries}
  FROM r
), v AS (
  SELECT *, ({valid}) AS n_valid, ({early}) AS n_early, ({late}) AS n_late FROM p
), f AS (
  SELECT *,
    n_valid AS n_doses,
    n_early AS n_doses_discarded_early,
    n_late AS n_doses_discarded_late,
    CASE WHEN n_valid >= 1 THEN 1 ELSE 2 END AS covid_vax,
    CASE WHEN vac_raw = 1 AND d_ut > d_sin THEN 2 ELSE vac_raw END AS VACINA,
    (hosp = '1' AND d_int IS NOT NULL) AS ok2,
    (tp_idade = '3' AND age BETWEEN 18 AND 110) AS ok3,
    (date_diff('day', d_sin, d_int) BETWEEN 0 AND 30) AS ok4,
    (evo IN (1, 2, 3) AND d_evo IS NOT NULL AND d_evo >= d_int) AS ok5
  FROM v
)
SELECT *, COALESCE(ok2, false) AND COALESCE(ok3, false) AND COALESCE(ok4, false)
          AND COALESCE(ok5, false) AS keep5,
       {int(year)} AS year, CAST({float(tau)} AS DOUBLE) AS tau
FROM f
"""


_FINAL_SELECT = """
SELECT
  ({year}::BIGINT * 10000000 + frn)::BIGINT AS row_id,
  {year}::SMALLINT AS year,
  nu_notific,
  los,
  CAST(CASE WHEN los + 0.5 > tau THEN tau ELSE los + 0.5 END AS DOUBLE) AS "time",
  CASE WHEN los + 0.5 > tau THEN 0 WHEN evo = 1 THEN 2 ELSE 1 END::TINYINT AS event,
  age::SMALLINT AS age,
  CASE WHEN age < 40 THEN '18-39' WHEN age < 60 THEN '40-59'
       WHEN age < 80 THEN '60-79' ELSE '80+' END AS age_band,
  region, sex, race, zone, gestant,
  date_diff('day', d_sin, d_int)::SMALLINT AS days_sym,
  n_doses::TINYINT AS n_doses,
  n_doses_discarded_early::TINYINT AS n_doses_discarded_early,
  n_doses_discarded_late::TINYINT AS n_doses_discarded_late,
  covid_vax::TINYINT AS covid_vax,
  vcov_raw::TINYINT AS vacina_cov_raw,
  {binaries}
FROM (
  SELECT *, date_diff('day', d_int, d_evo) AS los
  FROM base
  WHERE keep5
  QUALIFY row_number() OVER (PARTITION BY COALESCE(nu_notific, 'row' || frn) ORDER BY frn) = 1
)
"""


def build_cohort(
    files: dict[int, Path] | None = None,
    out_path: Path | None = None,
    flow_path: Path | None = None,
    summary_path: Path | None = None,
    tau: float = config.TAU,
    memory_limit: str = config.DUCKDB_MEMORY_LIMIT,
    threads: int = config.DUCKDB_THREADS,
) -> pd.DataFrame:
    """Build the cohort Parquet and the flow and summary tables. Returns the flow table."""
    files = files or {y: parquet_path(y) for y in config.YEARS}
    out_path = out_path or config.COHORT_PATH
    flow_path = flow_path or config.TABLES / "cohort_flow.csv"
    summary_path = summary_path or config.TABLES / "cohort_summary.csv"
    for p in (out_path.parent, flow_path.parent, summary_path.parent):
        p.mkdir(parents=True, exist_ok=True)
    parts = out_path.parent / "_cohort_parts"
    shutil.rmtree(parts, ignore_errors=True)
    parts.mkdir(parents=True)
    tmp_dir = out_path.parent / "_duckdb_tmp"

    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{memory_limit}'")
    con.execute(f"SET threads = {int(threads)}")
    con.execute(f"SET temp_directory = '{tmp_dir.as_posix()}'")

    flow_rows = []
    summary_rows = []
    recoding_rows = []
    lethality_rows = []
    binaries = ", ".join(BINARY_COLUMNS)
    try:
        for year in sorted(files):
            con.execute(_year_query(files[year], year, tau))
            n1, n2, n3, n4, n5 = con.execute(
                """
                SELECT count(*),
                  count(*) FILTER (WHERE COALESCE(ok2, false)),
                  count(*) FILTER (WHERE COALESCE(ok2, false) AND COALESCE(ok3, false)),
                  count(*) FILTER (WHERE COALESCE(ok2, false) AND COALESCE(ok3, false)
                                   AND COALESCE(ok4, false)),
                  count(*) FILTER (WHERE keep5)
                FROM base
                """
            ).fetchone()
            part = parts / f"{year}.parquet"
            sel = _FINAL_SELECT.format(year=year, binaries=binaries)
            con.execute(f"COPY ({sel}) TO '{part.as_posix()}' (FORMAT parquet)")
            n6 = con.execute(f"SELECT count(*) FROM read_parquet('{part.as_posix()}')").fetchone()[
                0
            ]
            counts = (n1, n2, n3, n4, n5, n6)
            flow_rows += [(year, s, int(n)) for s, n in zip(FLOW_STEPS, counts, strict=True)]
            summary_rows.append(_summarize(con, part, year, n4, n5))
            rec, leth = _vaccine_tables(con, part, year)
            recoding_rows.append(rec)
            lethality_rows += leth
        con.execute(
            f"COPY (SELECT * FROM read_parquet('{(parts / '*.parquet').as_posix()}') "
            f"ORDER BY row_id) TO '{out_path.as_posix()}' (FORMAT parquet)"
        )
    finally:
        con.close()
        shutil.rmtree(parts, ignore_errors=True)
        shutil.rmtree(tmp_dir, ignore_errors=True)

    flow = pd.DataFrame(flow_rows, columns=["year", "step", "n_remaining"])
    flow.to_csv(flow_path, index=False)
    pd.DataFrame(summary_rows).to_csv(summary_path, index=False)
    pd.DataFrame(recoding_rows).to_csv(summary_path.parent / "vaccine_recoding.csv", index=False)
    pd.DataFrame(lethality_rows).to_csv(summary_path.parent / "vaccine_lethality.csv", index=False)
    return flow


def _summarize(con, part: Path, year: int, n4: int, n5: int) -> dict:
    row = con.execute(
        f"""
        SELECT count(*),
          100.0 * avg((event = {config.EVENT_DEATH})::INTEGER),
          100.0 * avg((event = {config.EVENT_DISCHARGE})::INTEGER),
          100.0 * avg((event = {config.EVENT_CENSORED})::INTEGER),
          median(los), median(age)
        FROM read_parquet('{part.as_posix()}')
        """
    ).fetchone()
    return {
        "year": year,
        "n": int(row[0]),
        "pct_death": row[1],
        "pct_discharge": row[2],
        "pct_censored_60": row[3],
        "median_los_days": row[4],
        "median_age": row[5],
        "pct_excluded_step5": 100.0 * (n4 - n5) / n4 if n4 else float("nan"),
    }


def _vaccine_tables(con, part: Path, year: int) -> tuple[dict, list[dict]]:
    """Recoding counts and death share by vaccination status and age band (covid and flu)."""
    f = f"read_parquet('{part.as_posix()}')"
    n, raw1, yes, late, early = con.execute(
        f"""
        SELECT count(*), count(*) FILTER (WHERE vacina_cov_raw = 1),
          count(*) FILTER (WHERE covid_vax = 1),
          COALESCE(sum(n_doses_discarded_late), 0), COALESCE(sum(n_doses_discarded_early), 0)
        FROM {f}
        """
    ).fetchone()
    rec = {
        "year": year,
        "n": int(n),
        "n_raw_vacina_cov_1": int(raw1),
        "n_covid_yes": int(yes),
        "n_doses_discarded_late": int(late),
        "n_doses_discarded_before_2021_01_17": int(early),
    }
    names = {1: "yes", 2: "no"}
    leth = []
    for vaccine, expr in (
        ("covid", "covid_vax"),
        ("flu", "CASE WHEN VACINA IN (1, 2) THEN VACINA ELSE 9 END"),
    ):
        rows = con.execute(
            f"""
            SELECT {expr} AS st, age_band, count(*),
              100.0 * avg((event = {config.EVENT_DEATH})::INTEGER)
            FROM {f} GROUP BY 1, 2 ORDER BY 1, 2
            """
        ).fetchall()
        leth += [
            {
                "year": year,
                "vaccine": vaccine,
                "status": names.get(int(st), "unk"),
                "age_band": band,
                "n": int(c),
                "pct_death": d,
            }
            for st, band, c, d in rows
        ]
    return rec, leth


def main() -> None:
    flow = build_cohort()
    print(flow.pivot(index="step", columns="year", values="n_remaining").to_string())
    from sobrevida.data.splits import build_splits

    build_splits()


if __name__ == "__main__":
    main()
