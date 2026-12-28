from pathlib import Path
import shutil
import tempfile
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from scipy import stats

# ==============================================================================
# CONFIGURAZIONE PERCORSI (funziona da qualsiasi cartella di esecuzione)
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parents[2]
CSV_PATH = BASE_DIR / "correlazione_fase5" / "merged_sonarqube_designite_releases.csv"
OUT_DIR = BASE_DIR / "correlazione_fase5" / "regressione_ciclo_di_vita"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_XLSX = OUT_DIR / "analisi_regressione_ciclo_vita_12_repo.xlsx"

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

# Date naive per matplotlib (mese/anno reali sull'asse X)
df["commit_dt_naive"] = df["commit_dt"].dt.tz_convert(None)
df["date_num"] = mdates.date2num(df["commit_dt_naive"])

# Tempo relativo in anni usato solo per la regressione (pendenze per anno)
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


def format_date_axis(ax, date_nums: np.ndarray) -> None:
    """Formatta l'asse X con mese e anno reali (es. Gen 2022)."""
    span_days = float(np.max(date_nums) - np.min(date_nums)) if len(date_nums) > 1 else 0
    if span_days > 365 * 6:
        locator = mdates.YearLocator(base=2)
    elif span_days > 365 * 2.5:
        locator = mdates.YearLocator(base=1)
    elif span_days > 365 * 1.2:
        locator = mdates.MonthLocator(interval=4)
    else:
        locator = mdates.MonthLocator(interval=2)

    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    for label in ax.get_xticklabels():
        label.set_rotation(25)
        label.set_ha("right")
        label.set_fontsize(8)


# ==============================================================================
# CALCOLO REGRESSIONI LINEARI OLS SUL TEMPO REALE
# ==============================================================================
summary_rows = []
for repo in repos:
    g = df[df["repo_key"] == repo].sort_values("commit_dt_naive")
    x = g["years_since_first"].to_numpy(dtype=float)
    y_abs = g["total_architecture_smells"].to_numpy(dtype=float)
    y_dens = g["ds_arch_smells_per_kloc"].to_numpy(dtype=float)
    y_debt = g["sqale_hours"].to_numpy(dtype=float)
    y_debt_kloc = g["sq_hours_per_kloc"].to_numpy(dtype=float)

    r_abs = stats.linregress(x, y_abs)
    r_dens = stats.linregress(x, y_dens)
    r_debt = stats.linregress(x, y_debt)
    r_dk = stats.linregress(x, y_debt_kloc)

    summary_rows.append({
        "repo_key": repo,
        "display_name": g["display_name"].iloc[0],
        "releases": len(g),
        "first_date": g["commit_date_str"].iloc[0],
        "last_date": g["commit_date_str"].iloc[-1],
        "span_years": round(float(x.max() - x.min()), 2),
        "first_smells": int(y_abs[0]),
        "last_smells": int(y_abs[-1]),
        "delta_smells": int(y_abs[-1] - y_abs[0]),
        "slope_abs_per_year": round(float(r_abs.slope), 3),
        "r2_abs": round(float(r_abs.rvalue ** 2), 3),
        "p_abs": round(float(r_abs.pvalue), 4),
        "trend_abs": classify_trend(r_abs.slope, r_abs.pvalue, r_abs.rvalue ** 2),
        "first_dens_kloc": round(float(y_dens[0]), 3),
        "last_dens_kloc": round(float(y_dens[-1]), 3),
        "slope_dens_per_year": round(float(r_dens.slope), 3),
        "r2_dens": round(float(r_dens.rvalue ** 2), 3),
        "p_dens": round(float(r_dens.pvalue), 4),
        "trend_dens": classify_trend(r_dens.slope, r_dens.pvalue, r_dens.rvalue ** 2),
        "slope_sqale_h_per_year": round(float(r_debt.slope), 3),
        "r2_sqale_h": round(float(r_debt.rvalue ** 2), 3),
        "slope_sqale_h_kloc_yr": round(float(r_dk.slope), 3),
        "r2_sqale_h_kloc": round(float(r_dk.rvalue ** 2), 3),
    })

summary_df = (
    pd.DataFrame(summary_rows)
    .sort_values("slope_dens_per_year", ascending=False)
    .reset_index(drop=True)
)

