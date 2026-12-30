from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy import stats

# ==============================================================================
# CONFIGURAZIONE PERCORSI (funziona da qualsiasi cartella di esecuzione)
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parents[2]
CSV_PATH = BASE_DIR / "correlazione_fase5" / "merged_sonarqube_designite_releases.csv"
OUT_DIR = BASE_DIR / "correlazione_fase5" / "regressione_ciclo_di_vita_html"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_HTML = OUT_DIR / "dashboard_ciclo_di_vita_12_repo.html"

# ==============================================================================
# CARICAMENTO E PREPARAZIONE DATI TEMPORALI
# ==============================================================================
df = pd.read_csv(CSV_PATH)
df["commit_dt"] = pd.to_datetime(df["commit_date"], utc=True, errors="coerce")
df = (
    df.dropna(subset=["commit_dt"])
    .sort_values(["repo_key", "commit_dt", "release_order"])
    .reset_index(drop=True)
)

first_dt = df.groupby("repo_key")["commit_dt"].transform("min")
df["days_since_first"] = (df["commit_dt"] - first_dt).dt.total_seconds() / 86400.0
df["years_since_first"] = df["days_since_first"] / 365.25
df["commit_date_str"] = df["commit_dt"].dt.strftime("%Y-%m-%d")
df["tag"] = df["tag_ds"].fillna(df["tag_sq"]).astype(str)

repos = sorted(df["repo_key"].unique())


def classify_trend(slope: float, pval: float, r2: float) -> str:
    if pval < 0.05 and slope > 0:
        return "Crescita significativa"
    if pval < 0.05 and slope < 0:
        return "Riduzione significativa"
    if abs(slope) < 0.05 or r2 < 0.15:
        return "Stabile / piatta"
    if slope > 0:
        return "Lieve aumento (non sig.)"
    return "Lieve calo (non sig.)"


def calc_ols_bundle(x: np.ndarray, y: np.ndarray, dates_str: list) -> dict:
    """Calcola OLS lineare e restituisce retta + intervallo di confidenza al 95%."""
    res = stats.linregress(x, y)
    n = len(x)
    idx_grid = np.linspace(0, len(x) - 1, 200)
    xg = np.linspace(x.min(), x.max(), 200)
    yg = res.intercept + res.slope * xg

    if n > 2 and np.sum((x - x.mean()) ** 2) > 0:
        resid = y - (res.intercept + res.slope * x)
        s_err = np.sqrt(np.sum(resid ** 2) / (n - 2))
        ci = stats.t.ppf(0.975, df=n - 2) * s_err * np.sqrt(
            1 / n + (xg - x.mean()) ** 2 / np.sum((x - x.mean()) ** 2)
        )
    else:
        ci = np.zeros_like(xg)

    # Date interpolate proporzionalmente a xg per disegnare la banda in Plotly
    t_min = pd.to_datetime(dates_str[0])
    t_max = pd.to_datetime(dates_str[-1])
    total_sec = (t_max - t_min).total_seconds()
    grid_dates = [
        (t_min + pd.Timedelta(seconds=total_sec * (val - x.min()) / (x.max() - x.min() if x.max() > x.min() else 1))).strftime("%Y-%m-%d")
        for val in xg
    ]

    return {
        "slope": round(float(res.slope), 4),
        "intercept": round(float(res.intercept), 4),
        "r2": round(float(res.rvalue ** 2), 4),
        "p": round(float(res.pvalue), 5),
        "trend": classify_trend(float(res.slope), float(res.pvalue), float(res.rvalue ** 2)),
        "grid_dates": grid_dates,
        "y_hat": [round(float(v), 4) for v in yg],
        "ci_upper": [round(float(v + c), 4) for v, c in zip(yg, ci)],
        "ci_lower": [round(float(v - c), 4) for v, c in zip(yg, ci)],
    }


# Costruzione struttura JSON embedded nell'HTML
repos_payload = {}
summary_rows = []

