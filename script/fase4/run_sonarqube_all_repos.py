"""
================================================================================
ESECUTORE SONARQUBE MULTI-REPO E MULTI-RELEASE (FASE 4 - QUALITÀ E DEBITO)
================================================================================
Descrizione generale:
  Legge le release definite nei CSV dentro `RELEASE_DIR`, verifica quali release
  hanno già un JSON valido (`ncloc > 0`), lavora in modo mirato sulle sole
  repository incomplete (salta le release già valide per riprendere da dove ti
  fermi in caso di interruzione), applica gli adattamenti necessari (Java 1.4/1.5/5/6,
  esclusione modulo `web-bundle` su GraphHopper, esclusione `sample_project_template`
  su JUnit4, fallback sorgenti/binaries per release senza pom.xml o senza
  `target/classes`) e aggiorna i CSV in tempo reale.

Cosa salva e dove (`OUT_DIR` = `.../progetto/output_sonarqube`):
- `output_sonarqube/<repo_key>/<repo_key>_r<NN>_<tag>_measures.json`:
      risposta JSON grezza dell'API SonarQube per ciascuno snapshot.
- `output_sonarqube/<repo_key>/<repo_key>_sonarqube_metrics.csv`:
      riepilogo delle release per la singola repository (aggiornato step-by-step).
- `output_sonarqube/global_sonarqube_metrics.csv`:
      dataset globale unificato di tutte le repository e release (aggiornato step-by-step).
- `output_sonarqube/pipeline_sonarqube_run.log`:
      log dettagliato dell'esecuzione.
================================================================================
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests


# ==============================================================================
# 1. CONFIGURAZIONE PERCORSI, JDK, MAVEN E SONARQUBE
# ==============================================================================
BASE_DIR = Path(r"C:\Users\antoc\Desktop\MAGISTRALE\Evoluzione e qualità del software\progetto")
REPOS_DIR = BASE_DIR / "repos"
RELEASE_DIR = BASE_DIR / "release"
OUT_DIR = BASE_DIR / "output_sonarqube"
LOG_FILE = OUT_DIR / "pipeline_sonarqube_run.log"

MVN_BIN = Path(r"C:\tools\apache-maven-3.10.2\bin")

JDK_11 = Path(r"C:\Program Files\Eclipse Adoptium\jdk-11.0.30.7-hotspot")
JDK_17 = Path(r"C:\Program Files\Eclipse Adoptium\jdk-17.0.21.10002-hotspot")
JDK_26 = Path(r"C:\Users\antoc\jdk-26")

SONAR_URL = os.environ.get("SONAR_HOST_URL", "http://localhost:9000").rstrip("/")
SONAR_TOKEN = os.environ.get("SONAR_TOKEN", "").strip()

# Se True, lavora solo sulle repository che non hanno ancora tutte le release valide
ONLY_INCOMPLETE_REPOS = True
# Se True, salta gli snapshot già salvati come JSON valido (per riprendere da dove ti fermi)
SKIP_EXISTING = True
# Se True, riesegue JSON esistenti incompleti, senza metriche o con ncloc <= 0
RECHECK_INVALID_JSON = True
# Se True, crea un pom.xml temporaneo se il tag non ha alcun pom.xml (ripulito poi con git)
ALLOW_SYNTHETIC_POM = True
# Se True, continua sulle release/repo successive anche se una build/scansione fallisce
CONTINUE_ON_ERROR = True
# Pausa (secondi) per attendere l'elaborazione lato server SonarQube prima di leggere le misure
CE_POLL_INTERVAL = 2.0
CE_POLL_TIMEOUT = 600.0

METRIC_KEYS = [
    "ncloc",
    "complexity",
    "cognitive_complexity",
    "duplicated_lines_density",
    "duplicated_lines",
    "sqale_index",
    "sqale_debt_ratio",
    "code_smells",
    "reliability_remediation_effort",
    "security_remediation_effort",
    "bugs",
    "vulnerabilities",
    "security_hotspots",
    "violations",
]

CSV_COLUMNS = [
    "repo_key",
    "release_order",
    "tag",
    "commit_sha",
    "project_key",
    "build_jdk",
    "status",
    *METRIC_KEYS,
    "sqale_hours",
]


def setup_logger(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("sonar_pipeline")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def build_env_with_jdk(jdk_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    if jdk_path.exists():
        env["JAVA_HOME"] = str(jdk_path)
        clean_parts = [
            p for p in env.get("Path", "").split(";")
            if p and not any(k in p.lower() for k in ["jdk-11", "jdk-17", "jdk-21", "jdk-26", "java\\jdk"])
        ]
        env["Path"] = f"{jdk_path}\\bin;" + ";".join(clean_parts)
    return env


def pick_jdk_env(jdk_hint: str | None, envs: dict[str, dict[str, str]]) -> tuple[str, dict[str, str]]:
    if jdk_hint:
        h = jdk_hint.strip().upper()
        if "11" in h and envs["JDK 11"].get("JAVA_HOME"):
            return "JDK 11", envs["JDK 11"]
        if "26" in h and envs["JDK 26"].get("JAVA_HOME"):
            return "JDK 26", envs["JDK 26"]
        if "17" in h and envs["JDK 17"].get("JAVA_HOME"):
            return "JDK 17", envs["JDK 17"]
    if envs["JDK 17"].get("JAVA_HOME"):
        return "JDK 17", envs["JDK 17"]
    return "JDK 11", envs["JDK 11"]


def run_cmd(cmd: list[str], cwd: Path, env: dict[str, str], logger: logging.Logger) -> None:
    resolved_cmd = cmd.copy()
    if resolved_cmd[0] == "mvn":
        candidates: list[Path] = []
        if MVN_BIN is not None:
            candidates.append(MVN_BIN / "mvn.cmd")
            candidates.append(MVN_BIN / "mvn.bat")
        in_path = shutil.which("mvn.cmd", path=env.get("Path")) or shutil.which("mvn", path=env.get("Path"))
        if in_path:
            candidates.append(Path(in_path))
        chosen = next((p for p in candidates if p.exists()), None)
        if chosen is None:
            raise FileNotFoundError(f"Maven non trovato in MVN_BIN={MVN_BIN} né in PATH.")
        resolved_cmd[0] = str(chosen)
    else:
        exe = shutil.which(resolved_cmd[0], path=env.get("Path"))
        if exe:
            resolved_cmd[0] = exe

    logger.info("  -> %s", " ".join(resolved_cmd))
    res = subprocess.run(resolved_cmd, cwd=str(cwd), env=env, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Comando fallito (exit={res.returncode}): {' '.join(resolved_cmd)}")


def clean_git_repo(repo_dir: Path, env: dict[str, str], logger: logging.Logger) -> None:
    try:
        run_cmd(["git", "checkout", "--force", "."], repo_dir, env, logger)
    except Exception as exc:
        logger.warning("git checkout --force . ha segnalato un avviso su %s: %s", repo_dir.name, exc)

    try:
        run_cmd(["git", "clean", "-fd"], repo_dir, env, logger)
    except Exception as exc:
        logger.warning("git clean -fd fallito su %s (%s); provo rimozione residui non tracciati.", repo_dir.name, exc)
        for rel_name in ["target", "node_modules"]:
            p = repo_dir / rel_name
            if p.exists():
                subprocess.run(
                    ["cmd", "/c", "rmdir", "/s", "/q", str(p)],
                    cwd=str(repo_dir),
                    env=env,
                    capture_output=True,
                )


def get_commit_sha(repo_dir: Path, env: dict[str, str]) -> str:
    res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(repo_dir),
        env=env,
        text=True,
        capture_output=True,
    )
    return res.stdout.strip() if res.returncode == 0 else ""


def adapt_legacy_java_targets(root_dir: Path, target_version: str = "1.8") -> None:
    """Allinea source/target Java obsoleti (1.4 / 1.5 / 1.6 / 1.7 / 5 / 6 / 7) a 1.8 nei pom.xml."""
    for pom in root_dir.rglob("pom.xml"):
        txt = pom.read_text(encoding="utf-8", errors="replace")
        new_txt = re.sub(
            r"<(maven\.compiler\.(?:source|target)|source|target)>\s*(?:1\.[4567]|[567])\s*</\1>",
            rf"<\1>{target_version}</\1>",
            txt,
        )
        if new_txt != txt:
            pom.write_text(new_txt, encoding="utf-8")


def sanitize_key(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", text.strip())
    return re.sub(r"_+", "_", cleaned).strip("_")


def _detect_source_dirs(build_dir: Path) -> list[str]:
    """Individua in modo affidabile le cartelle sorgenti Java della release."""
    src_candidates: list[str] = []
    for rel_src in ["src/main/java", "src"]:
        cand = build_dir / rel_src
        if cand.exists() and any(cand.rglob("*.java")):
            src_candidates.append(rel_src)
            break

    if not src_candidates:
        for sub_src in build_dir.rglob("src/main/java"):
            if sub_src.is_dir() and any(sub_src.rglob("*.java")):
                src_candidates.append(str(sub_src.relative_to(build_dir).as_posix()))

    if not src_candidates:
        # Fallback per strutture atipiche (es. file .java direttamente in una sottocartella o alla radice)
        java_files = list(build_dir.rglob("*.java"))
        if java_files:
            top_dirs = sorted({
                f.relative_to(build_dir).parts[0]
                for f in java_files
                if len(f.relative_to(build_dir).parts) > 1
            })
            if top_dirs:
                src_candidates.extend(top_dirs)
            else:
                src_candidates.append(".")

    return src_candidates if src_candidates else ["."]


def prepare_build_context(repo_dir: Path, repo_key: str, tag: str, logger: logging.Logger) -> tuple[Path, bool]:
    """
    Individua la directory contenente il pom.xml. Ignora eventuali pom di template
    (come `sample_project_template` in JUnit4) per usare un pom.xml temporaneo alla radice.
    """
    if (repo_dir / "pom.xml").exists():
        poms = [repo_dir / "pom.xml"]
    else:
        poms = [
            p for p in repo_dir.rglob("pom.xml")
            if "sample_project_template" not in {part.lower() for part in p.parts}
        ]

    if poms:
        poms.sort(key=lambda p: (len(p.parts), str(p)))
        build_dir = poms[0].parent
        if build_dir != repo_dir:
            logger.info("  -> pom.xml non alla radice: uso sottocartella %s", build_dir)
        return build_dir, False

    if not ALLOW_SYNTHETIC_POM:
        raise FileNotFoundError(f"Nessun pom.xml trovato in {repo_dir} per tag '{tag}'")

    logger.warning("  -> Nessun pom.xml principale trovato per %s (%s): creo pom.xml temporaneo.", repo_key, tag)
    src_dirs = _detect_source_dirs(repo_dir)
    primary_src = src_dirs[0]
    sources_csv = ",".join(src_dirs)

    synthetic_pom = f"""<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 http://maven.apache.org/xsd/maven-4.0.0.xsd">
  <modelVersion>4.0.0</modelVersion>
  <groupId>local.analysis</groupId>
  <artifactId>{sanitize_key(repo_key)}</artifactId>
  <version>{sanitize_key(tag) or "1.0.0"}</version>
  <properties>
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
    <maven.compiler.source>1.8</maven.compiler.source>
    <maven.compiler.target>1.8</maven.compiler.target>
    <sonar.sources>{sources_csv}</sonar.sources>
    <sonar.java.binaries>target/classes</sonar.java.binaries>
  </properties>
  <build>
    <sourceDirectory>{primary_src}</sourceDirectory>
    <plugins>
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-compiler-plugin</artifactId>
        <version>3.11.0</version>
        <configuration>
          <source>1.8</source>
          <target>1.8</target>
          <failOnError>false</failOnError>
        </configuration>
      </plugin>
    </plugins>
  </build>
