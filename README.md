# Ile-de-France property prices: an end-to-end dbt project

[![dbt build](https://github.com/shrouk-saad/dvf-idf-dbt-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/shrouk-saad/dvf-idf-dbt-analytics/actions/workflows/ci.yml)

**Live KPI dashboard:** https://shrouk-saad.github.io/dvf-idf-dbt-analytics/ ·
**dbt docs and lineage:** https://shrouk-saad.github.io/dvf-idf-dbt-analytics/dbt-docs/

## The problem

The French land registry publishes every property sale (the DVF open dataset), but the raw
files are hard to use as they are: one transaction is split over many lines (one per parcel,
apartment, parking space or cellar), the price is repeated on every line, and nothing tells
you which lines can be compared. A naive `avg(valeur_fonciere)` per city is wrong by design.

This project turns 2.4 million raw lines into tested, documented tables that answer
**"how much does a square metre cost, where, and how is it moving?"** for the 8
departements of Ile-de-France, 2021 to 2025.

## Architecture

```mermaid
flowchart LR
    A[data.gouv.fr<br/>DVF geolocalised<br/>40 gzip CSV files] -->|scripts/download_dvf.py<br/>idempotent| B[(raw files<br/>read as text)]
    B --> C[stg_dvf__mutation_lines<br/>typed, 1 row per line]
    C --> D[int_dvf__mutations<br/>1 row per transaction]
    D --> E[fct_residential_sales<br/>single-dwelling sales]
    C --> F[dim_communes]
    S[seed: idf_departements] --> F
    E --> G[mart_commune_quarterly_prices]
    E --> H[mart_departement_yearly_kpis]
    F --> G & H
    H --> I[Static KPI dashboard<br/>GitHub Pages]
    E & F --> P[Power BI report<br/>star schema + DAX]
    H -.->|reconciled| P
```

Stack: **dbt Core** on two warehouses with the same models: **DuckDB** (local and CI, free) and
**Snowflake** (see [Same project on Snowflake](#same-project-on-snowflake)). Python for extraction,
loading and the dashboard (Plotly), **Power BI** (semantic model in TMDL, DAX measures, report in
PBIR) on top of the marts, GitHub Actions for CI and publishing.

| Layer | Model | Grain | Materialisation |
|---|---|---|---|
| raw | `source('dvf', 'geo_dvf')` | one raw line, all columns as text | external CSV files |
| staging | `stg_dvf__mutation_lines` | one raw line, typed, with a surrogate key | view |
| intermediate | `int_dvf__mutations` | one transaction (`id_mutation`) | table |
| marts | `fct_residential_sales` | one single-dwelling sale | table |
| marts | `dim_communes` | one commune (INSEE code) | table |
| marts | `mart_commune_quarterly_prices` | commune × quarter × property type | table |
| marts | `mart_departement_yearly_kpis` | departement × year × property type | table |

## Run it in 3 commands

```bash
pip install -r requirements.txt
python scripts/download_dvf.py          # 40 files, about 58 MB
dbt build                               # every model and every test (profiles.yml is read from this folder)
```

Then `python dashboard/build_dashboard.py` writes the dashboard to `site/index.html`, and
`dbt docs generate` followed by `dbt docs serve` opens the lineage graph. A `Makefile` wraps all of it.

## Key numbers (measured on the last local run, 18 December 2026)

| Metric | Value |
|---|---:|
| Raw lines processed | **2,433,220** |
| Transactions after grouping lines | **998,431** |
| Single-dwelling sales kept for price KPIs | **660,561** (66.2% of transactions) |
| Communes covered | 1,287 |
| Rows in the commune × quarter mart | 32,204 |
| dbt models / seeds | 6 models, 1 seed |
| dbt data tests | **37** (all passing), plus a source freshness check |
| dbt unit tests | **3** (all passing), on hand-written rows |
| Full `dbt build` from scratch | **32 s** on a laptop (38 s wall clock) |

### Tests and what they protect

- **Unit tests** ([`models/_unit_tests.yml`](models/_unit_tests.yml)): the business rules are
  checked on a few hand-written rows before any real data is touched. The price of a transaction
  is taken once, not summed over its lines; only simple single-dwelling sales reach the fact table
  (multi-dwelling, off-plan, mixed-use, zero-price and multi-commune transactions are excluded);
  an implausible price per m² is flagged, not deleted. Removing one of these filters from the model
  makes a unit test fail. They run first in `dbt build` (47 nodes, all passing on 22 December 2026).
- **Generic tests:** `unique` and `not_null` on every key, `relationships` (sale → commune →
  departement seed, sale → transaction), `accepted_values` on transaction nature, premises type and
  property type, plus a custom `unique_combination` test on the grain of each mart.
- **Singular tests:**
  - `assert_sales_reconcile_with_mutations`: every source line lands in exactly one transaction,
    and no transaction is created or lost between staging and intermediate.
  - `assert_single_price_per_mutation`: proves the price really is repeated per transaction, which
    makes taking it once (instead of summing it) correct.
  - `assert_outlier_share_below_5pct`: guardrail on the price-per-m² outlier flag.
- **Source freshness:** warns when the newest transaction is older than 400 days (DVF is published
  twice a year with a lag of about six months). Non-blocking in CI.

### What the data revealed while building it

- **223,724 raw lines (9.2%) are exact copies of another line** of the same transaction, with no
  identifier to tell them apart (for example several identical parking spaces sold together).
  They are kept, not deleted, and given a deterministic line number so the staging key is unique.
- **2,766 transactions span more than one commune**, so "the commune of a sale" is not always
  defined: these are kept in the transaction table but excluded from price KPIs.
- **1,456 transactions have no price at all.**
- **9,754 sales (1.5%)** have a price per m² outside 1,000 to 30,000 €: they are flagged
  (`is_price_outlier`) and excluded from medians, never deleted.

### Business insights (from `mart_departement_yearly_kpis`)

- Median price of a Paris apartment: **10,875 €/m² in 2021 → 9,608 €/m² in 2024 (−11.7%)**,
  then **9,726 €/m² in 2025 (+1.2%)**, the first increase over the period.
- Paris apartment sales fell from 30,827 (2021) to 24,789 (2024), then rebounded to **28,706 in 2025 (+15.8%)**.
- Across Ile-de-France, single-dwelling apartment sales dropped **−31.6%** between 2022 and 2024.

## Same project on Snowflake

The same dbt models and the same 37 tests run unchanged on Snowflake with `--target snowflake`.
Only one construct needed a dialect-specific version (a whole-row hash, in `macros/cross_db.sql`,
dispatched with `adapter.dispatch`); everything else is written in SQL both engines accept.

```bash
pip install dbt-snowflake
# one-time setup, as ACCOUNTADMIN: scripts/snowflake_setup.sql
#   (dedicated role, XSMALL warehouse with 60 s auto-suspend, key-pair service user, no password)
export SNOWFLAKE_ACCOUNT=<org-account> SNOWFLAKE_USER=DVF_DBT SNOWFLAKE_PRIVATE_KEY_PATH=<key.p8>
python scripts/load_snowflake.py        # PUT the 40 files to a stage, one COPY INTO RAW.GEO_DVF
dbt build --target snowflake            # every model and every test, in DVF_IDF.ANALYTICS
```

Measured on 18 December 2026 on an XSMALL warehouse (Snowflake trial, AWS Europe):

| Step | Result |
|---|---|
| `load_snowflake.py`: upload and `COPY INTO` of the 40 gzip files | **2,433,220 rows in 13.2 s**, row count checked against the table |
| `dbt build --target snowflake` | **44/44 passing** (1 seed, 6 models, 37 tests) in **17.9 s** |
| Slowest model: `int_dvf__mutations` (2.4 M lines → 998,431 transactions) | 1.8 s |

**Cross-check DuckDB vs Snowflake.** Row counts and control totals were compared table by table.
Every staging, intermediate, dimension and mart table is identical (counts, sums of prices,
surfaces, medians and year-on-year changes). The only difference: **162 of 660,561 sales** have a
price per m² that differs by **0.01 €**. These are values that fall exactly on a half cent (for
example 9,862.025): DuckDB rounds the binary floating-point value, which is slightly below the
half, down; Snowflake rounds it up. No published KPI changes: both marts are identical on the
two engines.

CI keeps running on DuckDB, so the project stays free to run for anyone; the Snowflake target is
run on demand.

## Power BI report

`powerbi/` holds a Power BI project saved in the source-control format (PBIP): the semantic model
as TMDL files and the report as PBIR JSON files, so every measure and visual is reviewable in a diff.
Open `powerbi/DVF Ile-de-France.pbip` in Power BI Desktop and click **Refresh**: the data is read
from the Parquet files in `powerbi/data/` on GitHub, so nothing needs to be configured
(regenerate them with `make powerbi` after a `dbt build`).

| Market overview | Communes | Reconciliation with dbt |
|---|---|---|
| ![Market overview](powerbi/screenshots/1-market-overview.png) | ![Communes](powerbi/screenshots/2-communes.png) | ![Reconciliation with dbt](powerbi/screenshots/3-reconciliation-with-dbt.png) |

- **Star schema:** `Sales` (660,561 rows from `fct_residential_sales`) related to `Communes`
  (`dim_communes`) and a `Calendar` table generated in Power Query.
- **Measures computed from sale-level rows**, not from pre-aggregated marts, so a median stays exact
  for any combination of filters (a median of medians would be wrong): sales count, median price per
  m², median price, median surface, year-over-year change. Same business rule as dbt: price outliers
  excluded.
- **Reconciled with dbt:** the `mart_departement_yearly_kpis` mart is loaded as is, and DAX
  recomputes each of its 80 rows (department x year x property type). All 80 match exactly on sales
  count, median price per m² and median price.

## Modelling decisions

- **Grain first.** Each model documents its grain; the price is only ever read once per transaction.
- **A comparable price per m² needs a comparable sale.** `fct_residential_sales` keeps standard sales
  ("Vente") of exactly one apartment or house, in one commune, with a positive price and surface.
  Parking spaces and cellars sold with the dwelling are allowed, as they are part of most Paris sales.
- **Medians, not averages**, because property prices are heavily right-skewed.
- **Flag, don't delete.** Outliers and duplicate lines stay in the data with a flag, so every
  number can be traced back to the source.

## CI/CD

`.github/workflows/ci.yml` runs on every push, pull request and every Monday: lint and formatting
of the Python scripts (ruff), download (cached), source freshness, `dbt build` (unit tests, models
and data tests), then `dbt docs generate` and the dashboard, which are published
to GitHub Pages from `main`.

## Data source and licence

- Data: "Demandes de valeurs foncières géolocalisées", Etalab / DGFiP, published on
  [data.gouv.fr](https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/)
  under the Licence Ouverte / Open Licence 2.0. Raw data is downloaded at run time and not stored in this
  repository; only the Parquet exports read by the Power BI report are (`powerbi/data/`, 8 MB).
- Code: MIT licence.

## Author

Shrouk Saad, Data Engineer / Analytics Engineer (SQL, dbt, Snowflake, Python, Power BI).
[LinkedIn](https://www.linkedin.com/in/s-shrouk/)