for repo in repos:
    g = df[df["repo_key"] == repo].sort_values("commit_dt")
    x = g["years_since_first"].to_numpy(dtype=float)
    dates_list = g["commit_date_str"].tolist()

    y_abs = g["total_architecture_smells"].to_numpy(dtype=float)
    y_dens = g["ds_arch_smells_per_kloc"].to_numpy(dtype=float)
    y_debt = g["sqale_hours"].to_numpy(dtype=float)
    y_debt_kloc = g["sq_hours_per_kloc"].to_numpy(dtype=float)

    ols_abs = calc_ols_bundle(x, y_abs, dates_list)
    ols_dens = calc_ols_bundle(x, y_dens, dates_list)
    ols_debt = calc_ols_bundle(x, y_debt, dates_list)
    ols_debt_kloc = calc_ols_bundle(x, y_debt_kloc, dates_list)

    records = []
    for _, r in g.iterrows():
        records.append({
            "release_order": int(r["release_order"]),
            "tag": str(r["tag"]),
            "date": str(r["commit_date_str"]),
            "days_since_first": round(float(r["days_since_first"]), 1),
            "years_since_first": round(float(r["years_since_first"]), 3),
            "kloc": round(float(r["kloc"]), 3),
            "ncloc": int(r["ncloc"]),
            "total_architecture_smells": int(r["total_architecture_smells"]),
            "ds_arch_smells_per_kloc": round(float(r["ds_arch_smells_per_kloc"]), 3),
            "distinct_packages": int(r["distinct_packages"]),
            "sqale_hours": round(float(r["sqale_hours"]), 2),
            "sq_hours_per_kloc": round(float(r["sq_hours_per_kloc"]), 3),
            "code_smells": int(r["code_smells"]),
            "bugs": int(r["bugs"]),
            "vulnerabilities": int(r["vulnerabilities"]),
        })

    repos_payload[repo] = {
        "repo_key": repo,
        "display_name": str(g["display_name"].iloc[0]),
        "first_date": dates_list[0],
        "last_date": dates_list[-1],
        "span_years": round(float(x.max() - x.min()), 2),
        "records": records,
        "ols": {
            "total_architecture_smells": ols_abs,
            "ds_arch_smells_per_kloc": ols_dens,
            "sqale_hours": ols_debt,
            "sq_hours_per_kloc": ols_debt_kloc,
        },
    }

    summary_rows.append({
        "repo_key": repo,
        "display_name": str(g["display_name"].iloc[0]),
        "span_years": round(float(x.max() - x.min()), 2),
        "first_date": dates_list[0],
        "last_date": dates_list[-1],
        "slope_abs": round(ols_abs["slope"], 3),
        "r2_abs": round(ols_abs["r2"], 3),
        "p_abs": round(ols_abs["p"], 4),
        "trend_abs": ols_abs["trend"],
        "slope_dens": round(ols_dens["slope"], 3),
        "r2_dens": round(ols_dens["r2"], 3),
        "p_dens": round(ols_dens["p"], 4),
        "trend_dens": ols_dens["trend"],
        "slope_debt": round(ols_debt["slope"], 3),
        "r2_debt": round(ols_debt["r2"], 3),
    })

summary_rows = sorted(summary_rows, key=lambda d: d["slope_dens"], reverse=True)

data_json = json.dumps({
    "repos": repos_payload,
    "summary": summary_rows,
    "repo_list": repos,
}, ensure_ascii=False)