</project>
"""
    (repo_dir / "pom.xml").write_text(synthetic_pom, encoding="utf-8")
    return repo_dir, True


def is_measure_json_valid(raw_data: dict[str, Any]) -> bool:
    measures = {
        m.get("metric"): m.get("value")
        for m in raw_data.get("component", {}).get("measures", [])
        if m.get("metric")
    }
    if not measures:
        return False
    ncloc_val = pd.to_numeric(measures.get("ncloc"), errors="coerce")
    if pd.isna(ncloc_val) or float(ncloc_val) <= 0:
        return False
    return True


def build_row_from_saved_json(
    raw_saved: dict[str, Any],
    repo_key: str,
    idx: int,
    tag: str,
    project_key: str,
    jdk_hint: str | None,
) -> dict[str, Any]:
    measures = {
        m.get("metric"): m.get("value")
        for m in raw_saved.get("component", {}).get("measures", [])
        if m.get("metric")
    }
    row: dict[str, Any] = {
        "repo_key": repo_key,
        "release_order": idx,
        "tag": tag,
        "commit_sha": raw_saved.get("_meta", {}).get("commit_sha", ""),
        "project_key": project_key,
        "build_jdk": raw_saved.get("_meta", {}).get("build_jdk", jdk_hint or ""),
        "status": raw_saved.get("_meta", {}).get("status", "SKIPPED_EXISTING"),
    }
    for k in METRIC_KEYS:
        row[k] = measures.get(k)
    sqale_num = pd.to_numeric(row.get("sqale_index"), errors="coerce")
    row["sqale_hours"] = round(float(sqale_num) / 60.0, 4) if pd.notna(sqale_num) else None
    return row


def load_release_catalog(release_dir: Path, repos_dir: Path, logger: logging.Logger) -> dict[str, list[tuple[str, str | None]]]:
    catalog: dict[str, list[tuple[str, str | None]]] = {}
    if not release_dir.exists():
        raise FileNotFoundError(f"Cartella release non trovata: {release_dir}")

    for csv_path in sorted(release_dir.glob("*.csv")):
        stem = csv_path.stem.lower()
        repo_key = stem.replace("_releases", "").replace("_release", "").replace("releases_", "")

        if not (repos_dir / repo_key).exists():
            matches = [d.name for d in repos_dir.iterdir() if d.is_dir() and d.name.lower() == repo_key]
            if matches:
                repo_key = matches[0]
            else:
                logger.warning("Nessun clone trovato in %s per il CSV %s", repos_dir, csv_path.name)
                continue

        df = pd.read_csv(csv_path)
        tag_col = next(
            (c for c in ["tag", "release", "version", "commit", "git_tag", "ref"] if c in df.columns),
            None,
        )
        if tag_col is None:
            str_cols = [c for c in df.columns if df[c].dtype == object]
            tag_col = str_cols[0] if str_cols else df.columns[0]

        jdk_col = next((c for c in ["jdk", "java", "build_jdk"] if c in df.columns), None)

        releases: list[tuple[str, str | None]] = []
        for _, r in df.iterrows():
            tag_val = str(r[tag_col]).strip()
            if not tag_val or tag_val.lower() == "nan":
                continue
            jdk_val = str(r[jdk_col]).strip() if (jdk_col and pd.notna(r[jdk_col])) else None
            releases.append((tag_val, jdk_val))

        if releases:
            catalog[repo_key] = releases
            logger.info("Caricate %d release per '%s' da %s", len(releases), repo_key, csv_path.name)

    return catalog


def count_valid_releases(repo_key: str, releases: list[tuple[str, str | None]], repo_out_dir: Path) -> int:
    valid = 0
    for idx, (tag, _) in enumerate(releases, start=1):
        json_path = repo_out_dir / f"{repo_key}_r{idx:02d}_{sanitize_key(tag)}_measures.json"
        if json_path.exists():
            try:
                raw_saved = json.loads(json_path.read_text(encoding="utf-8"))
                if is_measure_json_valid(raw_saved):
                    valid += 1
            except Exception:
                pass
    return valid


def ensure_sonar_project(sonar_url: str, project_key: str, project_name: str, token: str) -> None:
    resp = requests.post(
        f"{sonar_url}/api/projects/create",
        data={"project": project_key, "name": project_name},
        auth=(token, ""),
        timeout=20,
    )
    if resp.status_code not in (200, 201, 400):
        resp.raise_for_status()


def wait_for_ce_task(sonar_url: str, project_key: str, token: str, logger: logging.Logger) -> None:
    deadline = time.time() + CE_POLL_TIMEOUT
    while time.time() < deadline:
        try:
            resp = requests.get(
                f"{sonar_url}/api/ce/activity",
                params={"component": project_key, "ps": 5},
                auth=(token, ""),
                timeout=20,
            )
            if resp.status_code == 200:
                tasks = resp.json().get("tasks", [])
                in_progress = [t for t in tasks if t.get("status") in ("PENDING", "IN_PROGRESS")]
                if not in_progress and tasks:
                    return
        except Exception:
            pass
        time.sleep(CE_POLL_INTERVAL)
    logger.warning("Timeout attesa Compute Engine per %s; procedo alla lettura misure.", project_key)


def fetch_sonar_measures(sonar_url: str, project_key: str, token: str, metrics: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    resp = requests.get(
        f"{sonar_url}/api/measures/component",
        params={"component": project_key, "metricKeys": ",".join(metrics)},
        auth=(token, ""),
        timeout=30,
    )
    resp.raise_for_status()
    raw_json = resp.json()
    extracted = {
        m.get("metric"): m.get("value")
        for m in raw_json.get("component", {}).get("measures", [])
        if m.get("metric")
    }
    return extracted, raw_json


def write_csv_checkpoints(
    repo_key: str | None,
    repo_out_dir: Path | None,
    repo_rows: list[dict[str, Any]],
    all_rows_by_repo: dict[str, list[dict[str, Any]]],
    out_dir: Path,
) -> None:
    """Salva subito i CSV aggiornati per permettere riprese sicure in caso di interruzione."""
    if repo_key and repo_out_dir and repo_rows:
        df_repo = pd.DataFrame(repo_rows).reindex(columns=CSV_COLUMNS)
        df_repo.to_csv(repo_out_dir / f"{repo_key}_sonarqube_metrics.csv", index=False, encoding="utf-8")

    flat_rows: list[dict[str, Any]] = []
    for r_key in sorted(all_rows_by_repo.keys()):
        flat_rows.extend(all_rows_by_repo[r_key])

    if flat_rows:
        df_global = pd.DataFrame(flat_rows).reindex(columns=CSV_COLUMNS)
        df_global.to_csv(out_dir / "global_sonarqube_metrics.csv", index=False, encoding="utf-8")


def run_build_and_sonar(
    repo_key: str,
    tag: str,
    project_key: str,
    build_dir: Path,
    repo_dir: Path,
    used_synthetic: bool,
    build_env: dict[str, str],
    sonar_env: dict[str, str],
    logger: logging.Logger,
) -> str:
    """
    Esegue compilazione e scansione SonarQube con strategie mirate per:
    - vecchie versioni Java (source/target 1.8 fallback)
    - modulo frontend web-bundle su GraphHopper (esclusione se fallisce la build completa)
    - release senza pom.xml o senza target/classes
    """
    compiler_fallback_args = [
        "-Dmaven.compiler.source=1.8",
        "-Dmaven.compiler.target=1.8",
        "-Dsource=1.8",
        "-Dtarget=1.8",
    ]
    exclude_web_bundle_args = [
        "-pl",
        "!graphhopper-web-bundle,!web-bundle",
    ]

    status = "OK_SYNTHETIC_POM" if used_synthetic else "OK"
    compiled_ok = False

    try:
        run_cmd(["mvn", "clean", "compile", "-DskipTests"], build_dir, build_env, logger)
        compiled_ok = True
    except Exception as exc1:
        logger.warning("Compile standard fallita per %s (%s): %s", repo_key, tag, exc1)
        try:
            run_cmd(["mvn", "clean", "compile", "-DskipTests", *compiler_fallback_args], build_dir, build_env, logger)
            compiled_ok = True
            status = "OK_JAVA8_FALLBACK"
        except Exception as exc2:
            logger.warning("Compile con fallback Java 8 fallita per %s (%s): %s", repo_key, tag, exc2)
            if repo_key == "graphhopper":
                try:
                    run_cmd(
                        ["mvn", "clean", "compile", "-DskipTests", *compiler_fallback_args, *exclude_web_bundle_args],
                        build_dir,
                        build_env,
                        logger,
                    )
                    compiled_ok = True
                    status = "OK_NO_WEB_BUNDLE"
                except Exception as exc3:
                    logger.warning("Compile GraphHopper senza web-bundle fallita per %s: %s", repo_key, exc3)

    if not compiled_ok and not used_synthetic:
        logger.warning("Procedo comunque con scansione SonarQube sui sorgenti per %s (%s).", repo_key, tag)
        status = "OK_SOURCES_ONLY"

    extra_sonar_args: list[str] = []
    if status == "OK_NO_WEB_BUNDLE":
        extra_sonar_args.extend(exclude_web_bundle_args)

    src_dirs = _detect_source_dirs(build_dir)
    class_dirs = [str(p.relative_to(build_dir).as_posix()) for p in build_dir.rglob("target/classes") if p.is_dir()]
    if not class_dirs:
        extra_sonar_args.append("-Dsonar.java.binaries=target/classes")
        extra_sonar_args.append(f"-Dsonar.sources={','.join(src_dirs)}")
    elif used_synthetic:
        extra_sonar_args.append("-Dsonar.java.binaries=target/classes")
        extra_sonar_args.append(f"-Dsonar.sources={','.join(src_dirs)}")

    base_sonar_cmd = [
        "mvn",
        "org.sonarsource.scanner.maven:sonar-maven-plugin:sonar",
        "-DskipTests",
        f"-Dsonar.projectKey={project_key}",
        f"-Dsonar.projectName={repo_key} ({tag})",
        f"-Dsonar.host.url={SONAR_URL}",
        f"-Dsonar.token={SONAR_TOKEN}",
    ]

    try:
        run_cmd([*base_sonar_cmd, *extra_sonar_args], build_dir, sonar_env, logger)
    except Exception as sonar_exc:
        logger.warning("Scansione SonarQube fallita per %s (%s): %s; riprovo con sonar.sources espliciti.", repo_key, tag, sonar_exc)
        retry_args = [
            a for a in extra_sonar_args
            if not a.startswith("-Dsonar.sources=") and not a.startswith("-Dsonar.java.binaries=")
        ]
        retry_args.extend(["-Dsonar.java.binaries=target/classes", f"-Dsonar.sources={','.join(src_dirs)}"])
        run_cmd([*base_sonar_cmd, *retry_args], build_dir, sonar_env, logger)
        status = "OK_SOURCES_ONLY"

    return status


def main() -> None:
    logger = setup_logger(LOG_FILE)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    if not SONAR_TOKEN:
        raise ValueError(
            "Variabile d'ambiente SONAR_TOKEN non impostata. "
            "Impostala in PowerShell con: $env:SONAR_TOKEN=\"<tuo_token>\""
        )

    envs = {
        "JDK 11": build_env_with_jdk(JDK_11),
        "JDK 17": build_env_with_jdk(JDK_17),
        "JDK 26": build_env_with_jdk(JDK_26),
    }
    default_env = envs["JDK 17"] if envs["JDK 17"].get("JAVA_HOME") else os.environ.copy()

    catalog = load_release_catalog(RELEASE_DIR, REPOS_DIR, logger)
    if not catalog:
        raise RuntimeError("Nessuna repository con release trovata. Controlla RELEASE_DIR e REPOS_DIR.")

    all_rows_by_repo: dict[str, list[dict[str, Any]]] = {}

    for repo_key, releases in catalog.items():
        repo_dir = REPOS_DIR / repo_key
        repo_out_dir = OUT_DIR / repo_key
        repo_out_dir.mkdir(parents=True, exist_ok=True)
        repo_rows: list[dict[str, Any]] = []

        valid_count = count_valid_releases(repo_key, releases, repo_out_dir)
        is_complete = valid_count >= len(releases)

        logger.info("============================================================")
        logger.info("REPOSITORY: %s (%d/%d release già valide)", repo_key, valid_count, len(releases))
        logger.info("============================================================")

        for idx, (tag, jdk_hint) in enumerate(releases, start=1):
            snap_prefix = f"{repo_key}_r{idx:02d}_{sanitize_key(tag)}"
            json_path = repo_out_dir / f"{snap_prefix}_measures.json"
            project_key = sanitize_key(f"{repo_key}_r{idx:02d}_{tag}")

            if json_path.exists():
                try:
                    raw_saved = json.loads(json_path.read_text(encoding="utf-8"))
                    if (SKIP_EXISTING and (not RECHECK_INVALID_JSON or is_measure_json_valid(raw_saved))) or (
                        ONLY_INCOMPLETE_REPOS and is_complete and is_measure_json_valid(raw_saved)
                    ):
                        row = build_row_from_saved_json(raw_saved, repo_key, idx, tag, project_key, jdk_hint)
                        repo_rows.append(row)
                        all_rows_by_repo[repo_key] = repo_rows
                        continue
                except Exception as exc:
                    logger.warning("JSON esistente non leggibile per %s, rieseguo: %s", snap_prefix, exc)

            if ONLY_INCOMPLETE_REPOS and is_complete:
                continue

            try:
                logger.info("[%s %d/%d] Checkout release '%s'", repo_key, idx, len(releases), tag)
                clean_git_repo(repo_dir, default_env, logger)
                run_cmd(["git", "checkout", tag], repo_dir, default_env, logger)

                build_dir, used_synthetic = prepare_build_context(repo_dir, repo_key, tag, logger)
                adapt_legacy_java_targets(build_dir, "1.8")

                commit_sha = get_commit_sha(repo_dir, default_env)
                jdk_label, build_env = pick_jdk_env(jdk_hint, envs)
                sonar_env = envs["JDK 26"] if envs["JDK 26"].get("JAVA_HOME") else build_env

                ensure_sonar_project(SONAR_URL, project_key, f"{repo_key} ({tag})", SONAR_TOKEN)

                final_status = run_build_and_sonar(
                    repo_key=repo_key,
                    tag=tag,
                    project_key=project_key,
                    build_dir=build_dir,
                    repo_dir=repo_dir,
                    used_synthetic=used_synthetic,
                    build_env=build_env,
                    sonar_env=sonar_env,
                    logger=logger,
                )

                clean_git_repo(repo_dir, default_env, logger)

                wait_for_ce_task(SONAR_URL, project_key, SONAR_TOKEN, logger)
                measures, raw_json = fetch_sonar_measures(SONAR_URL, project_key, SONAR_TOKEN, METRIC_KEYS)

                raw_json["_meta"] = {
                    "repo_key": repo_key,
                    "release_order": idx,
                    "tag": tag,
                    "commit_sha": commit_sha,
                    "project_key": project_key,
                    "build_jdk": jdk_label,
                    "synthetic_pom": used_synthetic,
                    "status": final_status,
                }
                json_path.write_text(json.dumps(raw_json, indent=2), encoding="utf-8")

                row: dict[str, Any] = {
                    "repo_key": repo_key,
                    "release_order": idx,
                    "tag": tag,
                    "commit_sha": commit_sha,
                    "project_key": project_key,
                    "build_jdk": jdk_label,
                    "status": final_status,
                }
                for k in METRIC_KEYS:
                    row[k] = measures.get(k)
                sqale_num = pd.to_numeric(row.get("sqale_index"), errors="coerce")
                row["sqale_hours"] = round(float(sqale_num) / 60.0, 4) if pd.notna(sqale_num) else None

                repo_rows.append(row)
                all_rows_by_repo[repo_key] = repo_rows
                write_csv_checkpoints(repo_key, repo_out_dir, repo_rows, all_rows_by_repo, OUT_DIR)

                logger.info(
                    "[%s] Completato %s (%s) -> sqale_index=%s, ncloc=%s",
                    repo_key,
                    tag,
                    final_status,
                    row.get("sqale_index"),
                    row.get("ncloc"),
                )

            except Exception as exc:
                logger.error("Errore su %s release '%s': %s", repo_key, tag, exc)
                try:
                    subprocess.run(["git", "checkout", "--force", "."], cwd=str(repo_dir), env=default_env, capture_output=True)
                    subprocess.run(["git", "clean", "-fd"], cwd=str(repo_dir), env=default_env, capture_output=True)
                except Exception:
                    pass
                if not CONTINUE_ON_ERROR:
                    write_csv_checkpoints(repo_key, repo_out_dir, repo_rows, all_rows_by_repo, OUT_DIR)
                    raise

        if repo_rows:
            all_rows_by_repo[repo_key] = repo_rows
            write_csv_checkpoints(repo_key, repo_out_dir, repo_rows, all_rows_by_repo, OUT_DIR)
            logger.info("Aggiornato CSV repository: %s", repo_out_dir / f"{repo_key}_sonarqube_metrics.csv")

    if all_rows_by_repo:
        write_csv_checkpoints(None, None, [], all_rows_by_repo, OUT_DIR)
        total_rows = sum(len(v) for v in all_rows_by_repo.values())
        logger.info("Salvato CSV globale SonarQube: %s (%d righe)", OUT_DIR / "global_sonarqube_metrics.csv", total_rows)
    else:
        logger.warning("Nessuna riga raccolta per il CSV globale.")


if __name__ == "__main__":
    main()