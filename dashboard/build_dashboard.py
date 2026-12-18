"""Build a static KPI dashboard (single HTML file) from the dbt marts.

Run after `dbt build`:  python dashboard/build_dashboard.py
Output: site/index.html (published with GitHub Pages by the CI workflow).
"""
from __future__ import annotations

import html
from pathlib import Path

import duckdb
import plotly.graph_objects as go

DB = Path("data/dvf_idf.duckdb")
OUT = Path("site/index.html")

# Validated categorical palette, fixed order (one colour per departement, never cycled).
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
MIN_SALES_FOR_RANKING = 50


def layout(fig: go.Figure, title: str, y_title: str) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=16, color=TEXT), x=0, xanchor="left"),
        template="plotly_white",
        font=dict(family="Inter, Segoe UI, Arial, sans-serif", color=TEXT, size=12),
        margin=dict(l=60, r=20, t=60, b=40),
        hovermode="x unified",
        legend=dict(orientation="h", y=-0.15, font=dict(color=MUTED)),
        yaxis=dict(title=y_title, gridcolor=GRID, zeroline=False),
        xaxis=dict(gridcolor=GRID),
        height=420,
    )
    return fig


def main() -> None:
    con = duckdb.connect(str(DB), read_only=True)

    kpi = con.execute("""
        select
            (select count(*) from stg_dvf__mutation_lines)                 as raw_lines,
            (select count(*) from int_dvf__mutations)                      as mutations,
            (select count(*) from fct_residential_sales)                   as residential_sales,
            (select max(mutation_date) from fct_residential_sales)         as last_date
    """).fetchone()
    raw_lines, mutations, sales, last_date = kpi
    last_year = last_date.year

    paris = con.execute(f"""
        select median_price_per_m2, price_per_m2_yoy_pct, sales_count, sales_count_yoy_pct
        from mart_departement_yearly_kpis
        where code_departement = '75' and property_type = 'Appartement' and mutation_year = {last_year}
    """).fetchone()

    dept = con.execute("""
        select departement_name, code_departement, mutation_year, median_price_per_m2,
               sales_count, price_per_m2_yoy_pct
        from mart_departement_yearly_kpis
        where property_type = 'Appartement'
        order by code_departement, mutation_year
    """).df()

    volumes = con.execute("""
        select mutation_year, property_type, sum(sales_count) as sales
        from mart_departement_yearly_kpis group by all order by 1, 2
    """).df()

    top = con.execute(f"""
        select commune_name, sum(sales_count) as sales,
               round(sum(median_price_per_m2 * sales_count) / sum(sales_count)) as price
        from mart_commune_quarterly_prices
        where property_type = 'Appartement' and year(mutation_quarter) = {last_year}
        group by commune_name
        having sum(sales_count) >= {MIN_SALES_FOR_RANKING}
        order by price desc limit 15
    """).df()

    # 1. Median price per m2 by departement (apartments)
    fig1 = go.Figure()
    for i, (code, g) in enumerate(dept.groupby("code_departement", sort=True)):
        fig1.add_trace(go.Scatter(
            x=g.mutation_year, y=g.median_price_per_m2, name=f"{g.departement_name.iloc[0]} ({code})",
            mode="lines+markers", line=dict(width=2, color=PALETTE[i]), marker=dict(size=8),
            hovertemplate="%{y:,.0f} €/m²",
        ))
    layout(fig1, "Median price per m² of apartments, by departement", "€ per m²")
    fig1.update_xaxes(dtick=1)

    # 2. Sales volume per year
    fig2 = go.Figure()
    for i, ptype in enumerate(["Appartement", "Maison"]):
        g = volumes[volumes.property_type == ptype]
        fig2.add_trace(go.Bar(
            x=g.mutation_year, y=g.sales, name="Apartments" if ptype == "Appartement" else "Houses",
            marker=dict(color=PALETTE[i], line=dict(color="#ffffff", width=2)),
            hovertemplate="%{y:,} sales",
        ))
    layout(fig2, "Single-dwelling sales per year, Ile-de-France", "Sales")
    fig2.update_layout(barmode="group", bargap=0.3)
    fig2.update_xaxes(dtick=1)

    # 3. Most expensive communes
    fig3 = go.Figure(go.Bar(
        x=top.price[::-1], y=top.commune_name[::-1], orientation="h",
        marker=dict(color=PALETTE[0]), text=[f"{v:,.0f}" for v in top.price[::-1]],
        textposition="outside", cliponaxis=False, customdata=top.sales[::-1],
        hovertemplate="%{y}: %{x:,.0f} €/m² (%{customdata:,} sales)<extra></extra>",
    ))
    layout(fig3, f"Top 15 communes by apartment price per m² in {last_year} (≥ {MIN_SALES_FOR_RANKING} sales)", "")
    fig3.update_layout(hovermode="closest", height=520, margin=dict(l=200, r=80))
    fig3.update_xaxes(title="€ per m² (sales-weighted quarterly medians)")

    def tile(label: str, value: str, note: str = "") -> str:
        return (f'<div class="tile"><div class="label">{html.escape(label)}</div>'
                f'<div class="value">{html.escape(value)}</div><div class="note">{html.escape(note)}</div></div>')

    tiles = "".join([
        tile("Raw DVF lines processed", f"{raw_lines:,}", "2021 to latest release, 8 departements"),
        tile("Transactions (mutations)", f"{mutations:,}", "after grouping lines"),
        tile("Single-dwelling sales kept", f"{sales:,}", "basis of every price KPI"),
        tile(f"Paris apartments, median €/m² {last_year}", f"{paris[0]:,.0f} €",
             f"{paris[1]:+.1f}% vs {last_year - 1}"),
        tile(f"Paris apartment sales {last_year}", f"{paris[2]:,}", f"{paris[3]:+.1f}% vs {last_year - 1}"),
    ])

    table_rows = "".join(
        f"<tr><td>{html.escape(r.departement_name)}</td><td>{r.mutation_year}</td>"
        f"<td>{r.median_price_per_m2:,.0f}</td><td>{r.sales_count:,}</td>"
        f"<td>{'' if r.price_per_m2_yoy_pct != r.price_per_m2_yoy_pct else f'{r.price_per_m2_yoy_pct:+.1f}%'}</td></tr>"
        for r in dept.itertuples()
    )

    charts = "".join(
        f'<section class="card">{fig.to_html(full_html=False, include_plotlyjs=("cdn" if i == 0 else False))}</section>'
        for i, fig in enumerate([fig1, fig2, fig3])
    )

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ile-de-France property prices - KPI dashboard</title>
<style>
 body {{ font-family: Inter, 'Segoe UI', Arial, sans-serif; color: {TEXT}; background: #f7f7f5; margin: 0; }}
 main {{ max-width: 1100px; margin: 0 auto; padding: 32px 20px 60px; }}
 h1 {{ font-size: 26px; margin: 0 0 6px; }} h2 {{ font-size: 18px; margin-top: 36px; }}
 p.sub {{ color: {MUTED}; margin: 0 0 24px; }}
 .tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }}
 .tile, .card {{ background: #fff; border: 1px solid #e6e6e6; border-radius: 10px; padding: 16px; }}
 .card {{ margin-top: 16px; }}
 .label {{ color: {MUTED}; font-size: 13px; }} .value {{ font-size: 26px; font-weight: 600; margin: 6px 0; }}
 .note {{ color: {MUTED}; font-size: 12px; }}
 table {{ border-collapse: collapse; width: 100%; font-size: 13px; background: #fff; }}
 th, td {{ border-bottom: 1px solid #eee; padding: 6px 10px; text-align: right; }}
 th:first-child, td:first-child {{ text-align: left; }}
 dt {{ font-weight: 600; margin-top: 10px; }} dd {{ margin: 2px 0 0 0; color: #333; }}
 a {{ color: #1f66b8; }}
</style></head>
<body><main>
<h1>Ile-de-France property prices</h1>
<p class="sub">Built from the open DVF dataset (Etalab, Licence Ouverte 2.0) with dbt + DuckDB.
Latest transaction in the data: {last_date:%d %B %Y}. Every number on this page is computed by the
pipeline in this repository.</p>
<div class="tiles">{tiles}</div>
{charts}
<h2>KPI definitions</h2>
<dl>
 <dt>Single-dwelling sale</dt><dd>A DVF mutation of nature "Vente" with exactly one apartment or house,
 no commercial premises, one commune, a positive price and a positive built surface. Parking spaces and
 cellars sold with the dwelling are allowed.</dd>
 <dt>Price per m²</dt><dd>Transaction value divided by the built surface (surface réelle bâtie) of the dwelling.</dd>
 <dt>Median price per m²</dt><dd>Median over single-dwelling sales, excluding outliers outside
 1,000 to 30,000 €/m² (flagged, never deleted, in <code>fct_residential_sales</code>).</dd>
 <dt>Year-over-year change</dt><dd>Change of the median versus the previous calendar year, same departement and property type.</dd>
</dl>
<h2>Table view: apartments by departement</h2>
<table><thead><tr><th>Departement</th><th>Year</th><th>Median €/m²</th><th>Sales</th><th>YoY €/m²</th></tr></thead>
<tbody>{table_rows}</tbody></table>
</main></body></html>"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    print(f"dashboard written to {OUT} ({OUT.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
