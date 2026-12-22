.PHONY: setup data build docs dashboard all clean snowflake powerbi lint
export DBT_PROFILES_DIR := .

setup:      ## install dependencies
	pip install -r requirements.txt -r requirements-dev.txt
data:       ## download the raw DVF files (idempotent)
	python scripts/download_dvf.py
build:      ## run every model and every test
	dbt source freshness || true
	dbt build
docs:       ## browse the dbt documentation and lineage
	dbt docs generate && dbt docs serve
dashboard:  ## build site/index.html from the marts
	python dashboard/build_dashboard.py
all: data build dashboard
clean:
	rm -rf target data/dvf_idf.duckdb site
powerbi:    ## export the Parquet files read by the Power BI report
	python powerbi/export_for_powerbi.py
snowflake:  ## same models on Snowflake (needs the SNOWFLAKE_* variables, see README)
	python scripts/load_snowflake.py
	dbt build --target snowflake
lint:   ## code style and common bug patterns (ruff)
	ruff check . && ruff format --check .
