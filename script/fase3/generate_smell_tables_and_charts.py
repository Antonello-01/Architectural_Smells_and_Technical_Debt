"""
================================================================================
GENERATORE TABELLE, GRAFICI E REPORT EXCEL UNICO (ANALISI D1 E D2)
================================================================================
Descrizione generale:
  Questo script legge i due file CSV globali riepilogativi generati dalla
  pipeline DesigniteJava:
    1) global_architecture_smells_summary.csv
    2) global_architecture_smells_lifecycle.csv
  e genera nella sottocartella `<OUTPUT_DIR>/analysis_outputs/`:
    - Tabelle CSV sintetiche per D1 (Evoluzione) e D2 (Hotspot).
    - Grafici PNG ad alta risoluzione (incluso il confronto sui package più
      critici nell'ultima release).
    - Un unico file Excel completo (`architecture_smells_report_completo.xlsx`)
      contenente tabelle formattate con formule, descrizione chiara dei risultati
      ottenuti e grafici Excel nativi incorporati.

Note di coerenza metodologica:
  - Nel file summary, `total_architecture_smells` rappresenta gli smell attivi
    nello snapshot corrente (`smells_new + smells_persistent`).
  - Gli smell `RESOLVED` indicano gli smell presenti nella release precedente e
    non più rilevati in quella corrente (non rientrano negli smell attivi).
  - Nella prima release (`release_order = 1`), non esistendo una versione
    precedente, tutti gli smell attivi risultano classificati come `NEW`.

Requisiti:
  pip install pandas matplotlib openpyxl
================================================================================
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


# ==============================================================================
# CONFIGURAZIONE PERCORSI
# ==============================================================================
OUTPUT_DIR = Path(
    r"C:\Users\antoc\Desktop\MAGISTRALE\Evoluzione e qualità del software\progetto\output_designite"
)
SUMMARY_CSV = OUTPUT_DIR / "global_architecture_smells_summary.csv"
LIFECYCLE_CSV = OUTPUT_DIR / "global_architecture_smells_lifecycle.csv"
CHARTS_AND_TABLES_DIR = OUTPUT_DIR / "analysis_outputs"
EXCEL_REPORT_PATH = CHARTS_AND_TABLES_DIR / "architecture_smells_report_completo.xlsx"


SMELL_TYPE_COLUMNS = [
    "Cyclic Dependency",
    "Hub-like Dependency",
    "Unstable Dependency",
    "God Component",
    "Feature Concentration",
    "Ambiguous Interface",
    "Scattered Functionality",
    "Dense Structure",
]


def load_datasets(summary_path: Path, lifecycle_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not summary_path.exists():
        raise FileNotFoundError(f"File summary non trovato: {summary_path}")
    if not lifecycle_path.exists():
        raise FileNotFoundError(f"File lifecycle non trovato: {lifecycle_path}")

    summary_df = pd.read_csv(summary_path)
    lifecycle_df = pd.read_csv(lifecycle_path)

    summary_df["release_order"] = pd.to_numeric(summary_df["release_order"], errors="coerce")
    lifecycle_df["release_order"] = pd.to_numeric(lifecycle_df["release_order"], errors="coerce")
    lifecycle_df["status"] = lifecycle_df["status"].astype(str).str.strip().str.upper()

    for col in [
        "total_architecture_smells",
        "distinct_packages",
        "smells_new",
        "smells_persistent",
        "smells_resolved",
    ] + SMELL_TYPE_COLUMNS:
        if col in summary_df.columns:
            summary_df[col] = pd.to_numeric(summary_df[col], errors="coerce").fillna(0)

    if "smell_density_per_package" in summary_df.columns:
        summary_df["smell_density_per_package"] = pd.to_numeric(
            summary_df["smell_density_per_package"], errors="coerce"
        ).fillna(0.0)

    summary_df = summary_df.sort_values(["repo_key", "release_order"]).reset_index(drop=True)
    return summary_df, lifecycle_df


def build_d1_tables(summary_df: pd.DataFrame, out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    repo_rows = []
    for repo_key, grp in summary_df.groupby("repo_key", sort=False):
        first_row = grp.iloc[0]
        last_row = grp.iloc[-1]
        initial_smells = int(first_row["total_architecture_smells"])
        final_smells = int(last_row["total_architecture_smells"])

        repo_rows.append(
            {
                "repo_key": repo_key,
                "display_name": first_row.get("display_name", repo_key),
                "num_releases": len(grp),
                "first_tag": first_row["tag"],
                "last_tag": last_row["tag"],
                "smells_first_release": initial_smells,
                "smells_last_release": final_smells,
                "net_smell_change": final_smells - initial_smells,
                "avg_smell_density": round(float(grp["smell_density_per_package"].mean()), 4),
                "final_smell_density": round(float(last_row["smell_density_per_package"]), 4),
                "total_new": int(grp["smells_new"].sum()),
                "total_persistent": int(grp["smells_persistent"].sum()),
                "total_resolved": int(grp["smells_resolved"].sum()),
            }
        )

    repo_overview_df = pd.DataFrame(repo_rows)
    repo_overview_df.to_csv(out_dir / "d1_repo_evolution_overview.csv", index=False, encoding="utf-8")

    present_smell_cols = [c for c in SMELL_TYPE_COLUMNS if c in summary_df.columns]
    smell_totals = {col: int(summary_df[col].sum()) for col in present_smell_cols}
    smell_types_df = pd.DataFrame(
        [
            {"smell_type": k, "active_occurrences_all_snapshots": v}
            for k, v in sorted(smell_totals.items(), key=lambda x: x[1], reverse=True)
        ]
    )
    smell_types_df.to_csv(out_dir / "d1_smell_types_global.csv", index=False, encoding="utf-8")

    return repo_overview_df, smell_types_df


def build_d2_tables(lifecycle_df: pd.DataFrame, out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = lifecycle_df.copy()
    max_order_by_repo = df.groupby("repo_key")["release_order"].transform("max")
    df["is_final_release"] = df["release_order"] == max_order_by_repo

    pkg_rows = []
    for (repo_key, package), grp in df.groupby(["repo_key", "Package"], dropna=False):
        pkg_str = str(package).strip()
        if not pkg_str:
            continue

        cnt_persistent = int((grp["status"] == "PERSISTENT").sum())
        cnt_new = int((grp["status"] == "NEW").sum())
        cnt_resolved = int((grp["status"] == "RESOLVED").sum())
        active_cumulative = cnt_persistent + cnt_new

        final_active = int(
            (grp["is_final_release"] & grp["status"].isin(["PERSISTENT", "NEW"])).sum()
        )

        top_smells = (
            grp[grp["status"].isin(["PERSISTENT", "NEW"])]["Smell"]
            .value_counts()
            .head(2)
            .to_dict()
        )
        top_smells_str = "; ".join(f"{k} ({v})" for k, v in top_smells.items())

        pkg_rows.append(
            {
                "repo_key": repo_key,
                "Package": pkg_str,
                "active_smells_cumulative": active_cumulative,
                "persistent_count": cnt_persistent,
                "new_count": cnt_new,
                "resolved_count": cnt_resolved,
                "active_smells_last_release": final_active,
                "top_smells_active": top_smells_str,
            }
        )

    hotspot_pkg_df = pd.DataFrame(pkg_rows)
    if not hotspot_pkg_df.empty:
        hotspot_pkg_df = hotspot_pkg_df.sort_values(
            ["persistent_count", "active_smells_cumulative", "active_smells_last_release"],
            ascending=[False, False, False],
        ).reset_index(drop=True)
    hotspot_pkg_df.to_csv(out_dir / "d2_hotspot_packages.csv", index=False, encoding="utf-8")

    smell_status_df = (
        df.groupby(["Smell", "status"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    for col in ["NEW", "PERSISTENT", "RESOLVED"]:
        if col not in smell_status_df.columns:
            smell_status_df[col] = 0
    smell_status_df["active_cumulative"] = smell_status_df["NEW"] + smell_status_df["PERSISTENT"]
    smell_status_df["total_lifecycle_events"] = (
        smell_status_df["NEW"] + smell_status_df["PERSISTENT"] + smell_status_df["RESOLVED"]
    )
    smell_status_df = smell_status_df.sort_values("PERSISTENT", ascending=False).reset_index(drop=True)
    smell_status_df.to_csv(out_dir / "d2_hotspot_smell_types.csv", index=False, encoding="utf-8")

    return hotspot_pkg_df, smell_status_df


def generate_charts(
    summary_df: pd.DataFrame,
    repo_overview_df: pd.DataFrame,
    hotspot_pkg_df: pd.DataFrame,
    out_dir: Path,
) -> None:
    plt.rcParams["figure.dpi"] = 150
    plt.rcParams["axes.grid"] = True
    plt.rcParams["grid.alpha"] = 0.25

    # 1. Totale Architecture Smell attivi per release (D1)
    fig, ax = plt.subplots(figsize=(10, 6))
    for repo_key, grp in summary_df.groupby("repo_key", sort=False):
        ax.plot(
            grp["release_order"],
            grp["total_architecture_smells"],
            marker="o",
            linewidth=1.8,
            label=repo_key,
        )
    ax.set_title("D1 - Evoluzione del totale Architecture Smell attivi per release")
    ax.set_xlabel("Ordine release (1 - 10)")
    ax.set_ylabel("Smell attivi (NEW + PERSISTENT)")
    ax.set_xticks(sorted(summary_df["release_order"].dropna().unique()))
    ax.legend(bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)
    plt.tight_layout()
    plt.savefig(out_dir / "01_d1_total_smells_by_release.png")
    plt.close(fig)

    # 2. Densità smell per package per release (D1)
    fig, ax = plt.subplots(figsize=(10, 6))
    for repo_key, grp in summary_df.groupby("repo_key", sort=False):
        ax.plot(
            grp["release_order"],
            grp["smell_density_per_package"],
            marker="s",
            linewidth=1.8,
            label=repo_key,
        )
    ax.set_title("D1 - Evoluzione della densità di smell per package")
    ax.set_xlabel("Ordine release (1 - 10)")
    ax.set_ylabel("Smell attivi per package distinto")
    ax.set_xticks(sorted(summary_df["release_order"].dropna().unique()))
    ax.legend(bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)
    plt.tight_layout()
    plt.savefig(out_dir / "02_d1_smell_density_by_release.png")
    plt.close(fig)

    # 3. Confronto NEW / PERSISTENT / RESOLVED per repository (D1)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    repos = repo_overview_df["repo_key"].tolist()
    x = range(len(repos))
    new_vals = repo_overview_df["total_new"].tolist()
    pers_vals = repo_overview_df["total_persistent"].tolist()
    res_vals = repo_overview_df["total_resolved"].tolist()

    ax.bar(x, pers_vals, label="PERSISTENT (mantenuti)")
    ax.bar(x, new_vals, bottom=pers_vals, label="NEW (introdotti)")
    bottom_res = [p + n for p, n in zip(pers_vals, new_vals)]
    ax.bar(x, res_vals, bottom=bottom_res, label="RESOLVED (risolti)")

    ax.set_title("D1 - Flusso cumulativo ciclo di vita per repository (10 release)")
    ax.set_xlabel("Repository")
    ax.set_ylabel("Numero occorrenze")
    ax.set_xticks(list(x))
    ax.set_xticklabels(repos, rotation=30, ha="right")
    ax.legend()
    plt.tight_layout()
    plt.savefig(out_dir / "03_d1_lifecycle_flow_per_repo.png")
    plt.close(fig)

    # 4. Top 15 Hotspot Package cumulativi (D2)
    if not hotspot_pkg_df.empty:
        top15 = hotspot_pkg_df.head(15).iloc[::-1]
        labels = [f"{r['repo_key']} :: {r['Package']}" for _, r in top15.iterrows()]

        fig, ax = plt.subplots(figsize=(11, 6.5))
        ax.barh(labels, top15["persistent_count"], label="PERSISTENT")
        ax.barh(labels, top15["new_count"], left=top15["persistent_count"], label="NEW")
        ax.set_title("D2 - Top 15 Package hotspot cumulativi (10 release)")
        ax.set_xlabel("Occorrenze attive nelle release")
        ax.legend()
        plt.tight_layout()
        plt.savefig(out_dir / "04_d2_top_hotspot_packages.png")
        plt.close(fig)

        # 5. Top 15 Hotspot Package nell'ultima release (D2)
        top15_last = (
            hotspot_pkg_df.sort_values(
                ["active_smells_last_release", "persistent_count"], ascending=[False, False]
            )
            .head(15)
            .iloc[::-1]
        )
        labels_last = [f"{r['repo_key']} :: {r['Package']}" for _, r in top15_last.iterrows()]
        fig, ax = plt.subplots(figsize=(11, 6.5))
        ax.barh(labels_last, top15_last["active_smells_last_release"], color="#2b5c8f")
        ax.set_title("D2 - Top 15 Package per smell attivi nell'ultima release (Release 10)")
        ax.set_xlabel("Smell attivi nell'ultima release")
        plt.tight_layout()
        plt.savefig(out_dir / "05_d2_final_release_hotspots.png")
        plt.close(fig)


def auto_adjust_columns(ws, max_width: int = 44) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            if val.startswith("="):
                longest = max(longest, 12)
            else:
                for line in val.splitlines():
                    longest = max(longest, len(line))
        ws.column_dimensions[col_letter].width = min(max(longest + 3, 12), max_width)


def build_consolidated_excel(
    summary_df: pd.DataFrame,
    repo_overview_df: pd.DataFrame,
    hotspot_pkg_df: pd.DataFrame,
    smell_status_df: pd.DataFrame,
    excel_path: Path,
) -> None:
    wb = Workbook()

    # Stili coerenti (palette blu ardesia / grigio tenue)
    navy_fill = PatternFill("solid", fgColor="1F3864")
    sub_fill = PatternFill("solid", fgColor="D9E1F2")
    zebra_fill = PatternFill("solid", fgColor="F7F9FC")
    total_fill = PatternFill("solid", fgColor="EAEEF7")
    note_fill = PatternFill("solid", fgColor="F2F4F8")

    title_font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    sub_font = Font(name="Calibri", size=11, bold=True, color="1F3864")
    bold_font = Font(name="Calibri", size=10, bold=True, color="000000")
    regular_font = Font(name="Calibri", size=10, bold=False, color="000000")

    thin_side = Side(border_style="thin", color="D0D7DE")
    double_bottom = Side(border_style="double", color="1F3864")
    grid_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    total_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=double_bottom)

    # ==========================================================================
    # FOGLIO 1: DASHBOARD E DESCRIZIONE
    # ==========================================================================
    ws_dash = wb.active
    ws_dash.title = "Dashboard_e_Descrizione"
    ws_dash.views.sheetView[0].showGridLines = True

    ws_dash.merge_cells("A1:H1")
    ws_dash["A1"] = "REPORT RIASSUNTIVO ARCHITECTURE SMELLS — EVOLUZIONE (D1) E HOTSPOT (D2)"
    ws_dash["A1"].font = title_font
    ws_dash["A1"].fill = navy_fill
    ws_dash["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_dash.row_dimensions[1].height = 28

    # Sezione KPI calcolati con formule dai fogli di dettaglio
    ws_dash["A3"] = "INDICATORI CHIAVE GLOBALI (10 REPOSITORY × 10 RELEASE)"
    ws_dash["A3"].font = sub_font

    kpis = [
        ("Repository analizzate", "=COUNTA(D1_Evoluzione_Repo!A4:A13)", "0"),
        ("Snapshot totali analizzati", "=SUM(D1_Evoluzione_Repo!C4:C13)", "0"),
        ("Smell attivi (Release 1)", "=D1_Evoluzione_Repo!F14", "#,##0"),
        ("Smell attivi (Release 10)", "=D1_Evoluzione_Repo!G14", "#,##0"),
        ("Variazione netta complessiva", "=D1_Evoluzione_Repo!H14", "+#,##0;-#,##0;0"),
        ("Densità media per package", "=D1_Evoluzione_Repo!I14", "0.00"),
        ("Occorrenze PERSISTENT", "=D1_Evoluzione_Repo!L14", "#,##0"),
        ("Occorrenze NEW", "=D1_Evoluzione_Repo!K14", "#,##0"),
        ("Occorrenze RESOLVED", "=D1_Evoluzione_Repo!M14", "#,##0"),
    ]

    ws_dash["A4"] = "Indicatore"
    ws_dash["B4"] = "Valore"
    for col_idx in (1, 2):
        c = ws_dash.cell(row=4, column=col_idx)
        c.font = header_font
        c.fill = navy_fill
        c.alignment = Alignment(horizontal="left" if col_idx == 1 else "right", vertical="center")

    for idx, (label, formula, num_fmt) in enumerate(kpis, start=5):
        c_lbl = ws_dash.cell(row=idx, column=1, value=label)
        c_val = ws_dash.cell(row=idx, column=2, value=formula)
        c_lbl.font = bold_font
        c_val.font = bold_font
        c_val.number_format = num_fmt
        c_val.alignment = Alignment(horizontal="right")
        fill = zebra_fill if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        c_lbl.fill = fill
        c_val.fill = fill
        c_lbl.border = grid_border
        c_val.border = grid_border

    # Box descrittivo in linguaggio semplice
    ws_dash["D3"] = "DESCRIZIONE SEMPLICE DEI RISULTATI OTTENUTI"
    ws_dash["D3"].font = sub_font

    narrative_lines = [
        (
            "1. Cosa abbiamo analizzato:",
            "Abbiamo analizzato 10 repository Java open source lungo 10 release ciascuna (100 snapshot totali) tramite DesigniteJava.",
        ),
        (
            "2. Evoluzione nel tempo (D1):",
            "Quasi tutti i progetti accumulano debito architetturale nel tempo: gli smell attivi passano da 482 nella prima release a 615 nella decima (+133 netti). Solo commons-codec riduce di 1 smell e commons-cli resta stabile a 2.",
        ),
        (
            "3. Persistenza vs Risoluzione:",
            "La stragrande maggioranza delle occorrenze è PERSISTENT (4.628) contro 728 NEW e appena 113 RESOLVED: una volta introdotto, uno smell architetturale viene raramente rimosso.",
        ),
        (
            "4. Confronto tra progetti (volumi vs densità):",
            "In termini assoluti dominano GraphHopper (217 smell finali) e JUnit 4 (119). Normalizzando per il numero di package, jsoup ha la densità più alta (6,27 smell/package) perché concentra molti smell in pochi package.",
        ),
        (
            "5. Hotspot e tipologie principali (D2):",
            "Le tipologie più diffuse sono Scattered Functionality, Cyclic Dependency e Feature Concentration. I package più critici sono com.graphhopper.routing, com.graphhopper e org.apache.commons.lang3.",
        ),
    ]

    ws_dash["D4"] = "Aspetto"
    ws_dash["E4"] = "Sintesi dei risultati"
    ws_dash.merge_cells("E4:H4")
    for col_idx in range(4, 9):
        c = ws_dash.cell(row=4, column=col_idx)
        c.font = header_font
        c.fill = navy_fill

    for idx, (head_txt, body_txt) in enumerate(narrative_lines, start=5):
        ws_dash.merge_cells(start_row=idx, start_column=5, end_row=idx, end_column=8)
        c_h = ws_dash.cell(row=idx, column=4, value=head_txt)
        c_b = ws_dash.cell(row=idx, column=5, value=body_txt)
        c_h.font = bold_font
        c_b.font = regular_font
        c_h.alignment = Alignment(vertical="top", wrap_text=True)
        c_b.alignment = Alignment(vertical="top", wrap_text=True)
        ws_dash.row_dimensions[idx].height = 34
        for col_idx in range(4, 9):
            cell = ws_dash.cell(row=idx, column=col_idx)
            cell.fill = note_fill if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
            cell.border = grid_border

    ws_dash.column_dimensions["A"].width = 30
    ws_dash.column_dimensions["B"].width = 16
    ws_dash.column_dimensions["C"].width = 4
    ws_dash.column_dimensions["D"].width = 30
    for col_l in ("E", "F", "G", "H"):
        ws_dash.column_dimensions[col_l].width = 22

    # ==========================================================================
    # FOGLIO 2: D1 EVOLUZIONE PER REPOSITORY
    # ==========================================================================
    ws_d1 = wb.create_sheet("D1_Evoluzione_Repo")
    ws_d1.views.sheetView[0].showGridLines = True
    ws_d1.merge_cells("A1:M1")
    ws_d1["A1"] = "D1 — CONFRONTO EVOLUTIVO TRA REPOSITORY (RELEASE 1 VS RELEASE 10)"
    ws_d1["A1"].font = title_font
    ws_d1["A1"].fill = navy_fill
    ws_d1.row_dimensions[1].height = 26

    d1_headers = [
        "Repo Key",
        "Repository",
        "Release",
        "Prima Release",
        "Ultima Release",
        "Smell Iniziali",
        "Smell Finali",
        "Variazione Netta",
        "Densità Media",
        "Densità Finale",
        "Totale NEW",
        "Totale PERSISTENT",
        "Totale RESOLVED",
    ]
    for col_idx, h in enumerate(d1_headers, start=1):
        c = ws_d1.cell(row=3, column=col_idx, value=h)
        c.font = header_font
        c.fill = navy_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws_d1.row_dimensions[3].height = 28

    for r_idx, (_, row) in enumerate(repo_overview_df.iterrows(), start=4):
        vals = [
            row["repo_key"],
            row["display_name"],
            int(row["num_releases"]),
            row["first_tag"],
            row["last_tag"],
            int(row["smells_first_release"]),
            int(row["smells_last_release"]),
            f"=G{r_idx}-F{r_idx}",
            float(row["avg_smell_density"]),
            float(row["final_smell_density"]),
            int(row["total_new"]),
            int(row["total_persistent"]),
            int(row["total_resolved"]),
        ]
        fill = zebra_fill if r_idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        for c_idx, val in enumerate(vals, start=1):
            c = ws_d1.cell(row=r_idx, column=c_idx, value=val)
            c.font = regular_font
            c.fill = fill
            c.border = grid_border
            if c_idx in (3, 6, 7, 11, 12, 13):
                c.number_format = "#,##0"
            elif c_idx == 8:
                c.number_format = "+#,##0;-#,##0;0"
            elif c_idx in (9, 10):
                c.number_format = "0.00"

    tot_row = 4 + len(repo_overview_df)
    ws_d1.cell(row=tot_row, column=1, value="TOTALE / MEDIA")
    ws_d1.cell(row=tot_row, column=3, value=f"=SUM(C4:C{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=6, value=f"=SUM(F4:F{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=7, value=f"=SUM(G4:G{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=8, value=f"=SUM(H4:H{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=9, value=f"=AVERAGE(I4:I{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=10, value=f"=AVERAGE(J4:J{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=11, value=f"=SUM(K4:K{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=12, value=f"=SUM(L4:L{tot_row - 1})")
    ws_d1.cell(row=tot_row, column=13, value=f"=SUM(M4:M{tot_row - 1})")

    for c_idx in range(1, 14):
        c = ws_d1.cell(row=tot_row, column=c_idx)
        c.font = bold_font
        c.fill = total_fill
        c.border = total_border
        if c_idx in (3, 6, 7, 11, 12, 13):
            c.number_format = "#,##0"
        elif c_idx == 8:
            c.number_format = "+#,##0;-#,##0;0"
        elif c_idx in (9, 10):
            c.number_format = "0.00"

    ws_d1.freeze_panes = "A4"
    auto_adjust_columns(ws_d1)

    # Grafico Excel 1: Smell Iniziali vs Finali (posizionato sotto la tabella)
    chart_init_final = BarChart()
    chart_init_final.type = "col"
    chart_init_final.style = 10
    chart_init_final.grouping = "clustered"
    chart_init_final.title = "Confronto Smell Attivi: Prima vs Ultima Release"
    chart_init_final.y_axis.title = "Smell Attivi"
    chart_init_final.x_axis.title = "Repository"
    data_ref = Reference(ws_d1, min_col=6, max_col=7, min_row=3, max_row=tot_row - 1)
    cats_ref = Reference(ws_d1, min_col=1, min_row=4, max_row=tot_row - 1)
    chart_init_final.add_data(data_ref, titles_from_data=True)
    chart_init_final.set_categories(cats_ref)
    chart_init_final.width = 18
    chart_init_final.height = 10
    ws_d1.add_chart(chart_init_final, f"A{tot_row + 2}")

    # Grafico Excel 2: Flusso Ciclo di Vita per Repository
    chart_lc = BarChart()
    chart_lc.type = "col"
    chart_lc.style = 11
    chart_lc.grouping = "stacked"
    chart_lc.overlap = 100
    chart_lc.title = "Ciclo di Vita Cumulativo per Repository (10 Release)"
    chart_lc.y_axis.title = "Occorrenze"
    chart_lc.x_axis.title = "Repository"
    data_lc = Reference(ws_d1, min_col=11, max_col=13, min_row=3, max_row=tot_row - 1)
    chart_lc.add_data(data_lc, titles_from_data=True)
    chart_lc.set_categories(cats_ref)
    chart_lc.width = 18
    chart_lc.height = 10
    ws_d1.add_chart(chart_lc, f"H{tot_row + 2}")

    # Anche nella Dashboard aggiungiamo un grafico riepilogativo (Smell Iniziali vs Finali)
    chart_dash = BarChart()
    chart_dash.type = "col"
    chart_dash.style = 10
    chart_dash.grouping = "clustered"
    chart_dash.title = "Confronto Smell Attivi per Repository (Release 1 vs Release 10)"
    chart_dash.y_axis.title = "Smell Attivi"
    chart_dash.add_data(data_ref, titles_from_data=True)
    chart_dash.set_categories(cats_ref)
    chart_dash.width = 18
    chart_dash.height = 10
    ws_dash.add_chart(chart_dash, "A15")

    # ==========================================================================
    # FOGLIO 3: TIPOLOGIE DI SMELL
    # ==========================================================================
    ws_types = wb.create_sheet("D1_Tipologie_Smell")
    ws_types.views.sheetView[0].showGridLines = True
    ws_types.merge_cells("A1:G1")
    ws_types["A1"] = "DISTRIBUZIONE GLOBALE PER TIPOLOGIA DI ARCHITECTURE SMELL"
    ws_types["A1"].font = title_font
    ws_types["A1"].fill = navy_fill
    ws_types.row_dimensions[1].height = 26

    type_headers = [
        "Tipologia Smell",
        "NEW",
        "PERSISTENT",
        "RESOLVED",
        "Attivi Cumulativi (NEW+PERS)",
        "Quota % su Attivi",
        "Eventi Totali Lifecycle",
    ]
    for c_idx, h in enumerate(type_headers, start=1):
        c = ws_types.cell(row=3, column=c_idx, value=h)
        c.font = header_font
        c.fill = navy_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    tot_types_row = 4 + len(smell_status_df)
    for r_idx, (_, row) in enumerate(smell_status_df.iterrows(), start=4):
        vals = [
            row["Smell"],
            int(row["NEW"]),
            int(row["PERSISTENT"]),
            int(row["RESOLVED"]),
            f"=B{r_idx}+C{r_idx}",
            f"=E{r_idx}/$E${tot_types_row}",
            f"=E{r_idx}+D{r_idx}",
        ]
        fill = zebra_fill if r_idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        for c_idx, val in enumerate(vals, start=1):
            c = ws_types.cell(row=r_idx, column=c_idx, value=val)
            c.font = regular_font
            c.fill = fill
            c.border = grid_border
            if c_idx in (2, 3, 4, 5, 7):
                c.number_format = "#,##0"
            elif c_idx == 6:
                c.number_format = "0.0%"

    ws_types.cell(row=tot_types_row, column=1, value="TOTALE")
    ws_types.cell(row=tot_types_row, column=2, value=f"=SUM(B4:B{tot_types_row - 1})")
    ws_types.cell(row=tot_types_row, column=3, value=f"=SUM(C4:C{tot_types_row - 1})")
    ws_types.cell(row=tot_types_row, column=4, value=f"=SUM(D4:D{tot_types_row - 1})")
    ws_types.cell(row=tot_types_row, column=5, value=f"=SUM(E4:E{tot_types_row - 1})")
    ws_types.cell(row=tot_types_row, column=6, value=f"=SUM(F4:F{tot_types_row - 1})")
    ws_types.cell(row=tot_types_row, column=7, value=f"=SUM(G4:G{tot_types_row - 1})")
    for c_idx in range(1, 8):
        c = ws_types.cell(row=tot_types_row, column=c_idx)
        c.font = bold_font
        c.fill = total_fill
        c.border = total_border
        if c_idx in (2, 3, 4, 5, 7):
            c.number_format = "#,##0"
        elif c_idx == 6:
            c.number_format = "0.0%"

    ws_types.freeze_panes = "A4"
    auto_adjust_columns(ws_types)

    chart_types = BarChart()
    chart_types.type = "bar"
    chart_types.style = 10
    chart_types.title = "Occorrenze Attive per Tipologia di Architecture Smell"
    chart_types.x_axis.title = "Occorrenze Attive (100 snapshot)"
    data_t = Reference(ws_types, min_col=5, max_col=5, min_row=3, max_row=tot_types_row - 1)
    cats_t = Reference(ws_types, min_col=1, min_row=4, max_row=tot_types_row - 1)
    chart_types.add_data(data_t, titles_from_data=True)
    chart_types.set_categories(cats_t)
    chart_types.width = 18
    chart_types.height = 10
    ws_types.add_chart(chart_types, f"A{tot_types_row + 2}")

    # Aggiungiamo il grafico delle tipologie anche nella Dashboard accanto al primo
    chart_dash_types = BarChart()
    chart_dash_types.type = "bar"
    chart_dash_types.style = 10
    chart_dash_types.title = "Tipologie di Architecture Smell più Diffuse"
    chart_dash_types.x_axis.title = "Occorrenze Attive"
    chart_dash_types.add_data(data_t, titles_from_data=True)
    chart_dash_types.set_categories(cats_t)
    chart_dash_types.width = 18
    chart_dash_types.height = 10
    ws_dash.add_chart(chart_dash_types, "E15")

    # ==========================================================================
    # FOGLIO 4: D2 TOP HOTSPOT PACKAGE
    # ==========================================================================
    ws_d2 = wb.create_sheet("D2_Top_Hotspot_Package")
    ws_d2.views.sheetView[0].showGridLines = True
    ws_d2.merge_cells("A1:H1")
    ws_d2["A1"] = "D2 — TOP 30 PACKAGE HOTSPOT (PERSISTENZA CUMULATIVA E ULTIMA RELEASE)"
    ws_d2["A1"].font = title_font
    ws_d2["A1"].fill = navy_fill
    ws_d2.row_dimensions[1].height = 26

    d2_headers = [
        "Repository",
        "Package",
        "PERSISTENT",
        "NEW",
        "Attivi Cumulativi",
        "RESOLVED",
        "Attivi Ultima Release",
        "Smell Principali",
    ]
    for c_idx, h in enumerate(d2_headers, start=1):
        c = ws_d2.cell(row=3, column=c_idx, value=h)
        c.font = header_font
        c.fill = navy_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    top30 = hotspot_pkg_df.head(30)
    for r_idx, (_, row) in enumerate(top30.iterrows(), start=4):
        vals = [
            row["repo_key"],
            row["Package"],
            int(row["persistent_count"]),
            int(row["new_count"]),
            f"=C{r_idx}+D{r_idx}",
            int(row["resolved_count"]),
            int(row["active_smells_last_release"]),
            row["top_smells_active"],
        ]
        fill = zebra_fill if r_idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        for c_idx, val in enumerate(vals, start=1):
            c = ws_d2.cell(row=r_idx, column=c_idx, value=val)
            c.font = regular_font
            c.fill = fill
            c.border = grid_border
            if c_idx in (3, 4, 5, 6, 7):
                c.number_format = "#,##0"

    ws_d2.freeze_panes = "A4"
    auto_adjust_columns(ws_d2, max_width=52)

    chart_d2 = BarChart()
    chart_d2.type = "bar"
    chart_d2.style = 10
    chart_d2.grouping = "stacked"
    chart_d2.overlap = 100
    chart_d2.title = "Top 15 Package Hotspot (PERSISTENT + NEW)"
    chart_d2.x_axis.title = "Occorrenze nelle 10 release"
    max_chart_row = min(18, 3 + len(top30))
    data_d2 = Reference(ws_d2, min_col=3, max_col=4, min_row=3, max_row=max_chart_row)
    cats_d2 = Reference(ws_d2, min_col=2, min_row=4, max_row=max_chart_row)
    chart_d2.add_data(data_d2, titles_from_data=True)
    chart_d2.set_categories(cats_d2)
    chart_d2.width = 20
    chart_d2.height = 11
    ws_d2.add_chart(chart_d2, "J3")

    # ==========================================================================
    # FOGLIO 5: DATI COMPLETI 100 RELEASE
    # ==========================================================================
    ws_raw = wb.create_sheet("Dati_Completi_100_Release")
    ws_raw.views.sheetView[0].showGridLines = True
    raw_cols = list(summary_df.columns)
    for c_idx, col_name in enumerate(raw_cols, start=1):
        c = ws_raw.cell(row=1, column=c_idx, value=col_name)
        c.font = header_font
        c.fill = navy_fill

    for r_idx, (_, row) in enumerate(summary_df.iterrows(), start=2):
        for c_idx, col_name in enumerate(raw_cols, start=1):
            val = row[col_name]
            c = ws_raw.cell(row=r_idx, column=c_idx, value=val)
            c.font = regular_font
            c.border = grid_border
            if col_name == "smell_density_per_package":
                c.number_format = "0.0000"

    ws_raw.freeze_panes = "A2"
    ws_raw.auto_filter.ref = f"A1:{get_column_letter(len(raw_cols))}{len(summary_df) + 1}"
    auto_adjust_columns(ws_raw)

    wb.save(excel_path)


def main() -> None:
    CHARTS_AND_TABLES_DIR.mkdir(parents=True, exist_ok=True)
    summary_df, lifecycle_df = load_datasets(SUMMARY_CSV, LIFECYCLE_CSV)

    repo_overview_df, _ = build_d1_tables(summary_df, CHARTS_AND_TABLES_DIR)
    hotspot_pkg_df, smell_status_df = build_d2_tables(lifecycle_df, CHARTS_AND_TABLES_DIR)
    generate_charts(summary_df, repo_overview_df, hotspot_pkg_df, CHARTS_AND_TABLES_DIR)
    build_consolidated_excel(
        summary_df,
        repo_overview_df,
        hotspot_pkg_df,
        smell_status_df,
        EXCEL_REPORT_PATH,
    )

    print(f"[OK] Tabelle CSV e grafici PNG salvati in: {CHARTS_AND_TABLES_DIR}")
    print(f"[OK] Report Excel unico creato in: {EXCEL_REPORT_PATH}")


if __name__ == "__main__":
    main()