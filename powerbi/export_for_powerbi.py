"""Export the dbt marts the Power BI report reads, as Parquet files in powerbi/data/.

Run after `dbt build`. The report loads the sale-level fact table (not the
pre-aggregated marts) so that DAX can compute exact medians for any filter:
a median of medians would be wrong.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "powerbi" / "data"

QUERIES = {
    "fct_residential_sales": """
        select id_mutation, mutation_date, code_commune, property_type, main_rooms,
               surface_m2, price_eur, price_per_m2, has_outbuilding, is_price_outlier
        from fct_residential_sales order by mutation_date, id_mutation""",
    "dim_communes": "select * from dim_communes order by code_commune",
    # exported only to cross-check the DAX measures against the dbt mart
    "mart_departement_yearly_kpis": """
        select * from mart_departement_yearly_kpis
        order by code_departement, mutation_year, property_type""",
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ROOT / "data" / "dvf_idf.duckdb"), read_only=True)
    for name, sql in QUERIES.items():
        target = OUT / f"{name}.parquet"
        con.execute(f"copy ({sql}) to '{target.as_posix()}' (format parquet, compression zstd)")
        rows = con.execute(f"select count(*) from '{target.as_posix()}'").fetchone()[0]
        print(f"{target.relative_to(ROOT)}: {rows:,} rows, {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
