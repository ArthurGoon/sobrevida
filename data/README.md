# Data

## Source

- Dataset: "Banco de dados da Síndrome Respiratória Aguda Grave (SRAG) - 2019 a 2026", Ministry of Health of Brazil, SIVEP-Gripe.
- Portal page: https://dadosabertos.saude.gov.br/dataset/srag-2019-a-2026 (the old address opendatasus.saude.gov.br now redirects to dadosabertos.saude.gov.br).
- License: Creative Commons Attribution (`cc-by`, as declared in the dataset metadata).
- Publisher: Datasus, area CGIAE/DAENT/SVSA. Contact: dadosabertos@saude.gov.br.
- Anonymised by the publisher under LGPD (Law 13.709/2018). This project never shows individual records; the demo uses synthetic patients.
- Accessed: 2026-12-06.
- Release used: the frozen yearly files published on 2026-03-25 with snapshot date 23/03/2026. The portal states that 2019 to 2024 are frozen ("congelados") and no longer updated, so these files should stay identical.

The publisher provides each year as CSV, JSON, XML and Parquet. The pipeline reads the official Parquet files (about 300 MB in total instead of 4.3 GB of CSV) with DuckDB, selecting only the needed columns. The CSVs were downloaded once to check that both formats hold the same rows (table below) and then removed.

## Files

Base URL: `https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SRAG/`

| File | Path under base URL | Bytes | Rows | SHA-256 |
|---|---|---:|---:|---|
| INFLUD20-23-03-2026.parquet | 2020/ | 87148508 | 1206920 | 371723b91c0e4de1ae4067c8a6ee04887430869fa8d3c561d4b9106fb89e0c0b |
| INFLUD21-23-03-2026.parquet | 2021/ | 127023754 | 1745672 | ecad01062f23715551a1e5e82fa1d9b28f0ea25e2c486a49518a15bf489ee790 |
| INFLUD22-23-03-2026.parquet | 2022/ | 43750567 | 560577 | 93aab4d4ef3ad87250d0179935156329f02a3b6947341654c06c1be26e67b9f1 |
| INFLUD23-23-03-2026.parquet | 2023/ | 22121151 | 279453 | 3adfca92884f4b213caaf81b1adf83e18416b19842c273a7e20c4ba9c9440070 |
| INFLUD24-23-03-2026.parquet | 2024/ | 21222050 | 267986 | 015135a33779ce28e2a0c43a83c06b7e76c11144ec47463a54687f8ca5e23f5a |
| dicionario-de-dados-2019-a-2025.pdf | (root) | 1052922 | | 6b92d438cf1cab28cd3719a7bcc48df3c269cf271f7c8181e334db2e849a0e35 |
| ficha-de-notificacao-2025.pdf | (root) | 718985 | | 6b3f4a3244487ba14747a768c212b2ad9b894db339df4b62d51043f637c29789 |

CSV cross-check (semicolon separated, UTF-8, read with DuckDB `read_csv(all_varchar=true)`):

| File | Bytes | Rows | Same row count as Parquet | SHA-256 |
|---|---:|---:|---|---|
| INFLUD20-23-03-2026.csv | 1259748695 | 1206920 | yes | 75fd5cf13befd9712252f67fd92745d7c4638274db21b79a829b6682f7b67e50 |
| INFLUD21-23-03-2026.csv | 1825519583 | 1745672 | yes | c64f07dbd4a95b85c29b1c6d2a97d560d65b0604a1b2bf91ed4bae5ad4c379cf |
| INFLUD22-23-03-2026.csv | 623026503 | 560577 | yes | 57250ce92b916b4f929f21e61c6ea35d3bbdaca3d8e7113c8959272292c8a320 |
| INFLUD23-23-03-2026.csv | 316216304 | 279453 | yes | 639b748fb2838336bbaf0882608159790274734b21abdb02b303ee6076bb5e4a |
| INFLUD24-23-03-2026.csv | 302245508 | 267986 | yes | b516f6eae61203dae757c3fef0f46a8b61f9de202199c7b8e682212a0d94a8a4 |

The CSVs are not used by the pipeline. They were deleted from `data/raw/` after this check (2026-12-06); the hashes above are kept to validate a new download if anyone wants to repeat the comparison.

All five Parquet files share the same 194 columns. One file per epidemiological year of symptom onset.

## Layout

- `data/raw/`: downloaded files, not versioned (`.gitignore`). Recreate with `make data`, which downloads only missing files and checks the SHA-256 values above.
- `data/processed/`: cohort and splits produced by `make cohort`, not versioned.

## Fields used

Codes from the data dictionary (`dicionario-de-dados-2019-a-2025.pdf`):

- `HOSPITAL` (field 48): 1 yes, 2 no, 9 unknown. Cohort keeps 1.
- `DT_INTERNA` (field 49): admission date. Time zero.
- `EVOLUCAO` (field 82): 1 cure (discharge), 2 death, 3 death from other causes, 9 unknown.
- `DT_EVOLUCA` (field 83): date of discharge or death.
- `CLASSI_FIN` (field 80): final classification (1 influenza, 2 other respiratory virus, 3 other agent, 4 unspecified, 5 COVID-19). Known only after laboratory work, so it is not a predictor; used only for descriptive tables.
- Predictors are restricted to information meant to be available at admission. See `docs/design.md` (Predictors) for the full list and the excluded post-admission fields.
