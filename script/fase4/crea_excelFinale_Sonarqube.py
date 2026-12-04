import pandas as pd
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.chart import BarChart, LineChart, Reference


def build_sonarqube_analysis_excel(
    input_csv: str = "global_sonarqube_metrics.csv",
    output_xlsx: str = "sonarqube_analisi_confronto_100_release.xlsx",
) -> str:
    df = pd.read_csv(input_csv)
    df = df.sort_values(["repo_key", "release_order"]).reset_index(drop=True)

    # Metriche normalizzate per KLOC (1.000 righe di codice non commentato)
    df["kloc"] = np.where(df["ncloc"] > 0, df["ncloc"] / 1000.0, 0.0)
    df["complexity_per_kloc"] = np.where(df["kloc"] > 0, df["complexity"] / df["kloc"], 0.0)
    df["cog_comp_per_kloc"] = np.where(df["kloc"] > 0, df["cognitive_complexity"] / df["kloc"], 0.0)
    df["smells_per_kloc"] = np.where(df["kloc"] > 0, df["code_smells"] / df["kloc"], 0.0)
    df["bugs_per_kloc"] = np.where(df["kloc"] > 0, df["bugs"] / df["kloc"], 0.0)
    df["violations_per_kloc"] = np.where(df["kloc"] > 0, df["violations"] / df["kloc"], 0.0)

    # Aggregazione per repository
    repo_summary_rows = []
    for repo, g in df.groupby("repo_key", sort=False):
        g = g.sort_values("release_order")
        r1 = g.iloc[0]
        r10 = g.iloc[-1]
        ncloc_growth = ((r10["ncloc"] - r1["ncloc"]) / r1["ncloc"]) if r1["ncloc"] else 0.0
        comp_growth = ((r10["complexity"] - r1["complexity"]) / r1["complexity"]) if r1["complexity"] else 0.0
        tot_ncloc = g["ncloc"].sum()
        tot_kloc = tot_ncloc / 1000.0
        repo_summary_rows.append({
            "repo_key": repo,
            "releases": int(len(g)),
            "r1_tag": str(r1["tag"]),
            "r10_tag": str(r10["tag"]),
            "r1_ncloc": int(r1["ncloc"]),
            "r10_ncloc": int(r10["ncloc"]),
            "ncloc_growth": float(ncloc_growth),
            "mean_ncloc": float(g["ncloc"].mean()),
            "max_ncloc": int(g["ncloc"].max()),
            "mean_complexity": float(g["complexity"].mean()),
            "comp_growth": float(comp_growth),
            "comp_per_kloc": float(g["complexity"].sum() / tot_kloc) if tot_kloc else 0.0,
            "mean_cognitive_complexity": float(g["cognitive_complexity"].mean()),
            "mean_dup_density": float(g["duplicated_lines_density"].mean()),
            "mean_debt_ratio": float(g["sqale_debt_ratio"].mean()),
            "mean_code_smells": float(g["code_smells"].mean()),
            "total_code_smells": int(g["code_smells"].sum()),
            "smells_per_kloc": float(g["code_smells"].sum() / tot_kloc) if tot_kloc else 0.0,
            "mean_bugs": float(g["bugs"].mean()),
            "total_bugs": int(g["bugs"].sum()),
            "bugs_per_kloc": float(g["bugs"].sum() / tot_kloc) if tot_kloc else 0.0,
            "total_vulnerabilities": int(g["vulnerabilities"].sum()),
            "total_violations": int(g["violations"].sum()),
            "total_sqale_hours": float(g["sqale_hours"].sum()),
        })
    repo_df = pd.DataFrame(repo_summary_rows)

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    ws_synth = wb.create_sheet("Sintesi & Conclusioni")
    ws_comp = wb.create_sheet("Confronto Repository")
    ws_evo = wb.create_sheet("Evoluzione Release")
    ws_data = wb.create_sheet("Dataset Completo")

    # Palette sobria e professionale
    navy_fill = PatternFill("solid", fgColor="1E3A5F")
    sub_navy_fill = PatternFill("solid", fgColor="2C5282")
    section_fill = PatternFill("solid", fgColor="EBF2F7")
    zebra_fill = PatternFill("solid", fgColor="F7FAFC")
    white_fill = PatternFill("solid", fgColor="FFFFFF")
    total_fill = PatternFill("solid", fgColor="E2E8F0")
    highlight_green = PatternFill("solid", fgColor="E6F4EA")
    highlight_amber = PatternFill("solid", fgColor="FEF7E0")

    font_title = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
    font_subtitle = Font(name="Calibri", size=10, italic=True, color="E2E8F0")
    font_sec_hdr = Font(name="Calibri", size=11, bold=True, color="1E3A5F")
    font_tbl_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_body = Font(name="Calibri", size=10, bold=False, color="1A202C")
    font_body_bold = Font(name="Calibri", size=10, bold=True, color="1A202C")
    font_total = Font(name="Calibri", size=10, bold=True, color="1E3A5F")

    thin_side = Side(border_style="thin", color="CBD5E0")
    med_navy = Side(border_style="medium", color="1E3A5F")
    double_bottom = Side(border_style="double", color="1E3A5F")

    grid_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    header_border = Border(left=thin_side, right=thin_side, top=med_navy, bottom=med_navy)
    total_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=double_bottom)

    align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_right = Alignment(horizontal="right", vertical="center", wrap_text=True)

    def add_banner(ws, title_text: str, subtitle_text: str, max_col: int):
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
        c1 = ws.cell(row=1, column=1, value=title_text)
        c2 = ws.cell(row=2, column=1, value=subtitle_text)
        c1.font = font_title
        c2.font = font_subtitle
        c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        for r in (1, 2):
            for col in range(1, max_col + 1):
                ws.cell(row=r, column=col).fill = navy_fill if r == 1 else sub_navy_fill
        ws.row_dimensions[1].height = 28
        ws.row_dimensions[2].height = 20

    def auto_adjust_widths(ws, min_w=11, max_w=48, start_row=3):
        for col in range(1, ws.max_column + 1):
            col_letter = get_column_letter(col)
            max_len = 0
            for row in range(start_row, ws.max_row + 1):
                val = ws.cell(row=row, column=col).value
                if val is None:
                    continue
                s = str(val)
                if s.startswith("="):
                    s = "123456.78"
                for line in s.split("\n"):
                    if len(line) > max_len:
                        max_len = len(line)
            ws.column_dimensions[col_letter].width = max(min_w, min(max_w, max_len + 4))

    # =========================================================================
    # FOGLIO 1: SINTESI & CONCLUSIONI
    # =========================================================================
    add_banner(
        ws_synth,
        "ANALISI QUALITATIVA ED EVOLUTIVA SONARQUBE — 10 REPOSITORY x 10 RELEASE (100 OSS)",
        "Cosa rappresentano le metriche, cosa indicano i dati, confronti tra progetti, conclusioni e guida alla lettura",
        max_col=5,
    )

    ws_synth.cell(row=4, column=1, value="1. QUADRO GENERALE DEL DATASET (100 RELEASE ANALIZZATE)").font = font_sec_hdr
    for c in range(1, 6):
        ws_synth.cell(row=4, column=c).fill = section_fill
    ws_synth.row_dimensions[4].height = 22

    kpi_headers = ["Indicatore / Metrica", "Valore Medio / Totale", "Min - Max (100 release)", "Cosa rappresenta", "Cosa indica nella pratica"]
    for idx, h in enumerate(kpi_headers, start=1):
        cell = ws_synth.cell(row=5, column=idx, value=h)
        cell.font = font_tbl_hdr
        cell.fill = sub_navy_fill
        cell.alignment = align_center
        cell.border = header_border
    ws_synth.row_dimensions[5].height = 24

    kpi_rows = [
        ("Release analizzate", "=COUNTA('Dataset Completo'!A2:A101)", "10 repo x 10 release",
         "Copertura storica completa sulle 10 repository Java selezionate.",
         "Dataset completo e bilanciato senza release mancanti o righe vuote.", "0"),
        ("NCLOC medio per release", "=AVERAGE('Dataset Completo'!H2:H101)", "2.211 - 61.898",
         "Righe di codice non commentato (Non-Commenting Lines of Code) per release.",
         "Forte variabilita dimensionale: da librerie compatte (commons-cli, thumbnailator) a progetti ampi (graphhopper, commons-compress).", "#,##0.0"),
        ("Complessita ciclomatica media", "=AVERAGE('Dataset Completo'!I2:I101)", "423 - 14.016",
         "Numero di cammini linearmente indipendenti nel codice (ramificazioni/decisioni).",
         "Aumenta con la dimensione del progetto; normalizzarla per KLOC evidenzia dove si concentra la densita logica.", "#,##0.0"),
        ("Complessita cognitiva media", "=AVERAGE('Dataset Completo'!J2:J101)", "323 - 11.383",
         "Difficolta percepita da chi legge e modifica il codice (annidamenti e rotture di flusso).",
         "Complementare alla complessita ciclomatica per valutare la leggibilita e la manutenibilita reale.", "#,##0.0"),
        ("Duplicazione media (%)", "=AVERAGE('Dataset Completo'!K2:K101)", "0,0% - 6,9%",
         "Percentuale di righe duplicate rispetto al codice analizzato.",
         "Valore medio contenuto (~1,7%), ma con differenze marcate tra progetti e release.", "0.00"),
        ("Code Smells medi per release", "=AVERAGE('Dataset Completo'!O2:O101)", "0 - 388",
         "Segnalazioni di manutenibilita: codice non difettoso ma piu oneroso da evolvere.",
         "Concentrati soprattutto su commons-lang (2.388 totali) e commons-compress (1.040 totali).", "#,##0.0"),
        ("Bug segnalati medi", "=AVERAGE('Dataset Completo'!R2:R101)", "0 - 347",
         "Problemi di affidabilita (Reliability) potenzialmente causa di malfunzionamenti a runtime.",
         "Molto elevati su commons-compress (3.380 cumulati), nulli su commons-cli.", "#,##0.0"),
        ("Debito tecnico totale (ore SQALE)", "=SUM('Dataset Completo'!V2:V101)", "0,0 h - 66,2 h (per release)",
         "Tempo stimato per correggere i problemi di manutenibilita secondo SonarQube/SQALE.",
         "Commons-lang assorbe il carico maggiore (~462,1 ore totali sulle 10 release).", "#,##0.0"),
    ]

    r_idx = 6
    for i, (name, formula_val, range_txt, desc, ind, num_fmt) in enumerate(kpi_rows):
        fill = zebra_fill if i % 2 == 1 else white_fill
        c1 = ws_synth.cell(row=r_idx, column=1, value=name)
        c2 = ws_synth.cell(row=r_idx, column=2, value=formula_val)
        c3 = ws_synth.cell(row=r_idx, column=3, value=range_txt)
        c4 = ws_synth.cell(row=r_idx, column=4, value=desc)
        c5 = ws_synth.cell(row=r_idx, column=5, value=ind)
        c1.font = font_body_bold
        c2.font = font_body_bold
        c3.font = font_body
        c4.font = font_body
        c5.font = font_body
        c1.alignment = align_left
        c2.alignment = align_right
        c2.number_format = num_fmt
        c3.alignment = align_center
        c4.alignment = align_left
        c5.alignment = align_left
        for col in range(1, 6):
            ws_synth.cell(row=r_idx, column=col).fill = fill
            ws_synth.cell(row=r_idx, column=col).border = grid_border
        ws_synth.row_dimensions[r_idx].height = 30
        r_idx += 1

    r_idx += 1
    ws_synth.cell(row=r_idx, column=1, value="2. COSA SI CAPISCE DAI CONFRONTI TRA REPOSITORY").font = font_sec_hdr
    for c in range(1, 6):
        ws_synth.cell(row=r_idx, column=c).fill = section_fill
    ws_synth.row_dimensions[r_idx].height = 22
    r_idx += 1

    insights = [
        ("Dimensione vs Densita Qualitativa",
         "Graphhopper (media ~56.763 NCLOC) e commons-compress (~44.805 NCLOC) sono i progetti piu grandi, ma non i piu densi di code smells per KLOC: commons-lang (~7,30 smells/KLOC), commons-cli (~7,23) e junit4 (~6,50) mostrano una densita di smell superiore."),
        ("Evoluzione r01 -> r10",
         "Gson (+89,2% di NCLOC, da 7.746 a 14.655) e junit4 (+86,2%, da 6.131 a 11.417) hanno registrato la crescita relativa piu forte, mentre commons-compress e rimasto stabile (-1,6%) su un perimetro gia ampio."),
        ("Affidabilita (Bug) e Sicurezza",
         "I bug sono concentrati soprattutto in commons-compress (3.380 totali sulle 10 release), seguito da commons-lang (420) e commons-io (370), mentre commons-cli e a 0. Le vulnerabilita (528 totali) riguardano soprattutto commons-codec (310) e commons-lang (122); security_hotspots e 0 ovunque."),
        ("Debito Tecnico (SQALE)",
         "Commons-lang raggiunge ~462,1 ore SQALE complessive sulle 10 release (massimo del campione), riflettendo una stratificazione storica di regole di manutenibilita su librerie utility longeve."),
        ("Lettura Metodologica",
         "Tutte le 100 righe sono complete e prive di NaN. Per confrontare progetti di taglia diversa e preparare l'unione con DesigniteJava, e opportuno affiancare sempre alle metriche grezze gli indicatori normalizzati per KLOC."),
    ]
    for i, (topic, text) in enumerate(insights):
        fill = zebra_fill if i % 2 == 1 else white_fill
        ws_synth.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=2)
        ws_synth.merge_cells(start_row=r_idx, start_column=3, end_row=r_idx, end_column=5)
        ca = ws_synth.cell(row=r_idx, column=1, value=topic)
        cb = ws_synth.cell(row=r_idx, column=3, value=text)
        ca.font = font_body_bold
        cb.font = font_body
        ca.alignment = align_left
        cb.alignment = align_left
        for col in range(1, 6):
            ws_synth.cell(row=r_idx, column=col).fill = fill
            ws_synth.cell(row=r_idx, column=col).border = grid_border
        ws_synth.row_dimensions[r_idx].height = 38
        r_idx += 1

    r_idx += 1
    ws_synth.cell(row=r_idx, column=1, value="3. CONCLUSIONI E PREPARAZIONE A DESIGNITEJAVA").font = font_sec_hdr
    for c in range(1, 6):
        ws_synth.cell(row=r_idx, column=c).fill = section_fill
    ws_synth.row_dimensions[r_idx].height = 22
    r_idx += 1

    conclusions = [
        ("Conclusione 1 - Base dati solida",
         "Il dataset SonarQube copre integralmente 100 release (10 progetti x 10 release) senza valori mancanti, offrendo una serie temporale coerente per l'analisi qualitativa."),
        ("Conclusione 2 - Confronto equo tramite normalizzazione",
         "Le metriche per KLOC consentono di distinguere l'effetto della dimensione del codice dall'effettiva incidenza di complessita, code smell e bug."),
        ("Conclusione 3 - Integrazione con DesigniteJava",
         "L'unione con DesigniteJava tramite chiave (repo_key + tag/release_order o commit_sha) permettera di collegare le metriche di SonarQube agli architectural/design smells e trarre conclusioni congiunte."),
    ]
    for i, (title_c, body_c) in enumerate(conclusions):
        fill = highlight_green if i == 0 else (highlight_amber if i == 1 else zebra_fill)
        ws_synth.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=2)
        ws_synth.merge_cells(start_row=r_idx, start_column=3, end_row=r_idx, end_column=5)
        ca = ws_synth.cell(row=r_idx, column=1, value=title_c)
        cb = ws_synth.cell(row=r_idx, column=3, value=body_c)
        ca.font = font_body_bold
        cb.font = font_body
        ca.alignment = align_left
        cb.alignment = align_left
        for col in range(1, 6):
            ws_synth.cell(row=r_idx, column=col).fill = fill
            ws_synth.cell(row=r_idx, column=col).border = grid_border
        ws_synth.row_dimensions[r_idx].height = 36
        r_idx += 1

    ws_synth.freeze_panes = "A3"
    ws_synth.column_dimensions["A"].width = 28
    ws_synth.column_dimensions["B"].width = 22
    ws_synth.column_dimensions["C"].width = 24
    ws_synth.column_dimensions["D"].width = 44
    ws_synth.column_dimensions["E"].width = 48

    # =========================================================================
    # FOGLIO 2: CONFRONTO REPOSITORY
    # =========================================================================
    add_banner(
        ws_comp,
        "CONFRONTO TRA LE 10 REPOSITORY (MEDIE, CRESCITA r01->r10, DENSITA PER KLOC E DEBITO TECNICO)",
        "Tabella comparativa con formule dinamiche, formattazione condizionale e grafici di confronto",
        max_col=16,
    )

    comp_headers = [
        "Repository", "Release", "Tag r01", "Tag r10",
        "NCLOC r01", "NCLOC r10", "Crescita NCLOC %", "NCLOC Medio",
        "Compl. Media", "Compl. / KLOC", "Duplicaz. %",
        "Smells Totali", "Smells / KLOC", "Bug Totali", "Bug / KLOC", "Ore SQALE Tot."
    ]
    hdr_row_comp = 4
    for col_idx, h in enumerate(comp_headers, start=1):
        c = ws_comp.cell(row=hdr_row_comp, column=col_idx, value=h)
        c.font = font_tbl_hdr
        c.fill = sub_navy_fill
        c.alignment = align_center
        c.border = header_border
    ws_comp.row_dimensions[hdr_row_comp].height = 28

    start_comp = 5
    for idx, row in repo_df.iterrows():
        r = start_comp + idx
        fill = zebra_fill if idx % 2 == 1 else white_fill
        vals = [
            row["repo_key"],
            row["releases"],
            row["r1_tag"],
            row["r10_tag"],
            row["r1_ncloc"],
            row["r10_ncloc"],
            f"=(F{r}-E{r})/E{r}",
            round(row["mean_ncloc"], 1),
            round(row["mean_complexity"], 1),
            round(row["comp_per_kloc"], 2),
            round(row["mean_dup_density"] / 100.0, 4),
            row["total_code_smells"],
            round(row["smells_per_kloc"], 2),
            row["total_bugs"],
            round(row["bugs_per_kloc"], 2),
            round(row["total_sqale_hours"], 2),
        ]
        formats = {
            2: "0", 5: "#,##0", 6: "#,##0", 7: "0.0%", 8: "#,##0.0",
            9: "#,##0.0", 10: "0.0", 11: "0.00%", 12: "#,##0",
            13: "0.00", 14: "#,##0", 15: "0.00", 16: "#,##0.0"
        }
        for col_idx, v in enumerate(vals, start=1):
            cell = ws_comp.cell(row=r, column=col_idx, value=v)
            cell.font = font_body_bold if col_idx in (1, 7, 13, 15) else font_body
            cell.fill = fill
            cell.border = grid_border
            if col_idx in (1, 3, 4):
                cell.alignment = align_center if col_idx != 1 else align_left
            else:
                cell.alignment = align_right
            if col_idx in formats:
                cell.number_format = formats[col_idx]
        ws_comp.row_dimensions[r].height = 21

    end_comp = start_comp + len(repo_df) - 1
    tot_row_comp = end_comp + 1
    ws_comp.cell(row=tot_row_comp, column=1, value="Totale / Media Globale").font = font_total
    ws_comp.cell(row=tot_row_comp, column=1).alignment = align_left
    ws_comp.cell(row=tot_row_comp, column=2, value=f"=SUM(B{start_comp}:B{end_comp})").number_format = "0"
    ws_comp.cell(row=tot_row_comp, column=3, value="-").alignment = align_center
    ws_comp.cell(row=tot_row_comp, column=4, value="-").alignment = align_center
    ws_comp.cell(row=tot_row_comp, column=5, value=f"=SUM(E{start_comp}:E{end_comp})").number_format = "#,##0"
    ws_comp.cell(row=tot_row_comp, column=6, value=f"=SUM(F{start_comp}:F{end_comp})").number_format = "#,##0"
    ws_comp.cell(row=tot_row_comp, column=7, value=f"=(F{tot_row_comp}-E{tot_row_comp})/E{tot_row_comp}").number_format = "0.0%"
    ws_comp.cell(row=tot_row_comp, column=8, value=f"=AVERAGE(H{start_comp}:H{end_comp})").number_format = "#,##0.0"
    ws_comp.cell(row=tot_row_comp, column=9, value=f"=AVERAGE(I{start_comp}:I{end_comp})").number_format = "#,##0.0"
    ws_comp.cell(row=tot_row_comp, column=10, value=f"=AVERAGE(J{start_comp}:J{end_comp})").number_format = "0.0"
    ws_comp.cell(row=tot_row_comp, column=11, value=f"=AVERAGE(K{start_comp}:K{end_comp})").number_format = "0.00%"
    ws_comp.cell(row=tot_row_comp, column=12, value=f"=SUM(L{start_comp}:L{end_comp})").number_format = "#,##0"
    ws_comp.cell(row=tot_row_comp, column=13, value=f"=AVERAGE(M{start_comp}:M{end_comp})").number_format = "0.00"
    ws_comp.cell(row=tot_row_comp, column=14, value=f"=SUM(N{start_comp}:N{end_comp})").number_format = "#,##0"
    ws_comp.cell(row=tot_row_comp, column=15, value=f"=AVERAGE(O{start_comp}:O{end_comp})").number_format = "0.00"
    ws_comp.cell(row=tot_row_comp, column=16, value=f"=SUM(P{start_comp}:P{end_comp})").number_format = "#,##0.0"

    for col_idx in range(1, 17):
        c = ws_comp.cell(row=tot_row_comp, column=col_idx)
        c.font = font_total
        c.fill = total_fill
        c.border = total_border
        if col_idx >= 5:
            c.alignment = align_right
    ws_comp.row_dimensions[tot_row_comp].height = 24

    ws_comp.conditional_formatting.add(
        f"M{start_comp}:M{end_comp}",
        ColorScaleRule(start_type="min", start_color="E6F4EA",
                       mid_type="percentile", mid_value=50, mid_color="FEF7E0",
                       end_type="max", end_color="FCE8E6")
    )
    ws_comp.conditional_formatting.add(
        f"O{start_comp}:O{end_comp}",
        ColorScaleRule(start_type="min", start_color="E6F4EA",
                       mid_type="percentile", mid_value=50, mid_color="FEF7E0",
                       end_type="max", end_color="FCE8E6")
    )

    chart1 = BarChart()
    chart1.type = "col"
    chart1.style = 10
    chart1.title = "NCLOC Medio per Repository"
    chart1.y_axis.title = "NCLOC Medio"
    chart1.x_axis.title = "Repository"
    data_ref1 = Reference(ws_comp, min_col=8, min_row=hdr_row_comp, max_row=end_comp)
    cats_ref1 = Reference(ws_comp, min_col=1, min_row=start_comp, max_row=end_comp)
    chart1.add_data(data_ref1, titles_from_data=True)
    chart1.set_categories(cats_ref1)
    chart1.legend = None
    chart1.width = 18
    chart1.height = 10
    ws_comp.add_chart(chart1, f"A{tot_row_comp + 2}")

    chart2 = BarChart()
    chart2.type = "col"
    chart2.grouping = "clustered"
    chart2.style = 11
    chart2.title = "Densita Smells e Bug per KLOC"
    chart2.y_axis.title = "Occorrenze / KLOC"
    chart2.x_axis.title = "Repository"
    chart2_s1 = Reference(ws_comp, min_col=13, min_row=hdr_row_comp, max_row=end_comp)
    chart2_s2 = Reference(ws_comp, min_col=15, min_row=hdr_row_comp, max_row=end_comp)
    chart2.add_data(chart2_s1, titles_from_data=True)
    chart2.add_data(chart2_s2, titles_from_data=True)
    chart2.set_categories(cats_ref1)
    chart2.width = 18
    chart2.height = 10
    ws_comp.add_chart(chart2, f"I{tot_row_comp + 2}")

    ws_comp.freeze_panes = "B5"
    ws_comp.auto_filter.ref = f"A{hdr_row_comp}:P{end_comp}"
    auto_adjust_widths(ws_comp, min_w=11, max_w=24, start_row=4)
    ws_comp.column_dimensions["A"].width = 22

    # =========================================================================
    # FOGLIO 3: EVOLUZIONE RELEASE (MATRICE NCLOC r01 -> r10)
    # =========================================================================
    add_banner(
        ws_evo,
        "EVOLUZIONE NCLOC DALLA RELEASE 1 ALLA RELEASE 10 PER REPOSITORY",
        "Andamento dimensionale lungo le 10 release successive e variazione complessiva",
        max_col=13,
    )

    piv_ncloc = df.pivot(index="repo_key", columns="release_order", values="ncloc").reindex(repo_df["repo_key"])
    evo_headers = ["Repository"] + [f"Rel {i}" for i in range(1, 11)] + ["Delta r01->r10", "Crescita %"]
    hdr_row_evo = 4
    for col_idx, h in enumerate(evo_headers, start=1):
        c = ws_evo.cell(row=hdr_row_evo, column=col_idx, value=h)
        c.font = font_tbl_hdr
        c.fill = sub_navy_fill
        c.alignment = align_center
        c.border = header_border
    ws_evo.row_dimensions[hdr_row_evo].height = 26

    start_evo = 5
    for idx, repo in enumerate(piv_ncloc.index):
        r = start_evo + idx
        fill = zebra_fill if idx % 2 == 1 else white_fill
        c_repo = ws_evo.cell(row=r, column=1, value=repo)
        c_repo.font = font_body_bold
        c_repo.fill = fill
        c_repo.alignment = align_left
        c_repo.border = grid_border

        for rel_i in range(1, 11):
            col_c = 1 + rel_i
            val = int(piv_ncloc.loc[repo, rel_i])
            cell = ws_evo.cell(row=r, column=col_c, value=val)
            cell.font = font_body
            cell.fill = fill
            cell.alignment = align_right
            cell.number_format = "#,##0"
            cell.border = grid_border

        c_delta = ws_evo.cell(row=r, column=12, value=f"=K{r}-B{r}")
        c_delta.font = font_body_bold
        c_delta.fill = fill
        c_delta.alignment = align_right
        c_delta.number_format = "+#,##0;-#,##0;0"
        c_delta.border = grid_border

        c_pct = ws_evo.cell(row=r, column=13, value=f"=(K{r}-B{r})/B{r}")
        c_pct.font = font_body_bold
        c_pct.fill = fill
        c_pct.alignment = align_right
        c_pct.number_format = "+0.0%;-0.0%;0.0%"
        c_pct.border = grid_border
        ws_evo.row_dimensions[r].height = 21

    end_evo = start_evo + len(piv_ncloc) - 1

    # Grafico a linee standard openpyxl (evitando SeriesLabel manuale che causa errori in Excel)
    line_chart = LineChart()
    line_chart.title = "Traiettoria NCLOC (Release 1 -> Release 10)"
    line_chart.y_axis.title = "NCLOC"
    line_chart.x_axis.title = "Release"
    line_data = Reference(ws_evo, min_col=1, max_col=11, min_row=start_evo - 1, max_row=end_evo)
    line_chart.add_data(line_data, from_rows=True, titles_from_data=True)
    cats_rel = Reference(ws_evo, min_col=2, max_col=11, min_row=hdr_row_evo, max_row=hdr_row_evo)
    line_chart.set_categories(cats_rel)
    line_chart.width = 24
    line_chart.height = 12
    ws_evo.add_chart(line_chart, f"A{end_evo + 2}")

    ws_evo.freeze_panes = "B5"
    auto_adjust_widths(ws_evo, min_w=11, max_w=22, start_row=4)
    ws_evo.column_dimensions["A"].width = 22

    # =========================================================================
    # FOGLIO 4: DATASET COMPLETO (100 RIGHE + METRICHE NORMALIZZATE)
    # =========================================================================
    all_cols = list(df.columns)
    for col_idx, col_name in enumerate(all_cols, start=1):
        c = ws_data.cell(row=1, column=col_idx, value=col_name)
        c.font = font_tbl_hdr
        c.fill = navy_fill
        c.alignment = align_center
        c.border = header_border
    ws_data.row_dimensions[1].height = 25

    for r_offset, row in df.iterrows():
        excel_r = r_offset + 2
        fill = zebra_fill if r_offset % 2 == 1 else white_fill
        for col_idx, col_name in enumerate(all_cols, start=1):
            val = row[col_name]
            if pd.isna(val):
                val = 0
            elif isinstance(val, (np.integer, np.int64)):
                val = int(val)
            elif isinstance(val, (np.floating, np.float64)):
                val = float(val)
            cell = ws_data.cell(row=excel_r, column=col_idx, value=val)
            cell.font = font_body
            cell.fill = fill
            cell.border = grid_border
            if col_name in ("repo_key", "tag", "commit_sha", "project_key", "build_jdk", "status"):
                cell.alignment = align_left if col_name == "commit_sha" else align_center
            else:
                cell.alignment = align_right
                if col_name in ("release_order", "ncloc", "complexity", "cognitive_complexity",
                               "duplicated_lines", "sqale_index", "code_smells",
                               "reliability_remediation_effort", "security_remediation_effort",
                               "bugs", "vulnerabilities", "security_hotspots", "violations"):
                    cell.number_format = "#,##0"
                else:
                    cell.number_format = "0.00"
        ws_data.row_dimensions[excel_r].height = 19

    ws_data.freeze_panes = "C2"
    ws_data.auto_filter.ref = f"A1:{get_column_letter(len(all_cols))}{len(df) + 1}"
    auto_adjust_widths(ws_data, min_w=12, max_w=28, start_row=1)
    ws_data.column_dimensions["D"].width = 18

    wb.save(output_xlsx)
    return output_xlsx


if __name__ == "__main__":
    out = build_sonarqube_analysis_excel()
    print("Salvato file Excel corretto:", out)