# ==============================================================================
# TEMPLATE HTML INTERATTIVO (Plotly.js via CDN)
# ==============================================================================
html_template = f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Dashboard Interattiva — Evoluzione Ciclo di Vita (12 Repo)</title>
  <script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
  <style>
    :root {{
      --bg: #f4f6f9;
      --card: #ffffff;
      --primary: #1d3557;
      --accent: #e76f51;
      --teal: #2a9d8f;
      --text: #1f2937;
      --muted: #6b7280;
      --border: #e5e7eb;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    header {{
      background: var(--primary);
      color: white;
      padding: 20px 28px;
      box-shadow: 0 2px 6px rgba(0,0,0,0.12);
    }}
    header h1 {{
      margin: 0 0 6px 0;
      font-size: 20px;
      font-weight: 700;
    }}
    header p {{
      margin: 0;
      font-size: 13px;
      opacity: 0.85;
    }}
    main {{
      max-width: 1380px;
      margin: 22px auto;
      padding: 0 20px 40px 20px;
    }}
    .tabs {{
      display: flex;
      gap: 10px;
      margin-bottom: 18px;
      flex-wrap: wrap;
    }}
    .tab-btn {{
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--primary);
      padding: 10px 18px;
      border-radius: 8px;
      cursor: pointer;
      font-weight: 600;
      font-size: 14px;
      transition: all 0.15s ease;
    }}
    .tab-btn.active {{
      background: var(--primary);
      color: white;
      border-color: var(--primary);
    }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    .controls {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 18px;
      margin-bottom: 18px;
      display: flex;
      gap: 18px;
      align-items: center;
      flex-wrap: wrap;
    }}
    .controls label {{
      font-size: 13px;
      font-weight: 600;
      color: var(--primary);
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    select {{
      padding: 6px 10px;
      border-radius: 6px;
      border: 1px solid #cbd5e1;
      font-size: 13px;
      background: #fff;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }}
    .kpi {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .kpi .label {{
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    .kpi .value {{
      font-size: 20px;
      font-weight: 700;
      color: var(--primary);
    }}
    .kpi .sub {{
      font-size: 12px;
      color: var(--muted);
      margin-top: 2px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px;
      margin-bottom: 18px;
    }}
    .chart-box {{
      width: 100%;
      height: 460px;
    }}
    .chart-box-tall {{
      width: 100%;
      height: 520px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 12.5px;
    }}
    th, td {{
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      text-align: right;
    }}
    th:first-child, td:first-child,
    th:nth-child(2), td:nth-child(2) {{
      text-align: left;
    }}
    th {{
      background: #f1f5f9;
      color: var(--primary);
      font-weight: 700;
      position: sticky;
      top: 0;
    }}
    tr:hover {{ background: #f8fafc; }}
    .table-wrap {{
      max-height: 420px;
      overflow: auto;
      border: 1px solid var(--border);
      border-radius: 8px;
    }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
    }}
    .badge-up {{ background: #fde8e2; color: #b93815; }}
    .badge-down {{ background: #dff5f1; color: #16655c; }}
    .badge-flat {{ background: #eef2f6; color: #475569; }}
  </style>
</head>
<body>
  <header>
    <h1>Evoluzione Temporale del Ciclo di Vita — Architectural Smells &amp; Technical Debt</h1>
    <p>Dashboard interattiva locale (12 repository, 120 release) • Zoom, pan, hover dettagliato e toggle per metrica e repository</p>
  </header>

  <main>
    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('single')">Singola Repository</button>
      <button class="tab-btn" onclick="switchTab('multi')">Confronto Multi-Repo</button>
      <button class="tab-btn" onclick="switchTab('summary')">Tabella Riepilogativa</button>
    </div>

    <!-- TAB 1: SINGOLA REPOSITORY -->
    <section id="tab-single" class="panel active">
      <div class="controls">
        <label>Repository:
          <select id="repo-select" onchange="renderSingle()"></select>
        </label>
        <label>Metrica Y:
          <select id="metric-select" onchange="renderSingle()">
            <option value="total_architecture_smells">Architectural Smells (totali)</option>
            <option value="ds_arch_smells_per_kloc">Densità Smells / KLOC</option>
            <option value="sqale_hours">Technical Debt (ore SQALE)</option>
            <option value="sq_hours_per_kloc">Technical Debt / KLOC (ore)</option>
          </select>
        </label>
        <label>
          <input type="checkbox" id="toggle-ci" checked onchange="renderSingle()"> Mostra IC 95% OLS
        </label>
        <label>
          <input type="checkbox" id="toggle-tags" checked onchange="renderSingle()"> Mostra etichette tag
        </label>
      </div>

      <div id="single-kpis" class="kpi-grid"></div>

      <div class="card">
        <div id="single-chart" class="chart-box"></div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px 0; font-size:15px; color:var(--primary);">Dettaglio Release</h3>
        <div class="table-wrap">
          <table id="single-table"></table>
        </div>
      </div>
    </section>

    <!-- TAB 2: CONFRONTO MULTI-REPO -->
    <section id="tab-multi" class="panel">
      <div class="controls">
        <label>Metrica confronto:
          <select id="multi-metric-select" onchange="renderMulti()">
            <option value="ds_arch_smells_per_kloc">Densità Smells / KLOC</option>
            <option value="total_architecture_smells">Architectural Smells (totali)</option>
            <option value="sqale_hours">Technical Debt (ore SQALE)</option>
            <option value="sq_hours_per_kloc">Technical Debt / KLOC (ore)</option>
          </select>
        </label>
        <label>
          <input type="checkbox" id="multi-ols" checked onchange="renderMulti()"> Mostra rette OLS tratteggiate
        </label>
        <span style="font-size:12px; color:var(--muted);">Suggerimento: clicca sui nomi in legenda per attivare/disattivare singole repository, doppio clic per isolarne una.</span>
      </div>

      <div class="card">
        <div id="multi-chart" class="chart-box-tall"></div>
      </div>

      <div class="card">
        <div id="slopes-chart" class="chart-box"></div>
      </div>
    </section>

    <!-- TAB 3: RIEPILOGO -->
    <section id="tab-summary" class="panel">
      <div class="card">
        <h3 style="margin:0 0 10px 0; font-size:15px; color:var(--primary);">Riepilogo Regressioni Temporali OLS (ordinate per pendenza densità/KLOC/anno)</h3>
        <div class="table-wrap" style="max-height:560px;">
          <table id="summary-table"></table>
        </div>
      </div>
    </section>
  </main>

  <script>
    const DATA = {data_json};

    const METRIC_LABELS = {{
      total_architecture_smells: "Architectural Smells (totali)",
      ds_arch_smells_per_kloc: "Architectural Smells / KLOC",
      sqale_hours: "Technical Debt (ore SQALE)",
      sq_hours_per_kloc: "Technical Debt / KLOC (ore)"
    }};

    const PALETTE = [
      "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b",
      "#e377c2", "#7f7f7f", "#bcbd22", "#17becf", "#264653", "#e76f51"
    ];

    function init() {{
      const sel = document.getElementById("repo-select");
      DATA.repo_list.forEach(r => {{
        const opt = document.createElement("option");
        opt.value = r;
        opt.textContent = `${{DATA.repos[r].display_name}} (${{r}})`;
        sel.appendChild(opt);
      }});
      sel.value = DATA.repo_list.includes("graphhopper") ? "graphhopper" : DATA.repo_list[0];
      renderSingle();
      renderSummaryTable();
    }}

    function switchTab(name) {{
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
      document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
      const idx = name === "single" ? 0 : (name === "multi" ? 1 : 2);
      document.querySelectorAll(".tab-btn")[idx].classList.add("active");
      document.getElementById("tab-" + name).classList.add("active");
      if (name === "multi") renderMulti();
      if (name === "single") Plotly.Plots.resize("single-chart");
    }}

    function badgeClass(trend) {{
      if (trend.includes("Crescita") || trend.includes("aumento")) return "badge badge-up";
      if (trend.includes("Riduzione") || trend.includes("calo")) return "badge badge-down";
      return "badge badge-flat";
    }}

    function renderSingle() {{
      const repoKey = document.getElementById("repo-select").value;
      const metric = document.getElementById("metric-select").value;
      const showCI = document.getElementById("toggle-ci").checked;
      const showTags = document.getElementById("toggle-tags").checked;
      const repo = DATA.repos[repoKey];
      const ols = repo.ols[metric];
      const recs = repo.records;

      // KPIs
      document.getElementById("single-kpis").innerHTML = `
        <div class="kpi"><div class="label">Arco temporale</div><div class="value">${{repo.span_years}} anni</div><div class="sub">${{repo.first_date}} → ${{repo.last_date}}</div></div>
        <div class="kpi"><div class="label">Pendenza OLS / anno</div><div class="value">${{ols.slope >= 0 ? "+" : ""}}${{ols.slope.toFixed(3)}}</div><div class="sub">${{METRIC_LABELS[metric]}}</div></div>
        <div class="kpi"><div class="label">Bontà di adattamento (R²)</div><div class="value">${{ols.r2.toFixed(3)}}</div><div class="sub">p-value: ${{ols.p.toFixed(4)}}</div></div>
        <div class="kpi"><div class="label">Andamento stimato</div><div class="value" style="font-size:16px;"><span class="${{badgeClass(ols.trend)}}">${{ols.trend}}</span></div><div class="sub">${{recs.length}} release analizzate</div></div>
      `;

      const traces = [];
      if (showCI) {{
        traces.push({{
          x: ols.grid_dates.concat([...ols.grid_dates].reverse()),
          y: ols.ci_upper.concat([...ols.ci_lower].reverse()),
          fill: "toself",
          fillcolor: "rgba(231, 111, 81, 0.14)",
          line: {{ color: "transparent" }},
          name: "IC 95% OLS",
          hoverinfo: "skip"
        }});
      }}

      traces.push({{
        x: ols.grid_dates,
        y: ols.y_hat,
        mode: "lines",
        line: {{ color: "#1d3557", width: 2.2, dash: "dash" }},
        name: `OLS (${{ols.slope >= 0 ? "+" : ""}}${{ols.slope.toFixed(2)}}/anno, R²=${{ols.r2.toFixed(2)}})`,
        hoverinfo: "skip"
      }});

      traces.push({{
        x: recs.map(r => r.date),
        y: recs.map(r => r[metric]),
        mode: showTags ? "lines+markers+text" : "lines+markers",
        text: recs.map(r => r.tag.replace("rel/", "")),
        textposition: "top center",
        textfont: {{ size: 10, color: "#334155" }},
        marker: {{ size: 9, color: "#e76f51", line: {{ color: "#ffffff", width: 1.2 }} }},
        line: {{ color: "#94a3b8", width: 1.4 }},
        name: "Release osservate",
        customdata: recs.map(r => [r.tag, r.kloc, r.total_architecture_smells, r.ds_arch_smells_per_kloc, r.sqale_hours, r.code_smells, r.bugs]),
        hovertemplate:
          "<b>%{{customdata[0]}}</b><br>" +
          "Data: %{{x|%b %Y}}<br>" +
          METRIC_LABELS[metric] + ": <b>%{{y:.3f}}</b><br>" +
          "KLOC: %{{customdata[1]:.2f}}<br>" +
          "Arch. Smells: %{{customdata[2]}} (densità: %{{customdata[3]:.3f}}/KLOC)<br>" +
          "SQALE Debt: %{{customdata[4]:.2f}} h<br>" +
          "Code Smells SQ: %{{customdata[5]}} | Bug: %{{customdata[6]}}<extra></extra>"
      }});

      const layout = {{
        title: `${{repo.display_name}} — ${{METRIC_LABELS[metric]}} nel tempo`,
        xaxis: {{ title: "Data release (Mese Anno)", tickformat: "%b %Y", gridcolor: "#eef2f6" }},
        yaxis: {{ title: METRIC_LABELS[metric], gridcolor: "#eef2f6" }},
        hovermode: "closest",
        legend: {{ orientation: "h", y: -0.22 }},
        margin: {{ t: 50, l: 65, r: 25, b: 85 }},
        paper_bgcolor: "#ffffff",
        plot_bgcolor: "#ffffff"
      }};

      Plotly.newPlot("single-chart", traces, layout, {{ responsive: true, displaylogo: false }});

      // Tabella dettaglio release
      let html = "<thead><tr><th>#</th><th>Tag</th><th>Data</th><th>Giorni da R1</th><th>KLOC</th><th>Arch. Smells</th><th>Smells/KLOC</th><th>SQALE (h)</th><th>SQALE h/KLOC</th><th>Code Smells</th><th>Bug</th></tr></thead><tbody>";
      recs.forEach(r => {{
        html += `<tr><td>${{r.release_order}}</td><td>${{r.tag}}</td><td>${{r.date}}</td><td>${{r.days_since_first}}</td><td>${{r.kloc.toFixed(2)}}</td><td>${{r.total_architecture_smells}}</td><td>${{r.ds_arch_smells_per_kloc.toFixed(3)}}</td><td>${{r.sqale_hours.toFixed(2)}}</td><td>${{r.sq_hours_per_kloc.toFixed(3)}}</td><td>${{r.code_smells}}</td><td>${{r.bugs}}</td></tr>`;
      }});
      html += "</tbody>";
      document.getElementById("single-table").innerHTML = html;
    }}

    function renderMulti() {{
      const metric = document.getElementById("multi-metric-select").value;
      const showOls = document.getElementById("multi-ols").checked;
      const traces = [];

      DATA.repo_list.forEach((rk, i) => {{
        const repo = DATA.repos[rk];
        const recs = repo.records;
        const color = PALETTE[i % PALETTE.length];

        traces.push({{
          x: recs.map(r => r.date),
          y: recs.map(r => r[metric]),
          mode: "lines+markers",
          name: rk,
          legendgroup: rk,
          marker: {{ size: 6, color }},
          line: {{ width: 1.8, color }},
          customdata: recs.map(r => [r.tag, r.kloc, r.sqale_hours]),
          hovertemplate: `<b>${{rk}}</b> — %{{customdata[0]}}<br>Data: %{{x|%b %Y}}<br>${{METRIC_LABELS[metric]}}: <b>%{{y:.3f}}</b><br>KLOC: %{{customdata[1]:.2f}} | SQALE: %{{customdata[2]:.2f}} h<extra></extra>`
        }});

        if (showOls) {{
          const ols = repo.ols[metric];
          traces.push({{
            x: ols.grid_dates,
            y: ols.y_hat,
            mode: "lines",
            name: `${{rk}} (OLS)`,
            legendgroup: rk,
            showlegend: false,
            line: {{ width: 1.1, dash: "dot", color }},
            hoverinfo: "skip"
          }});
        }}
      }});

      Plotly.newPlot("multi-chart", traces, {{
        title: `Confronto Multi-Repo: ${{METRIC_LABELS[metric]}} nel tempo`,
        xaxis: {{ title: "Data release (Mese Anno)", tickformat: "%b %Y", gridcolor: "#eef2f6" }},
        yaxis: {{ title: METRIC_LABELS[metric], gridcolor: "#eef2f6" }},
        hovermode: "closest",
        margin: {{ t: 50, l: 65, r: 25, b: 60 }},
        legend: {{ font: {{ size: 11 }} }}
      }}, {{ responsive: true, displaylogo: false }});

      // Grafico pendenze annue
      const sortedSum = [...DATA.summary].sort((a, b) => a.slope_dens - b.slope_dens);
      const slopeTraces = [{{
        type: "bar",
        orientation: "h",
        y: sortedSum.map(s => s.repo_key),
        x: sortedSum.map(s => metric === "total_architecture_smells" ? s.slope_abs : (metric === "sqale_hours" ? s.slope_debt : s.slope_dens)),
        marker: {{
          color: sortedSum.map(s => {{
            const v = metric === "total_architecture_smells" ? s.slope_abs : (metric === "sqale_hours" ? s.slope_debt : s.slope_dens);
            return v <= 0 ? "#2a9d8f" : "#e76f51";
          }})
        }},
        hovertemplate: "<b>%{{y}}</b><br>Pendenza/anno: <b>%{{x:+.3f}}</b><extra></extra>"
      }}];

      Plotly.newPlot("slopes-chart", slopeTraces, {{
        title: `Pendenza annua stimata (OLS): ${{METRIC_LABELS[metric]}} / anno`,
        xaxis: {{ title: "Variazione per anno (verde = miglioramento, rosso = crescita)", zeroline: true, zerolinecolor: "#1f2937", gridcolor: "#eef2f6" }},
        margin: {{ t: 50, l: 130, r: 25, b: 55 }}
      }}, {{ responsive: true, displaylogo: false }});
    }}

    function renderSummaryTable() {{
      let html = "<thead><tr><th>Repo</th><th>Nome</th><th>Anni</th><th>Prima Data</th><th>Ultima Data</th><th>Slope Ass./anno</th><th>R² Ass.</th><th>Trend Ass.</th><th>Slope Dens./anno</th><th>R² Dens.</th><th>Trend Dens.</th></tr></thead><tbody>";
      DATA.summary.forEach(s => {{
        html += `<tr>
          <td><b>${{s.repo_key}}</b></td>
          <td>${{s.display_name}}</td>
          <td>${{s.span_years}}</td>
          <td>${{s.first_date}}</td>
          <td>${{s.last_date}}</td>
          <td>${{s.slope_abs >= 0 ? "+" : ""}}${{s.slope_abs.toFixed(3)}}</td>
          <td>${{s.r2_abs.toFixed(3)}}</td>
          <td><span class="${{badgeClass(s.trend_abs)}}">${{s.trend_abs}}</span></td>
          <td>${{s.slope_dens >= 0 ? "+" : ""}}${{s.slope_dens.toFixed(3)}}</td>
          <td>${{s.r2_dens.toFixed(3)}}</td>
          <td><span class="${{badgeClass(s.trend_dens)}}">${{s.trend_dens}}</span></td>
        </tr>`;
      }});
      html += "</tbody>";
      document.getElementById("summary-table").innerHTML = html;
    }}

    init();
  </script>
</body>
</html>
"""

OUT_HTML.write_text(html_template, encoding="utf-8")
print(f"Completato! Dashboard HTML salvata in: {OUT_HTML}")