# ==============================================================================
# GENERAZIONE GRAFICI TEMPORANEI
# ==============================================================================
tmp_dir = Path(tempfile.mkdtemp(prefix="regressione_charts_"))
try:
    def make_single_repo_chart(repo: str, out_path: Path) -> None:
        g = df[df["repo_key"] == repo].sort_values("commit_dt_naive")
        x_num = g["years_since_first"].to_numpy(dtype=float)
        x_dt = g["date_num"].to_numpy(dtype=float)
        y_abs = g["total_architecture_smells"].to_numpy(dtype=float)
        y_dens = g["ds_arch_smells_per_kloc"].to_numpy(dtype=float)
        name = g["display_name"].iloc[0]

        fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.9))
        for ax, y, ylabel, color, title_sfx in [
            (axes[0], y_abs, "Architectural Smells (totali)", "#264653", "Valori Assoluti"),
            (axes[1], y_dens, "Smells / KLOC", "#e76f51", "Densità per KLOC"),
        ]:
            # Regressione calcolata in anni per avere la pendenza annua leggibile
            res = stats.linregress(x_num, y)
            xg_num = np.linspace(x_num.min(), x_num.max(), 200)
            xg_dt = np.linspace(x_dt.min(), x_dt.max(), 200)
            yg = res.intercept + res.slope * xg_num

            n = len(x_num)
            if n > 2 and np.sum((x_num - x_num.mean()) ** 2) > 0:
                resid = y - (res.intercept + res.slope * x_num)
                s_err = np.sqrt(np.sum(resid ** 2) / (n - 2))
                ci = stats.t.ppf(0.975, df=n - 2) * s_err * np.sqrt(
                    1 / n + (xg_num - x_num.mean()) ** 2 / np.sum((x_num - x_num.mean()) ** 2)
                )
            else:
                ci = np.zeros_like(xg_num)

            ax.plot(x_dt, y, color="#999999", linewidth=1.0, alpha=0.6, zorder=2)
            ax.scatter(
                x_dt,
                y,
                s=55,
                color=color,
                edgecolor="white",
                linewidth=0.8,
                zorder=4,
                label="Release (spaziate per data reale)",
            )
            ax.fill_between(xg_dt, yg - ci, yg + ci, color=color, alpha=0.14, label="IC 95% OLS")
            ax.plot(
                xg_dt,
                yg,
                linestyle="--",
                linewidth=2,
                color="#1d3557",
                label=f"OLS: {res.slope:+.2f}/anno\n(R²={res.rvalue**2:.2f}, p={res.pvalue:.3f})",
            )

            col_y = "total_architecture_smells" if "totali" in ylabel else "ds_arch_smells_per_kloc"
            for _, r in g.iterrows():
                tag_lbl = str(r["tag"]).replace("rel/", "")
                if len(tag_lbl) > 16:
                    tag_lbl = tag_lbl[-12:]
                ax.annotate(
                    tag_lbl,
                    (r["date_num"], r[col_y]),
                    textcoords="offset points",
                    xytext=(0, 6),
                    ha="center",
                    fontsize=6.5,
                    rotation=22,
                    alpha=0.85,
                )

            format_date_axis(ax, x_dt)
            ax.set_title(f"{name} — {title_sfx}", fontsize=10.5, fontweight="bold")
            ax.set_xlabel("Data release (Mese Anno)", fontsize=8.5)
            ax.set_ylabel(ylabel, fontsize=8.5)
            ax.legend(loc="best", fontsize=7.5)
            ax.grid(True, alpha=0.25)

        fig.tight_layout()
        fig.savefig(out_path, dpi=135)
        plt.close(fig)

    single_charts = {}
    for repo in repos:
        p = tmp_dir / f"single_{repo}.png"
        make_single_repo_chart(repo, p)
        single_charts[repo] = p

    # Grafico comparativo multi-repo (asse X = Mese Anno reale)
    fig, axes = plt.subplots(1, 2, figsize=(14.2, 6.0))
    cmap = plt.get_cmap("tab20")
    all_dates = df["date_num"].to_numpy(dtype=float)

    for i, repo in enumerate(repos):
        g = df[df["repo_key"] == repo].sort_values("commit_dt_naive")
        x_num = g["years_since_first"].to_numpy(dtype=float)
        x_dt = g["date_num"].to_numpy(dtype=float)
        y_abs = g["total_architecture_smells"].to_numpy(dtype=float)
        y_dens = g["ds_arch_smells_per_kloc"].to_numpy(dtype=float)
        c = cmap(i % 20)

        axes[0].plot(x_dt, y_abs, marker="o", markersize=3.8, linewidth=1.6, alpha=0.85, color=c, label=repo)
        axes[1].plot(x_dt, y_dens, marker="o", markersize=3.8, linewidth=1.6, alpha=0.85, color=c, label=repo)

        if len(x_num) >= 3 and np.ptp(x_num) > 0:
            ra = stats.linregress(x_num, y_abs)
            rd = stats.linregress(x_num, y_dens)
            xg_num = np.linspace(x_num.min(), x_num.max(), 40)
            xg_dt = np.linspace(x_dt.min(), x_dt.max(), 40)
            axes[0].plot(xg_dt, ra.intercept + ra.slope * xg_num, linestyle=":", linewidth=1.0, color=c, alpha=0.65)
            axes[1].plot(xg_dt, rd.intercept + rd.slope * xg_num, linestyle=":", linewidth=1.0, color=c, alpha=0.65)

    for ax in axes:
        format_date_axis(ax, all_dates)
        ax.set_xlabel("Data release (Mese Anno)", fontsize=9)
        ax.grid(True, alpha=0.25)

    axes[0].set_title("Confronto Multi-Repo: Architectural Smells totali nel tempo", fontsize=11, fontweight="bold")
    axes[0].set_ylabel("Total architecture smells", fontsize=9)

    axes[1].set_title("Confronto Multi-Repo: Densità Smells / KLOC nel tempo", fontsize=11, fontweight="bold")
    axes[1].set_ylabel("Architectural smells / KLOC", fontsize=9)
    axes[1].legend(bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)

    fig.tight_layout()
    multi_traj_path = tmp_dir / "multi_repo_trajectories.png"
    fig.savefig(multi_traj_path, dpi=140)
    plt.close(fig)

    # Grafico comparativo delle pendenze annue
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.2))
    s1 = summary_df.sort_values("slope_abs_per_year")
    colors1 = ["#2a9d8f" if v <= 0 else "#e76f51" for v in s1["slope_abs_per_year"]]
    axes[0].barh(s1["repo_key"], s1["slope_abs_per_year"], color=colors1)
    axes[0].axvline(0, color="black", linewidth=0.9)
    axes[0].set_title("Pendenza annua: Architectural Smells / anno", fontsize=10.5, fontweight="bold")
    axes[0].set_xlabel("Smells / anno (OLS su tempo reale)", fontsize=8.5)
    axes[0].grid(True, axis="x", alpha=0.25)

    s2 = summary_df.sort_values("slope_dens_per_year")
    colors2 = ["#2a9d8f" if v <= 0 else "#e76f51" for v in s2["slope_dens_per_year"]]
    axes[1].barh(s2["repo_key"], s2["slope_dens_per_year"], color=colors2)
    axes[1].axvline(0, color="black", linewidth=0.9)
    axes[1].set_title("Pendenza annua: Densità (Smells / KLOC / anno)", fontsize=10.5, fontweight="bold")
    axes[1].set_xlabel("Smells / KLOC / anno (OLS su tempo reale)", fontsize=8.5)
    axes[1].grid(True, axis="x", alpha=0.25)

    fig.tight_layout()
    slopes_path = tmp_dir / "multi_repo_slopes.png"
    fig.savefig(slopes_path, dpi=140)
    plt.close(fig)

    # ==========================================================================
    # COSTRUZIONE WORKBOOK EXCEL UNICO
    # ==========================================================================
    wb = openpyxl.Workbook()
    header_fill = PatternFill("solid", fgColor="1D3557")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    title_font = Font(color="1D3557", bold=True, size=13)
    thin_border = Border(
        left=Side(style="thin", color="D0D7DE"),
        right=Side(style="thin", color="D0D7DE"),
        top=Side(style="thin", color="D0D7DE"),
        bottom=Side(style="thin", color="D0D7DE"),
    )

    def style_table(ws, start_row: int, start_col: int, nrows: int, ncols: int) -> None:
        for c in range(start_col, start_col + ncols):
            cell = ws.cell(row=start_row, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border
        for r in range(start_row + 1, start_row + nrows + 1):
            for c in range(start_col, start_col + ncols):
                cell = ws.cell(row=r, column=c)
                cell.border = thin_border
                if r % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F6F8FA")
                cell.alignment = Alignment(
                    vertical="center",
                    horizontal="left" if c in (start_col, start_col + 1) else "right",
                )

    # Foglio 1: Riepilogo_Regressioni
    ws_sum = wb.active
    ws_sum.title = "Riepilogo_Regressioni"
    ws_sum["A1"] = "Analisi di Regressione Temporale — 12 Repository (120 Release)"
    ws_sum["A1"].font = title_font
    ws_sum["A2"] = "Asse X nei grafici: Mese e Anno reali (da commit_date). Regressione OLS calcolata su anni effettivi per stimare la pendenza annua, R² e p-value."
    ws_sum["A2"].font = Font(italic=True, size=9.5, color="4A5568")

    headers = list(summary_df.columns)
    for ci, h in enumerate(headers, start=1):
        ws_sum.cell(row=4, column=ci, value=h)
    for ri, row in summary_df.iterrows():
        for ci, h in enumerate(headers, start=1):
            ws_sum.cell(row=5 + ri, column=ci, value=row[h])
    style_table(ws_sum, 4, 1, len(summary_df), len(headers))
    for ci, h in enumerate(headers, start=1):
        ws_sum.column_dimensions[get_column_letter(ci)].width = max(13, min(26, len(str(h)) + 3))

    # Foglio 2: Confronto_MultiRepo
    ws_comp = wb.create_sheet("Confronto_MultiRepo")
    ws_comp["A1"] = "Confronto Multi-Progetto: Evoluzione Temporale (Mese/Anno) e Pendenze Annue"
    ws_comp["A1"].font = title_font
    ws_comp["A2"] = "Sinistra: valori assoluti (total_architecture_smells). Destra: densità normalizzata (smells / KLOC). Linee tratteggiate = rette OLS."
    ws_comp["A2"].font = Font(italic=True, size=9.5, color="4A5568")

    img_traj = XLImage(str(multi_traj_path))
    img_traj.width = 1040
    img_traj.height = 440
    ws_comp.add_image(img_traj, "A4")

    img_sl = XLImage(str(slopes_path))
    img_sl.width = 1000
    img_sl.height = 394
    ws_comp.add_image(img_sl, "A28")

    # Foglio 3: Dati_Completi_120
    ws_data = wb.create_sheet("Dati_Completi_120")
    cols_keep = [
        "repo_key",
        "display_name",
        "release_order",
        "tag",
        "commit_date_str",
        "days_since_first",
        "years_since_first",
        "kloc",
        "ncloc",
        "total_architecture_smells",
        "ds_arch_smells_per_kloc",
        "distinct_packages",
        "smell_density_per_package",
        "sqale_hours",
        "sq_hours_per_kloc",
        "code_smells",
        "bugs",
        "vulnerabilities",
    ]
    d_out = df[cols_keep].copy()
    d_out["days_since_first"] = d_out["days_since_first"].round(1)
    d_out["years_since_first"] = d_out["years_since_first"].round(3)
    d_out["ds_arch_smells_per_kloc"] = d_out["ds_arch_smells_per_kloc"].round(3)
    d_out["sq_hours_per_kloc"] = d_out["sq_hours_per_kloc"].round(3)

    for ci, h in enumerate(cols_keep, start=1):
        ws_data.cell(row=1, column=ci, value=h)
    for ri, (_, row) in enumerate(d_out.iterrows()):
        for ci, h in enumerate(cols_keep, start=1):
            ws_data.cell(row=2 + ri, column=ci, value=row[h])
    style_table(ws_data, 1, 1, len(d_out), len(cols_keep))
    for ci, h in enumerate(cols_keep, start=1):
        ws_data.column_dimensions[get_column_letter(ci)].width = max(12, min(25, len(h) + 3))

    # 12 Fogli dedicati alle singole repository
    for repo in repos:
        ws_r = wb.create_sheet(repo[:31])
        g = df[df["repo_key"] == repo].sort_values("commit_dt_naive")
        sr = summary_df[summary_df["repo_key"] == repo].iloc[0]

        ws_r["A1"] = f"Analisi Temporale — {sr['display_name']} ({repo})"
        ws_r["A1"].font = title_font
        ws_r["A2"] = (
            f"Arco temporale: {sr['first_date']} -> {sr['last_date']} ({sr['span_years']} anni) | "
            f"Trend Assoluto: {sr['trend_abs']} ({sr['slope_abs_per_year']:+.2f}/anno, R²={sr['r2_abs']}) | "
            f"Trend Densità/KLOC: {sr['trend_dens']} ({sr['slope_dens_per_year']:+.2f}/anno, R²={sr['r2_dens']})"
        )
        ws_r["A2"].font = Font(italic=True, size=9.5, color="2D3748")

        img_r = XLImage(str(single_charts[repo]))
        img_r.width = 960
        img_r.height = 373
        ws_r.add_image(img_r, "A4")

        t_cols = [
            "release_order",
            "tag",
            "commit_date_str",
            "days_since_first",
            "years_since_first",
            "kloc",
            "total_architecture_smells",
            "ds_arch_smells_per_kloc",
            "sqale_hours",
            "sq_hours_per_kloc",
            "code_smells",
            "bugs",
        ]
        start_row = 24
        for ci, h in enumerate(t_cols, start=1):
            ws_r.cell(row=start_row, column=ci, value=h)
        for ri, (_, row) in enumerate(g.iterrows()):
            for ci, h in enumerate(t_cols, start=1):
                val = row[h]
                if isinstance(val, (float, np.floating)):
                    val = round(float(val), 3)
                ws_r.cell(row=start_row + 1 + ri, column=ci, value=val)
        style_table(ws_r, start_row, 1, len(g), len(t_cols))
        for ci, h in enumerate(t_cols, start=1):
            ws_r.column_dimensions[get_column_letter(ci)].width = max(13, min(24, len(h) + 3))

    wb.save(OUT_XLSX)
    print(f"Completato! File Excel salvato in: {OUT_XLSX}")
finally:
    shutil.rmtree(tmp_dir, ignore_errors=True)
