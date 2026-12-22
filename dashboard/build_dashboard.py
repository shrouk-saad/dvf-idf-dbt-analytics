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
REPO_URL = "https://github.com/shrouk-saad/dvf-idf-dbt-analytics"

# Validated categorical palette, fixed order (one colour per departement, never cycled).
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
BLUE, BLUE_DARK, BLUE_LIGHT = "#257de0", "#0e3d7e", "#84b9f3"
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = "Inter, 'Segoe UI', system-ui, -apple-system, Arial, sans-serif"
MIN_SALES_FOR_RANKING = 50
PLOT_CONFIG = {"displayModeBar": False, "responsive": True}


def style(fig: go.Figure, height: int, y_title: str = "", x_title: str = "") -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        font=dict(family=FONT, color=INK, size=12),
        margin=dict(l=10, r=20, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(
            bgcolor="#ffffff", bordercolor=AXIS, font=dict(family=FONT, color=INK, size=12)
        ),
        legend=dict(
            orientation="h",
            x=0,
            y=1.02,
            yanchor="bottom",
            font=dict(color=MUTED, size=12),
            itemclick="toggle",
            itemdoubleclick="toggleothers",
        ),
    )
    fig.update_yaxes(
        title=dict(text=y_title, font=dict(color=MUTED, size=12)),
        gridcolor=GRID,
        zeroline=False,
        tickfont=dict(color=MUTED),
        automargin=True,
    )
    fig.update_xaxes(
        title=dict(text=x_title, font=dict(color=MUTED, size=12)),
        showgrid=False,
        linecolor=AXIS,
        tickfont=dict(color=MUTED),
        automargin=True,
    )
    return fig


def pct(v: float | None) -> str:
    if v is None or v != v:
        return ""
    arrow = "▲" if v > 0 else ("▼" if v < 0 else "■")
    return f"{arrow} {abs(v):.1f}%"


def main() -> None:
    con = duckdb.connect(str(DB), read_only=True)

    raw_lines, mutations, sales, communes, last_date = con.execute("""
        select
            (select count(*) from stg_dvf__mutation_lines),
            (select count(*) from int_dvf__mutations),
            (select count(*) from fct_residential_sales),
            (select count(*) from dim_communes),
            (select max(mutation_date) from fct_residential_sales)
    """).fetchone()
    last_year = last_date.year
    first_year = con.execute(
        "select min(mutation_year) from mart_departement_yearly_kpis"
    ).fetchone()[0]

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
        order by price desc limit 10
    """).df()

    # Headline: Ile-de-France apartment sales, latest year vs first year
    apt = (
        volumes[volumes.property_type == "Appartement"].set_index("mutation_year").sales.astype(int)
    )
    idf_change = (apt[last_year] / apt[first_year] - 1) * 100

    # 1. Dumbbell: first year vs latest year, apartments, sorted by latest price
    first = dept[dept.mutation_year == first_year].set_index("code_departement")
    latest = dept[dept.mutation_year == last_year].set_index("code_departement")
    order = latest.median_price_per_m2.sort_values().index
    names = [f"{latest.departement_name[c]} ({c})" for c in order]
    fig1 = go.Figure()
    for c, n in zip(order, names, strict=True):
        fig1.add_trace(
            go.Scatter(
                x=[first.median_price_per_m2[c], latest.median_price_per_m2[c]],
                y=[n, n],
                mode="lines",
                line=dict(color=AXIS, width=3),
                hoverinfo="skip",
                showlegend=False,
            )
        )
    fig1.add_trace(
        go.Scatter(
            x=first.median_price_per_m2[order],
            y=names,
            mode="markers",
            name=str(first_year),
            marker=dict(size=12, color=BLUE_LIGHT, line=dict(color="#ffffff", width=2)),
            hovertemplate=f"%{{y}}<br>{first_year}: %{{x:,.0f}} €/m²<extra></extra>",
        )
    )
    changes = (latest.median_price_per_m2[order] / first.median_price_per_m2[order] - 1) * 100
    n_down = int((changes < 0).sum())
    fig1.add_trace(
        go.Scatter(
            x=latest.median_price_per_m2[order],
            y=names,
            mode="markers",
            name=str(last_year),
            marker=dict(size=12, color=BLUE_DARK, line=dict(color="#ffffff", width=2)),
            hovertemplate=f"%{{y}}<br>{last_year}: %{{x:,.0f}} €/m²<extra></extra>",
        )
    )
    # Labels sit to the right of whichever dot is further right, so they never cross a mark.
    label_x = [
        max(a, b)
        for a, b in zip(
            first.median_price_per_m2[order], latest.median_price_per_m2[order], strict=True
        )
    ]
    fig1.add_trace(
        go.Scatter(
            x=label_x,
            y=names,
            mode="text",
            showlegend=False,
            hoverinfo="skip",
            cliponaxis=False,
            text=[
                f"   {v:,.0f} €  ({c:+.1f}%)"
                for v, c in zip(latest.median_price_per_m2[order], changes, strict=True)
            ],
            textposition="middle right",
            textfont=dict(color=MUTED, size=11),
        )
    )
    style(fig1, 400, x_title="Median price per m² of apartments (€)")
    fig1.update_layout(margin=dict(r=150), hovermode="closest")
    fig1.update_xaxes(showgrid=True, gridcolor=GRID, tickformat=",")
    fig1.update_yaxes(showgrid=False)

    # 2. Trend lines by departement
    fig2 = go.Figure()
    for i, (code, g) in enumerate(dept.groupby("code_departement", sort=True)):
        fig2.add_trace(
            go.Scatter(
                x=g.mutation_year,
                y=g.median_price_per_m2,
                name=f"{g.departement_name.iloc[0]} ({code})",
                mode="lines+markers",
                line=dict(width=2, color=PALETTE[i], shape="spline", smoothing=0.6),
                marker=dict(size=8, line=dict(color="#ffffff", width=2)),
                hovertemplate="%{y:,.0f} €/m²",
            )
        )
    style(fig2, 420, y_title="€ per m²")
    fig2.update_layout(hovermode="x unified", legend=dict(y=-0.12, yanchor="top"))
    fig2.update_xaxes(dtick=1)
    fig2.update_yaxes(tickformat=",")

    # 3. Sales volume per year
    fig3 = go.Figure()
    for i, (ptype, label) in enumerate([("Appartement", "Apartments"), ("Maison", "Houses")]):
        g = volumes[volumes.property_type == ptype]
        fig3.add_trace(
            go.Bar(
                x=g.mutation_year,
                y=g.sales,
                name=label,
                marker=dict(color=PALETTE[i], cornerradius=4),
                hovertemplate=f"{label}: %{{y:,}} sales<extra></extra>",
            )
        )
    style(fig3, 380, y_title="Sales")
    fig3.update_layout(barmode="group", bargap=0.35, bargroupgap=0.08, hovermode="x")
    fig3.update_xaxes(dtick=1)
    fig3.update_yaxes(tickformat=",")

    # 4. Most expensive communes
    t = top.iloc[::-1].copy()
    t["commune_name"] = t.commune_name.str.replace(" Arrondissement", "", regex=False)
    fig4 = go.Figure(
        go.Bar(
            x=t.price,
            y=t.commune_name,
            orientation="h",
            marker=dict(color=BLUE, cornerradius=4),
            text=[f"{v:,.0f} €" for v in t.price],
            textposition="outside",
            cliponaxis=False,
            textfont=dict(color=MUTED, size=11),
            customdata=t.sales,
            hovertemplate="%{y}<br>%{x:,.0f} €/m² · %{customdata:,} sales<extra></extra>",
        )
    )
    style(fig4, 380, x_title="€ per m²")
    fig4.update_layout(margin=dict(r=70), hovermode="closest", bargap=0.3)
    fig4.update_xaxes(showgrid=True, gridcolor=GRID, tickformat=",")

    def chart(fig: go.Figure, first_chart: bool = False) -> str:
        return fig.to_html(
            full_html=False, include_plotlyjs=("cdn" if first_chart else False), config=PLOT_CONFIG
        )

    def kpi(label: str, value: str, delta: str = "", note: str = "") -> str:
        d = f'<span class="delta">{html.escape(delta)}</span>' if delta else ""
        return (
            f'<div class="kpi"><div class="kpi-label">{html.escape(label)}</div>'
            f'<div class="kpi-value">{html.escape(value)}</div>'
            f'<div class="kpi-note">{d}{html.escape(note)}</div></div>'
        )

    kpis = "".join(
        [
            kpi(
                f"Paris apartments · median price {last_year}",
                f"{paris[0]:,.0f} €/m²",
                pct(paris[1]),
                f" vs {last_year - 1}",
            ),
            kpi(
                f"Paris apartment sales {last_year}",
                f"{paris[2]:,}",
                pct(paris[3]),
                f" vs {last_year - 1}",
            ),
            kpi(
                f"Île-de-France apartment sales {last_year}",
                f"{apt[last_year]:,}",
                pct(idf_change),
                f" vs {first_year}",
            ),
            kpi("Communes covered", f"{communes:,}", "", "8 departements"),
        ]
    )

    table_rows = "".join(
        f"<tr><td>{html.escape(r.departement_name)}</td><td>{r.mutation_year}</td>"
        f"<td>{r.median_price_per_m2:,.0f}</td><td>{r.sales_count:,}</td>"
        f"<td>{'' if r.price_per_m2_yoy_pct != r.price_per_m2_yoy_pct else f'{r.price_per_m2_yoy_pct:+.1f}%'}</td></tr>"
        for r in dept.itertuples()
    )

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Île-de-France property prices · KPI dashboard</title>
<meta name="description" content="Apartment and house prices in Ile-de-France {first_year}-{last_year}, computed with dbt and DuckDB from the open DVF dataset.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
 :root {{ --ink: {INK}; --muted: {MUTED}; --line: rgba(11,11,11,0.08); --page: #f4f6fa; --blue: {BLUE}; --navy: {BLUE_DARK}; }}
 * {{ box-sizing: border-box; }}
 body {{ margin: 0; font-family: {FONT}; color: var(--ink); background: var(--page); line-height: 1.5;
        -webkit-font-smoothing: antialiased; }}
 a {{ color: var(--blue); text-decoration: none; }} a:hover {{ text-decoration: underline; }}
 .hero {{ background: linear-gradient(135deg, #0b2f63 0%, {BLUE_DARK} 45%, #1b64be 100%); color: #fff; padding: 56px 24px 96px; }}
 .wrap {{ max-width: 1160px; margin: 0 auto; }}
 .eyebrow {{ text-transform: uppercase; letter-spacing: .12em; font-size: 12px; font-weight: 600; opacity: .75; }}
 h1 {{ font-size: clamp(30px, 4.5vw, 46px); line-height: 1.1; margin: 10px 0 14px; font-weight: 700; letter-spacing: -.02em; }}
 .lead {{ max-width: 720px; font-size: 17px; opacity: .88; margin: 0 0 24px; }}
 .chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
 .chip {{ background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.22); border-radius: 999px;
         padding: 6px 14px; font-size: 13px; color: #fff; }}
 a.chip:hover {{ background: rgba(255,255,255,.22); text-decoration: none; }}
 main {{ max-width: 1160px; margin: -64px auto 0; padding: 0 24px 64px; }}
 .card {{ background: #fff; border-radius: 16px; border: 1px solid var(--line);
         box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 8px 24px rgba(16,24,40,.06); padding: 24px; }}
 .flow {{ display: grid; grid-template-columns: 1fr auto 1fr auto 1fr; align-items: start; gap: 12px; }}
 .step-num {{ font-size: clamp(24px, 3vw, 32px); font-weight: 700; letter-spacing: -.02em; color: var(--navy); }}
 .step-label {{ color: var(--muted); font-size: 14px; }}
 .arrow {{ color: {BLUE_LIGHT}; font-size: 28px; line-height: 44px; }}
 .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-top: 16px; }}
 .kpi {{ background: #fff; border-radius: 16px; border: 1px solid var(--line); padding: 20px;
        box-shadow: 0 1px 2px rgba(16,24,40,.04); }}
 .kpi-label {{ color: var(--muted); font-size: 13px; }}
 .kpi-value {{ font-size: 28px; font-weight: 700; letter-spacing: -.02em; margin: 6px 0 4px; }}
 .kpi-note {{ color: var(--muted); font-size: 13px; }}
 .delta {{ font-weight: 600; color: var(--ink); background: #eef3fb; border-radius: 6px; padding: 2px 8px; }}
 .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 16px; }}
 .span-2 {{ grid-column: span 2; }}
 h2 {{ font-size: 18px; margin: 0 0 4px; letter-spacing: -.01em; }}
 .sub {{ color: var(--muted); font-size: 14px; margin: 0 0 12px; }}
 .section-title {{ font-size: 22px; margin: 40px 0 12px; letter-spacing: -.01em; }}
 .defs {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
 .defs h3 {{ font-size: 15px; margin: 0 0 6px; }} .defs p {{ margin: 0; color: #3b3b3b; font-size: 14px; }}
 details summary {{ cursor: pointer; font-weight: 600; }}
 table {{ border-collapse: collapse; width: 100%; font-size: 14px; margin-top: 14px; font-variant-numeric: tabular-nums; }}
 th {{ text-align: right; color: var(--muted); font-weight: 600; font-size: 12px; text-transform: uppercase;
      letter-spacing: .05em; border-bottom: 1px solid #e7e7e7; padding: 8px 12px; }}
 td {{ text-align: right; padding: 8px 12px; border-bottom: 1px solid #f0f0f0; }}
 th:first-child, td:first-child {{ text-align: left; }}
 tbody tr:hover {{ background: #f7f9fd; }}
 code {{ background: #f0f2f6; padding: 1px 6px; border-radius: 4px; font-size: 13px; }}
 footer {{ color: var(--muted); font-size: 13px; text-align: center; padding: 24px; }}
 @media (max-width: 860px) {{
   .kpis {{ grid-template-columns: 1fr 1fr; }} .grid, .defs {{ grid-template-columns: 1fr; }} .span-2 {{ grid-column: auto; }}
   .flow {{ grid-template-columns: 1fr; text-align: center; }} .arrow {{ transform: rotate(90deg); }}
   main {{ padding: 0 12px 48px; }} .card {{ padding: 16px 10px; }} .kpi {{ padding: 14px; }} .kpi-value {{ font-size: 22px; }}
 }}
</style></head>
<body>
<header class="hero"><div class="wrap">
 <div class="eyebrow">Analytics engineering · dbt + DuckDB · open data</div>
 <h1>Île-de-France property prices,<br>{first_year} to {last_year}</h1>
 <p class="lead">How apartment and house prices moved across the 8 departements of the Paris region,
 computed from every notarised sale in the open DVF dataset. Latest transaction in the data:
 {last_date:%d %B %Y}.</p>
 <div class="chips">
  <a class="chip" href="{REPO_URL}">Source code on GitHub</a>
  <a class="chip" href="dbt-docs/">dbt docs and lineage</a>
  <span class="chip">Rebuilt weekly by GitHub Actions</span>
 </div>
</div></header>
<main>
 <section class="card">
  <div class="flow">
   <div><div class="step-num">{raw_lines:,}</div><div class="step-label">raw DVF lines loaded</div></div>
   <div class="arrow">→</div>
   <div><div class="step-num">{mutations:,}</div><div class="step-label">transactions after grouping lines</div></div>
   <div class="arrow">→</div>
   <div><div class="step-num">{sales:,}</div><div class="step-label">comparable single-dwelling sales, basis of every price below</div></div>
  </div>
 </section>
 <div class="kpis">{kpis}</div>
 <div class="grid">
  <section class="card span-2">
   <h2>Apartment prices fell in {n_down} of {len(order)} departements between {first_year} and {last_year}</h2>
   <p class="sub">Median price per m², {first_year} (light) vs {last_year} (dark), sorted by {last_year} price.</p>
   {chart(fig1, first_chart=True)}
  </section>
  <section class="card span-2">
   <h2>Year by year, by departement</h2>
   <p class="sub">Median price per m² of apartments. Click a legend item to hide it, double-click to isolate it.</p>
   {chart(fig2)}
  </section>
  <section class="card">
   <h2>Sales volume</h2>
   <p class="sub">Single-dwelling sales per year, whole region.</p>
   {chart(fig3)}
  </section>
  <section class="card">
   <h2>Most expensive communes in {last_year}</h2>
   <p class="sub">Apartments, communes with at least {MIN_SALES_FOR_RANKING} sales.</p>
   {chart(fig4)}
  </section>
 </div>
 <h2 class="section-title">How the numbers are defined</h2>
 <div class="defs">
  <div class="card"><h3>Single-dwelling sale</h3><p>A DVF transaction of nature "Vente" with exactly one apartment
  or house, no commercial premises, one commune, a positive price and a positive built surface. Parking spaces and
  cellars sold with the dwelling are allowed.</p></div>
  <div class="card"><h3>Price per m²</h3><p>Transaction value divided by the built surface of the dwelling
  (<code>surface_reelle_bati</code>).</p></div>
  <div class="card"><h3>Median price per m²</h3><p>Median over single-dwelling sales, excluding outliers outside
  1,000 to 30,000 €/m². Outliers are flagged, never deleted, in <code>fct_residential_sales</code>.</p></div>
  <div class="card"><h3>Year-over-year change</h3><p>Change of the median versus the previous calendar year,
  same departement and property type.</p></div>
 </div>
 <section class="card" style="margin-top:16px">
  <details><summary>Table view: apartments by departement and year</summary>
  <table><thead><tr><th>Departement</th><th>Year</th><th>Median €/m²</th><th>Sales</th><th>YoY €/m²</th></tr></thead>
  <tbody>{table_rows}</tbody></table></details>
 </section>
</main>
<footer>Data: <a href="https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/">DVF géolocalisées</a>
(Etalab / DGFiP, Licence Ouverte 2.0) · Pipeline and dashboard by Shrouk Saad · <a href="{REPO_URL}">{REPO_URL.removeprefix("https://")}</a></footer>
</body></html>"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    print(f"dashboard written to {OUT} ({OUT.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
