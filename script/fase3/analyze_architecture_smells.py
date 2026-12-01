"""
================================================================================
PIPELINE DI ANALISI ARCHITECTURE SMELLS CON DESIGNITEJAVA (FASE 3)
================================================================================
Descrizione generale:
  Questo script Python automatizza l'esecuzione di DesigniteJava (in versione
  Professional / accademica) su una lista di repository Java e sulle relative
  release/snapshot selezionate (tipicamente 8-12 versioni per progetto),
  organizzando i file CSV di output per repository e per release, e calcolando
  metriche sintetiche coerenti con il modello di analisi (D1 Evoluzione e
  D2 Hotspot):
- Conteggio degli smell per tipologia (focus su smell architetturali come
      Cyclic Dependency, Hub-like Dependency, Unstable Dependency, God Component,
      Feature Concentration, ecc., in base all'output di DesigniteJava).
- Densità degli smell per package (es. smell per package analizzato).
- Ciclo di vita di ciascuno smell tra release consecutive:
      NEW (nuovo), PERSISTENT (persistente), RESOLVED (risolto).

Come funziona la pipeline / prototipo riproducibile:
1. Legge la configurazione dei percorsi e l'elenco delle repository/release
     (può leggere anche i file Excel dalla cartella `release/` se presente,
      oppure usare direttamente il catalogo predefinito nello script).
2. Per ciascuna repository e ciascuna release ordinata cronologicamente/per
     ordine di release:
       a) Effettua `git checkout --detach <commit_hash_o_tag>` con pulizia
          della working tree.
       b) Invoca `java.exe -jar DesigniteJava.jar -i <input_dir> -o <raw_out_dir>`
          su una sottocartella vuota (`designite_raw`) e salva i log nella
          cartella superiore della release.
       c) Carica `ArchitectureSmells.csv` (e metriche dai CSV generati) da
          `designite_raw` per calcolare i riepiloghi per release e il confronto
          tra release consecutive (NEW / PERSISTENT / RESOLVED).
3. Salva i risultati in una cartella di output dedicata (`output_designite/`),
     suddivisi per repository e per release, insieme a tabelle riassuntive CSV.

Portabilità (come adattarlo ad altri ambienti o compagni di gruppo):
  Per eseguire questo prototipo su un'altra macchina o con altri percorsi,
  è sufficiente modificare le costanti nella sezione `CONFIGURAZIONE PERCORSI`
  all'inizio dello script (BASE_PROJECT_DIR, JAVA_EXE, DESIGNITE_JAR, GIT_EXE,
  REPOS_DIR, RELEASES_DIR, OUTPUT_DIR).

Requisiti e dipendenze:
- Python 3.9+
- Git installato e disponibile nel PATH (oppure indicare GIT_EXE)
- Java Runtime / JDK installato (es. JDK 11 / 17 / 26) e DesigniteJava.jar
- Pacchetti Python consigliati: `pandas`, `openpyxl` (opzionale per leggere .xlsx)
================================================================================
"""

from __future__ import annotations

import csv
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

try:
    import pandas as pd
except ImportError:
    pd = None


# ==============================================================================
# CONFIGURAZIONE PERCORSI (MODIFICARE QUI PER ADATTARE AD ALTRO AMBIENTE)
# ==============================================================================
BASE_PROJECT_DIR = Path(r"C:\Users\antoc\Desktop\MAGISTRALE\Evoluzione e qualità del software\progetto")

# Eseguibile Java, jar di DesigniteJava e Git
JAVA_EXE = Path(r"C:\Users\antoc\jdk-26\bin\java.exe")
DESIGNITE_JAR = BASE_PROJECT_DIR / "tools" / "DesigniteJava.jar"
GIT_EXE = "git"

# Cartelle di input e output
REPOS_DIR = BASE_PROJECT_DIR / "repos"
RELEASES_DIR = BASE_PROJECT_DIR / "release"
OUTPUT_DIR = BASE_PROJECT_DIR / "output_designite"

# Comportamento esecuzione
CLEAN_UNTRACKED_BEFORE_CHECKOUT = True           # Ripulisce file locali/residui prima di ogni checkout
SKIP_IF_ALREADY_ANALYZED = False               # Imposta True per saltare release già analizzate
MAX_RELEASES_PER_REPO_TEST: Optional[int] = None  # Es. 2 per test rapido, None per analizzare tutte le release

# Nome sottocartella vuota passata a DesigniteJava (-o)
DESIGNITE_RAW_SUBDIR = "designite_raw"


@dataclass
class ReleaseSpec:
    repo_key: str
    order: int
    tag: str
    commit_hash: str
    commit_date: str = ""
    jdk: str = ""
    note: str = ""


@dataclass
class RepoSpec:
    repo_key: str
    display_name: str
    folder_name: str
    clone_url: str
    subpath_in_repo: str = ""  # Es. modulo specifico se necessario, vuoto = intera repo
    releases: List[ReleaseSpec] = field(default_factory=list)


# ==============================================================================
# CATALOGO REPOSITORY E RELEASE
# ==============================================================================
def build_default_catalog() -> List[RepoSpec]:
    raw_data: List[Tuple[str, str, str, str, List[Tuple[int, str, str, str, str, str]]]] = [
        (
            "commons-compress",
            "Apache Commons Compress",
            "commons-compress",
            "https://github.com/apache/commons-compress.git",
            [
                (1, "rel/1.22", "5183d0b08c0897e6f0c41a038487b7c795136425", "2022-10-25T14:33:45-05:00", "", "auto-selected (last releases)"),
                (2, "rel/commons-compress-1.23.0", "b19df3e5b9a85000cf46be3afd998fc58c0ea538", "2023-03-18T13:33:50-04:00", "", "auto-selected (last releases)"),
                (3, "rel/commons-compress-1.24.0", "e52eabe9c0eb47b436e873ad7cb83fe737164dec", "2023-09-04T08:38:08-04:00", "", "auto-selected (last releases)"),
                (4, "rel/commons-compress-1.25.0", "38dec7fb4690c023ef0af9661e0e1ae4f254a769", "2023-11-12T17:09:27-05:00", "", "auto-selected (last releases)"),
                (5, "rel/commons-compress-1.26.0", "acaf5642b1e16d872870a4dc4618e46ccd349493", "2024-02-17T18:43:57-05:00", "", "auto-selected (last releases)"),
                (6, "rel/commons-compress-1.26.1", "81ac94151eedc61c2131239362a051e30c5e9e59", "2024-03-05T17:15:14-05:00", "", "auto-selected (last releases)"),
                (7, "rel/commons-compress-1.26.2", "95727006cac0892c654951c4e7f1db142462f22a", "2024-05-18T15:31:24+00:00", "", "auto-selected (last releases)"),
                (8, "rel/commons-compress-1.27.0", "88efab75016ede0a4d021cbe8d0de0c7fdbf1d7d", "2024-08-03T21:39:22+00:00", "", "auto-selected (last releases)"),
                (9, "rel/commons-compress-1.27.1", "8de4d85b09a5d60e03191c0d362797de253a3516", "2024-08-17T00:26:51+00:00", "", "auto-selected (last releases)"),
                (10, "rel/commons-compress-1.28.0", "852d9c23b94127feafc1649d9c7f13d4df338845", "2025-07-26T20:43:38+00:00", "", "auto-selected (last releases)"),
            ],
        ),
        (
            "commons-cli",
            "Apache Commons CLI",
            "commons-cli",
            "https://github.com/apache/commons-cli.git",
            [
                (1, "cli-1.2", "636fac44643c497373b747097bd46b457bddbc8e", "2010-06-19T19:41:47+00:00", "JDK 11", "Release stabile; target Java storico adattato in build"),
                (2, "cli-1.3-RC1", "c5d74a52c724693a8e80a0a11ddfe7f285985db3", "2015-05-03T14:52:00+00:00", "JDK 11", "Release candidate (RC) inclusa per uniformita a 10 snapshot; target Java adattato"),
                (3, "cli-1.3", "d33c73f9d8cd8c6ae93f016596aad11351a8afce", "2015-05-09T18:00:48+00:00", "JDK 11", "Release stabile; target Java storico adattato in build"),
                (4, "cli-1.3.1", "41d3dbf00f3e2041f5e407b9b96d8f048ab388d9", "2015-06-17T19:09:27+00:00", "JDK 11", "Release stabile; target Java storico adattato in build"),
                (5, "cli-1.4-RC1", "3f150ee61685fca466b38292144ce79d4755d749", "2017-03-09T12:58:33+00:00", "JDK 11", "Release candidate (RC) inclusa per uniformita a 10 snapshot; target Java adattato"),
                (6, "cli-1.4", "f7153c3c10cc8060d3858a6a90d7ddccd0b3533e", "2017-03-13T09:44:19+00:00", "JDK 11", "Release stabile; target Java storico adattato in build"),
                (7, "commons-cli-1.5.0", "e81a871025cd2dd5bc1d3b473c3c495533e7b8f4", "2021-10-23T17:41:15-04:00", "JDK 11", "Release stabile; target Java storico adattato in build"),
                (8, "rel/commons-cli-1.6.0", "0d29a55998aa52be8832497527e266630f97c371", "2023-10-23T12:55:19-04:00", "JDK 17", "Release stabile"),
                (9, "rel/commons-cli-1.7.0", "caed6714a73ce366aebccebf4a21e287d6d34ae0", "2024-04-13T02:23:11+00:00", "JDK 17", "Release stabile"),
                (10, "rel/commons-cli-1.8.0", "91369572408eff424ff5cec2d46dd9667ceba1b3", "2024-05-19T14:45:29+00:00", "JDK 17", "Release stabile"),
            ],
        ),
        (
            "commons-codec",
            "Apache Commons Codec",
            "commons-codec",
            "https://github.com/apache/commons-codec.git",
            [
                (1, "rel/commons-codec-1.17.0", "5d809fe3d729bde9b507a51d2b2ed659da053692", "2024-04-20T18:09:25+00:00", "", "auto-selected (last releases)"),
                (2, "rel/commons-codec-1.17.1", "965109705c5236b05011e1c45f47d991abfa521e", "2024-07-12T16:18:11+00:00", "", "auto-selected (last releases)"),
                (3, "rel/commons-codec-1.17.2", "19626132f74dc16dd4548f838d1fded1da5285a2", "2024-12-28T14:15:26+00:00", "", "auto-selected (last releases)"),
                (4, "rel/commons-codec-1.18.0", "5f76abb946164b943bc2cf367bc1d70b8f6e70d1", "2025-01-27T09:14:30-05:00", "", "auto-selected (last releases)"),
                (5, "rel/commons-codec-1.19.0", "351cb22e1e1948aaabb39a463dce631bea156125", "2025-07-19T17:18:27+00:00", "", "auto-selected (last releases)"),
                (6, "rel/commons-codec-1.20.0", "b20db1f1fa6ee7b0536f6a25c9c33f8289c22098", "2025-11-02T20:02:56+00:00", "", "auto-selected (last releases)"),
                (7, "rel/commons-codec-1.21.0", "91c44048f2751ef89567cd50ff04851da4f56e3f", "2026-01-23T14:16:37+00:00", "", "auto-selected (last releases)"),
                (8, "rel/commons-codec-1.22.0", "81a6295f071df5819893422a397d94bc396f2edd", "2026-04-19T11:12:11+00:00", "", "auto-selected (last releases)"),
                (9, "rel/commons-codec-1.22.1", "dc8f6c832a30f524bf12a5ae7ab013e4ad7c088f", "2026-07-27T00:11:20+00:00", "", "auto-selected (last releases)"),
                (10, "rel/commons-codec-1.23.0", "1147e788058ee67509616903cbe2ddd149e02a04", "2026-10-10T08:00:51-04:00", "", "auto-selected (last releases)"),
            ],
        ),
        (
            "commons-lang",
            "Apache Commons Lang",
            "commons-lang",
            "https://github.com/apache/commons-lang.git",
            [
                (1, "rel/commons-lang-3.13.0", "bcc10b359318397a4d12dbaef22b101725bc6323", "2023-07-23T15:40:39-04:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (2, "rel/commons-lang-3.14.0", "c8774fa74adbbbcd4e5f915ab6bc3aa10d877419", "2023-11-18T09:54:12-05:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (3, "rel/commons-lang-3.15.0", "535ec32c680a6581739a41bf97ecb8b8718c73b8", "2024-07-13T22:44:50+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (4, "rel/commons-lang-3.16.0", "6a2a10d88885343cfe37c1d9fa42ac5edda7cab5", "2024-08-01T12:16:40+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (5, "rel/commons-lang-3.17.0", "29ccc7665f3bc5d84155a3092ab2209a053324e6", "2024-08-24T18:59:45+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (6, "rel/commons-lang-3.18.0", "5b59487808d0b86a94ad7a1ebd4c200e09b7be09", "2025-07-06T17:31:40+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (7, "rel/commons-lang-3.19.0", "3d1eb7718a79d18cc2ab57e7ab3b894426ec7c2f", "2025-09-19T22:17:27+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (8, "rel/commons-lang-3.20.0", "598dfc163b8b410fb3bb8794521206ec8dcec82a", "2025-11-12T19:55:59+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (9, "rel/commons-lang-3.21.0", "155db038d73fe0ea49612d42ae70f6e48ee3ebb9", "2026-09-25T19:56:43+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
                (10, "rel/commons-lang-3.22.0", "562de6e40e0742f471adefcf05bd4b273d995028", "2026-11-08T14:07:59+00:00", "JDK 17", "Release stabile; target bytecode 1.8 compilato con JDK 17"),
            ],
        ),
        (
            "graphhopper",
            "GraphHopper",
            "graphhopper",
            "https://github.com/graphhopper/graphhopper.git",
            [
                (1, "5.0", "d12e315f431d749b7de52d885e28fe48e592169d", "2022-03-23T10:26:49+01:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (2, "5.1", "81e1fca5541a5ad89eb3e5d05cd7b412a5d86566", "2022-04-20T23:23:09+02:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (3, "5.2", "24f4c95bf57bf2c5c09fcfbffd1363dc8b38a5f3", "2022-04-28T12:24:01+02:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (4, "6.0", "02cb7e28ca929fdfe7d905fdd14488d3996a75ad", "2022-09-13T10:30:05+02:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (5, "6.2", "6d3da37960f56aa6b9c4b1ffd77f70ebebff8747", "2022-10-23T20:44:37+02:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (6, "7.0", "b0a129cc0c7266c0299854f0f73335d83ef4ec52", "2023-03-09T21:43:27+01:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (7, "8.0", "1e224ae6bb1807ebc5037fb8de07c4f7cfaee749", "2023-10-17T11:52:48+02:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (8, "9.1", "73e6b7cc3ca163ce0b53692f7cd732dba170bfce", "2024-05-04T23:47:26+02:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (9, "10.2", "d8a531a963ce874276af4aa6a4a1f4383ea9b3fa", "2025-01-20T09:35:03+01:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
                (10, "11.1", "ebb578f4e94db72e82f2f8d3bc69417758e16e1c", "2026-09-29T14:58:19+02:00", "JDK 17", "Release stabile; moduli backend/core (esclusi web-bundle e web)"),
            ],
        ),
        (
            "gson",
            "Google Gson",
            "gson",
            "https://github.com/google/gson.git",
            [
                (1, "gson-parent-2.4", "80c13447ed09f774c879b06e40f288e881b75e4e", "2015-10-03T17:38:17-07:00", "JDK 11", "Target adattato temporaneamente da 1.5 a 1.6 in test"),
                (2, "gson-parent-2.6", "b8220eb19513fa908908b467b97ff8f823b34e1c", "2016-02-11T13:03:10-05:00", "JDK 11", ""),
                (3, "gson-parent-2.7", "9722b00372672214794edea844a236d83e72b273", "2016-06-14T16:52:28-07:00", "JDK 11", ""),
                (4, "gson-parent-2.8.0", "e9ead40302b3466f557a82f924907de59462deb9", "2016-10-26T23:01:37-07:00", "JDK 11", ""),
                (5, "gson-parent-2.8.9", "6a368d89da37917be7714c3072b8378f4120110a", "2021-10-29T12:58:54-07:00", "JDK 11", ""),
                (6, "gson-parent-2.9.1", "bb9a1f255aa7e7a07bf42f5bffe04f9204a59eb1", "2022-07-31T14:25:32-07:00", "JDK 17", ""),
                (7, "gson-parent-2.10.1", "2ce6a6106c22bf0cce2e39f68b0da2f117d6e66b", "2023-01-06T07:42:31-08:00", "JDK 17", ""),
                (8, "gson-parent-2.12.0", "aaf7a12d8004a8b6e51a713ce5b0a42c3e78809c", "2025-01-27T14:40:14-08:00", "JDK 17", ""),
                (9, "gson-parent-2.13.2", "686fad782d969d8f15c7581a5435a208b810caa7", "2025-09-10T13:39:07-07:00", "JDK 17", ""),
                (10, "gson-parent-2.15.0", "fcd416909db2bea96eb916bcfb2d0a83cb9b86c3", "2026-10-24T01:06:59+00:00", "JDK 17", ""),
            ],
        ),
        (
            "junit4",
            "JUnit 4",
            "junit4",
            "https://github.com/junit-team/junit4.git",
            [
                (1, "r4.8", "5a3a326096cf65a58272ee89a5ef1c164cfd9d33", "2009-11-30T23:08:09-05:00", "", "auto-selected (last releases)"),
                (2, "r4.8.1", "832bb8322f2ca09af52769a0198b276269b53988", "2009-12-08T10:15:44-05:00", "", "auto-selected (last releases)"),
                (3, "r4.8.2", "a30e87b6ac67f14a42b97d427bb1c8c6ba18cd87", "2010-04-08T13:04:17-04:00", "jdk8", "auto-selected (last releases)"),
                (4, "r4.9", "61f06547599bb6b98bca99d5bc457eb20bc17cab", "2011-08-22T14:20:52-04:00", "", "auto-selected (last releases)"),
                (5, "r4.10", "45a44647e7306262162e1346b750c3209019f2e1", "2011-09-29T14:18:35-04:00", "", "auto-selected (last releases)"),
                (6, "r4.11", "c2e4d911fadfbd64444fb285342a8f1b72336169", "2012-11-13T12:10:09-08:00", "", "auto-selected (last releases)"),
                (7, "r4.12", "64155f8a9babcfcf4263cf4d08253a1556e75481", "2014-12-04T11:13:56-05:00", "jdk8", "auto-selected (last releases)"),
                (8, "r4.13", "038f7518fc1018b26df608e3e5dce6db4611be29", "2020-01-01T16:43:55+01:00", "jdk8", "auto-selected (last releases)"),
                (9, "r4.13.1", "1b683f4ec07bcfa40149f086d32240f805487e66", "2020-10-11T17:18:49+02:00", "jdk8", "auto-selected (last releases)"),
                (10, "r4.13.2", "05fe2a64f59127c02135be22f416e91260d6ede6", "2021-02-13T17:30:49+01:00", "jdk8", "auto-selected (last releases)"),
            ],
        ),
        (
            "thumbnailator",
            "Thumbnailator",
            "thumbnailator",
            "https://github.com/coobird/thumbnailator.git",
            [
                (1, "0.4.1", "a732e9f2e59fa0da73e8a3c5d3ddb25b11bbc8d1", "2012-04-03T02:14:21+09:00", "JDK 11", "Target 1.5 adattato temporaneamente a 1.7 in build"),
                (2, "0.4.3", "a33325e345ba9ca49a2d32d9cd1d26ffaef12a77", "2013-01-03T15:52:37+09:00", "JDK 11", "Target 1.5 adattato temporaneamente a 1.7 in build"),
                (3, "0.4.5", "48290e77d7b30b74c601eb280edcac5dcd0c1e11", "2013-06-30T18:43:42+09:00", "JDK 11", ""),
                (4, "0.4.7", "0ee1140dedf827ca3727dde11daa1ead797e6564", "2013-12-24T02:25:05+09:00", "JDK 11", ""),
                (5, "0.4.8", "b6aa56bab1eecf9f47fab5805f3e3d00550295be", "2014-12-01T23:16:01+09:00", "JDK 11", "Target 1.5 adattato temporaneamente a 1.7 in build"),
                (6, "0.4.10", "aca59a868e3c8faef3f4eb864d03195e9060b253", "2020-02-23T00:36:44+09:00", "JDK 11", "Target 1.5 adattato temporaneamente a 1.7 in build"),
                (7, "0.4.12", "a2b0529ca23d162042ee9b5d73300ff3b4e1223e", "2020-08-16T20:25:30+09:00", "JDK 11", "Target 1.5 adattato temporaneamente a 1.7 in build"),
                (8, "0.4.16", "b97f8fba767a5a0b5378bdd9cb3c81f39b295b00", "2022-01-02T22:04:06+09:00", "JDK 17", ""),
                (9, "0.4.18", "3116eb424f89946949ca54fb46633c83906b0e32", "2022-10-23T22:10:59+09:00", "JDK 17", ""),
                (10, "0.4.21", "c9d99613878bbbf1f4d9369585b4cb5352c3b474", "2025-10-01T02:13:09+09:00", "JDK 17", ""),
            ],
        ),
        (
            "commons-io",
            "Apache Commons IO",
            "commons-io",
            "https://github.com/apache/commons-io.git",
            [
                (1, "rel/commons-io-2.15.0", "6bb8020d40f1a4b947ff26949843def5d60292d0", "2023-10-21T14:50:14-04:00", "", "auto-selected (last releases)"),
                (2, "rel/commons-io-2.15.1", "dc51644d5adbb0c461efb58380ec51fbca10005d", "2023-11-24T10:56:30-05:00", "", "auto-selected (last releases)"),
                (3, "rel/commons-io-2.16.0", "c0d44bcc782372980c9e6881537c801e6d84219f", "2024-03-25T13:06:17+00:00", "", "auto-selected (last releases)"),
                (4, "rel/commons-io-2.16.1", "290d72eda9152d1e11b79d48453908ff3f6b9897", "2024-04-05T00:17:54+00:00", "", "auto-selected (last releases)"),
                (5, "rel/commons-io-2.17.0", "7b5c3ec3ddcedeb764fa79f29e9baefdd3444163", "2024-09-15T15:23:09+00:00", "", "auto-selected (last releases)"),
                (6, "rel/commons-io-2.18.0", "be0b1eaea246aba841510807484a6ddd6ee5fcdb", "2024-11-16T15:09:59+00:00", "", "auto-selected (last releases)"),
                (7, "rel/commons-io-2.19.0", "2186f41bbae123ed355a77137e9be10c0b4c4630", "2025-04-08T22:01:47+00:00", "", "auto-selected (last releases)"),
                (8, "rel/commons-io-2.20.0", "c224bce839494ed651e5eba320b27c73ce8d804e", "2025-07-14T21:25:43+00:00", "", "auto-selected (last releases)"),
                (9, "rel/commons-io-2.21.0", "54073d3b5fdd2985b98a48040ede95eb59c7ee53", "2025-11-04T20:23:47+00:00", "", "auto-selected (last releases)"),
                (10, "rel/commons-io-2.22.0", "c14acc16f73e44a75b2062b17aacb26c4feda746", "2026-04-19T11:39:35+00:00", "", "auto-selected (last releases)"),
            ],
        ),
        (
            "jsoup",
            "jsoup",
            "jsoup",
            "https://github.com/jhy/jsoup.git",
            [
                (1, "jsoup-1.18.3", "7c56eb26c8cc772c5c3d0e052dc076a128173c85", "2024-12-02T09:39:55+11:00", "", "auto-selected (last releases)"),
                (2, "jsoup-1.19.1", "5c4c09a5cbf1271ceeac32452cbc77d0795b81f9", "2025-03-04T15:06:37+11:00", "", "auto-selected (last releases)"),
                (3, "jsoup-1.20.1", "8f0dc293c9c34ef9b7715493a423df88a06bed1d", "2025-04-29T15:37:07+10:00", "", "auto-selected (last releases)"),
                (4, "jsoup-1.21.1", "9a059f4be554afaf791ddeb4a2fb7ebba0d6c9cb", "2025-06-23T14:43:38+10:00", "", "auto-selected (last releases)"),
                (5, "jsoup-1.21.2", "b02837b6c77b94799c055f8fa446fb770bfb49f1", "2025-08-25T09:42:45+10:00", "", "auto-selected (last releases)"),
                (6, "jsoup-1.22.1", "8dd66febe8d5e2221a63f4d1228a2a35df81c148", "2026-01-01T13:40:19+11:00", "", "auto-selected (last releases)"),
                (7, "jsoup-1.22.2", "ac28afe6e5bf96d39fd17c3e0a797a7585e1958c", "2026-04-20T16:24:46+10:00", "", "auto-selected (last releases)"),
                (8, "jsoup-1.23.1", "bb077a8b0da1203cf11d5139967f0d52fe8f5a59", "2026-07-30T13:33:11+10:00", "", "auto-selected (last releases)"),
                (9, "jsoup-1.23.2", "fbc7775c462f5b023d8db54c9a73d7ec17d53300", "2026-08-26T10:11:17+10:00", "", "auto-selected (last releases)"),
                (10, "jsoup-1.24.1", "5e3c2843106967cba8ac1b12e6f821518fb2f5d2", "2026-11-03T14:21:59+11:00", "", "auto-selected (last releases)"),
            ],
        ),
    ]

    catalog: List[RepoSpec] = []
    for repo_key, display_name, folder_name, clone_url, rel_rows in raw_data:
        releases = [
            ReleaseSpec(
                repo_key=repo_key,
                order=order,
                tag=tag,
                commit_hash=commit_hash,
                commit_date=commit_date,
                jdk=jdk,
                note=note,
            )
            for order, tag, commit_hash, commit_date, jdk, note in rel_rows
        ]
        releases.sort(key=lambda r: r.order)
        catalog.append(
            RepoSpec(
                repo_key=repo_key,
                display_name=display_name,
                folder_name=folder_name,
                clone_url=clone_url,
                releases=releases,
            )
        )
    return catalog


# ==============================================================================
# FUNZIONI DI SUPPORTO EXCEL / GIT / DESIGNITE
# ==============================================================================
def _parse_releases_df(df: "pd.DataFrame", repo_key: str, cols_lower: Dict[str, str]) -> List[ReleaseSpec]:
    new_rels: List[ReleaseSpec] = []
    for idx, (_, r) in enumerate(df.iterrows(), start=1):
        t = str(r[cols_lower["tag"]]).strip()
        h = str(r[cols_lower["commit_hash"]]).strip()
        if not t or not h or t.lower() == "nan" or h.lower() == "nan":
            continue

        ord_v = idx
        if "ordine" in cols_lower and pd.notna(r[cols_lower["ordine"]]):
            try:
                ord_v = int(r[cols_lower["ordine"]])
            except ValueError:
                ord_v = idx

        c_date = (
            str(r[cols_lower["commit_date"]]).strip()
            if "commit_date" in cols_lower and pd.notna(r[cols_lower["commit_date"]])
            else ""
        )
        jdk_v = (
            str(r[cols_lower["jdk"]]).strip()
            if "jdk" in cols_lower and pd.notna(r[cols_lower["jdk"]])
            else ""
        )
        note_v = (
            str(r[cols_lower["note"]]).strip()
            if "note" in cols_lower and pd.notna(r[cols_lower["note"]])
            else ""
        )
        new_rels.append(
            ReleaseSpec(
                repo_key=repo_key,
                order=ord_v,
                tag=t,
                commit_hash=h,
                commit_date=c_date,
                jdk=jdk_v,
                note=note_v,
            )
        )
    new_rels.sort(key=lambda x: x.order)
    return new_rels


def load_releases_from_excel_dir(releases_dir: Path, catalog: List[RepoSpec]) -> List[RepoSpec]:
    """
    Se `releases_dir` contiene file .xlsx / .xls e pandas/openpyxl è disponibile,
    tenta di leggere le release dai file Excel aggiornando il catalogo.
    In caso contrario mantiene il catalogo predefinito.
    """
    if pd is None or not releases_dir.exists():
        return catalog

    excel_files = sorted(list(releases_dir.glob("*.xlsx")) + list(releases_dir.glob("*.xls")))
    if not excel_files:
        return catalog

    catalog_by_key = {repo.repo_key: repo for repo in catalog}

    for xls in excel_files:
        try:
            df = pd.read_excel(xls)
        except Exception as exc:
            print(f"[AVVISO] Impossibile leggere {xls.name}: {exc}")
            continue

        cols_lower = {str(c).strip().lower(): c for c in df.columns}
        if "tag" not in cols_lower or "commit_hash" not in cols_lower:
            continue

        proj_col = cols_lower.get("project")
        if proj_col is not None:
            proj_values = df[proj_col].dropna().astype(str).str.strip().str.lower().unique().tolist()
            for p_val in proj_values:
                for key, repo_obj in catalog_by_key.items():
                    if key in p_val or p_val in key:
                        sub_df = df[df[proj_col].astype(str).str.strip().str.lower() == p_val]
                        parsed = _parse_releases_df(sub_df, key, cols_lower)
                        if parsed:
                            repo_obj.releases = parsed
        else:
            stem_lower = xls.stem.lower()
            for key, repo_obj in catalog_by_key.items():
                if key in stem_lower or stem_lower in key:
                    parsed = _parse_releases_df(df, key, cols_lower)
                    if parsed:
                        repo_obj.releases = parsed

    return catalog


def run_cmd(cmd: List[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


def sanitize_folder_name(name: str) -> str:
    return "".join(c if c.isalnum() or c in ("-", "_", ".") else "_" for c in name)


def ensure_repo_ready(repo: RepoSpec, repos_dir: Path) -> Path:
    repos_dir.mkdir(parents=True, exist_ok=True)
    repo_path = repos_dir / repo.folder_name
    if not repo_path.exists():
        print(f"  [GIT] Repository non trovata in {repo_path}, clone da {repo.clone_url}...")
        res = run_cmd([GIT_EXE, "clone", repo.clone_url, str(repo_path)])
        if res.returncode != 0:
            raise RuntimeError(f"Errore durante git clone di {repo.repo_key}: {res.stderr}")
    return repo_path


def git_checkout_target(repo_path: Path, target_ref: str, clean_untracked: bool = True) -> None:
    if clean_untracked:
        run_cmd([GIT_EXE, "reset", "--hard"], cwd=repo_path)
        run_cmd([GIT_EXE, "clean", "-fd"], cwd=repo_path)

    res = run_cmd([GIT_EXE, "checkout", "--detach", target_ref], cwd=repo_path)
    if res.returncode != 0:
        run_cmd([GIT_EXE, "fetch", "--all", "--tags"], cwd=repo_path)
        res = run_cmd([GIT_EXE, "checkout", "--detach", target_ref], cwd=repo_path)
        if res.returncode != 0:
            raise RuntimeError(f"Errore git checkout su {target_ref} in {repo_path}: {res.stderr}")


def run_designite(
    input_dir: Path,
    rel_out_dir: Path,
    raw_out_dir: Path,
    java_exe: Path,
    jar_path: Path,
) -> Tuple[bool, str]:
    """
    Esegue DesigniteJava puntando `-o` a `raw_out_dir` (garantita vuota al momento
    del lancio) e salva `pipeline_designite_console.log` nella cartella genitore
    `rel_out_dir`, evitando l'errore 'The specified output folder is not empty'.
    """
    rel_out_dir.mkdir(parents=True, exist_ok=True)

    # Garantisce che raw_out_dir esista e sia completamente vuota prima di invocare DesigniteJava
    if raw_out_dir.exists():
        shutil.rmtree(raw_out_dir)
    raw_out_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(java_exe),
        "-jar",
        str(jar_path),
        "-i",
        str(input_dir),
        "-o",
        str(raw_out_dir),
    ]
    proc = run_cmd(cmd)

    combined_log = (proc.stdout or "") + "\n" + (proc.stderr or "")
    log_file = rel_out_dir / "pipeline_designite_console.log"
    log_file.write_text(combined_log, encoding="utf-8")

    arch_csv = raw_out_dir / "ArchitectureSmells.csv"
    ok = (proc.returncode == 0) and arch_csv.exists()
    return ok, combined_log


def read_architecture_smells(arch_csv: Path) -> List[Dict[str, str]]:
    if not arch_csv.exists():
        return []
    rows: List[Dict[str, str]] = []
    with arch_csv.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cleaned = {
                str(k).strip(): (str(v).strip() if v is not None else "")
                for k, v in row.items()
                if k is not None
            }
            if any(cleaned.values()):
                rows.append(cleaned)
    return rows


def extract_distinct_packages_from_metrics(raw_out_dir: Path) -> Set[str]:
    packages: Set[str] = set()
    type_metrics_csv = raw_out_dir / "TypeMetrics.csv"
    if type_metrics_csv.exists():
        with type_metrics_csv.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                pkg = str(row.get("Package Name") or row.get("Package") or "").strip()
                if pkg:
                    packages.add(pkg)
    return packages


def smell_identity(row: Dict[str, str]) -> Tuple[str, str, str]:
    project = row.get("Project", "").strip()
    package = row.get("Package", "").strip()
    smell = row.get("Smell", "").strip()
    return (project, package, smell)


# ==============================================================================
# CALCOLO METRICHE E CICLO DI VITA (D1 EVOLUZIONE / D2 HOTSPOT)
# ==============================================================================
def compute_lifecycle_and_metrics(
    repo: RepoSpec,
    analyzed_releases: List[Tuple[ReleaseSpec, Path]],
) -> Tuple[List[Dict[str, object]], List[Dict[str, str]]]:
    """
    Calcola:
    1) Riepilogo per release: conteggio smell per tipologia, densità per package,
       smell NEW, PERSISTENT e RESOLVED rispetto alla release precedente.
    2) Dettaglio per singolo smell con stato di ciclo di vita (NEW / PERSISTENT / RESOLVED).
    Note: `analyzed_releases` contiene coppie `(ReleaseSpec, raw_out_dir)`.
    """
    summary_rows: List[Dict[str, object]] = []
    lifecycle_detail_rows: List[Dict[str, str]] = []

    prev_smell_counts: Counter = Counter()
    prev_smell_meta: Dict[Tuple[str, str, str], Dict[str, str]] = {}
    prev_tag: str = ""

    for idx, (rel, raw_out_dir) in enumerate(analyzed_releases):
        arch_rows = read_architecture_smells(raw_out_dir / "ArchitectureSmells.csv")
        packages = extract_distinct_packages_from_metrics(raw_out_dir)
        if not packages:
            packages = {r.get("Package", "").strip() for r in arch_rows if r.get("Package", "").strip()}

        curr_smell_counts: Counter = Counter()
        curr_smell_meta: Dict[Tuple[str, str, str], Dict[str, str]] = {}
        by_type: Counter = Counter()

        for row in arch_rows:
            ident = smell_identity(row)
            curr_smell_counts[ident] += 1
            curr_smell_meta[ident] = row
            smell_type = row.get("Smell", "Unknown").strip() or "Unknown"
            by_type[smell_type] += 1

        all_idents = set(prev_smell_counts.keys()) | set(curr_smell_counts.keys())
        new_count = 0
        persistent_count = 0
        resolved_count = 0

        for ident in sorted(all_idents):
            p_cnt = prev_smell_counts[ident]
            c_cnt = curr_smell_counts[ident]

            if idx == 0:
                persisted = 0
                added = c_cnt
                resolved = 0
            else:
                persisted = min(p_cnt, c_cnt)
                added = max(0, c_cnt - p_cnt)
                resolved = max(0, p_cnt - c_cnt)

            persistent_count += persisted
            new_count += added
            resolved_count += resolved

            meta = curr_smell_meta.get(ident) or prev_smell_meta.get(ident) or {}
            cause = meta.get("Cause of the Smell", "")

            for _ in range(persisted):
                lifecycle_detail_rows.append(
                    {
                        "repo_key": repo.repo_key,
                        "release_order": str(rel.order),
                        "tag": rel.tag,
                        "prev_tag": prev_tag,
                        "status": "PERSISTENT",
                        "Project": ident[0],
                        "Package": ident[1],
                        "Smell": ident[2],
                        "Cause": cause,
                    }
                )
            for _ in range(added):
                lifecycle_detail_rows.append(
                    {
                        "repo_key": repo.repo_key,
                        "release_order": str(rel.order),
                        "tag": rel.tag,
                        "prev_tag": prev_tag,
                        "status": "NEW",
                        "Project": ident[0],
                        "Package": ident[1],
                        "Smell": ident[2],
                        "Cause": cause,
                    }
                )
            for _ in range(resolved):
                lifecycle_detail_rows.append(
                    {
                        "repo_key": repo.repo_key,
                        "release_order": str(rel.order),
                        "tag": rel.tag,
                        "prev_tag": prev_tag,
                        "status": "RESOLVED",
                        "Project": ident[0],
                        "Package": ident[1],
                        "Smell": ident[2],
                        "Cause": cause,
                    }
                )

        total_smells = len(arch_rows)
        num_packages = len(packages)
        density = round(total_smells / num_packages, 4) if num_packages > 0 else 0.0

        summary_row: Dict[str, object] = {
            "repo_key": repo.repo_key,
            "display_name": repo.display_name,
            "release_order": rel.order,
            "tag": rel.tag,
            "commit_hash": rel.commit_hash,
            "commit_date": rel.commit_date,
            "total_architecture_smells": total_smells,
            "distinct_packages": num_packages,
            "smell_density_per_package": density,
            "smells_new": new_count,
            "smells_persistent": persistent_count,
            "smells_resolved": resolved_count,
            "Cyclic Dependency": by_type.get("Cyclic Dependency", 0),
            "Hub-like Dependency": by_type.get("Hub-like Dependency", 0),
            "Unstable Dependency": by_type.get("Unstable Dependency", 0),
            "God Component": by_type.get("God Component", 0),
            "Feature Concentration": by_type.get("Feature Concentration", 0),
            "Ambiguous Interface": by_type.get("Ambiguous Interface", 0),
            "Scattered Functionality": by_type.get("Scattered Functionality", 0),
            "Dense Structure": by_type.get("Dense Structure", 0),
        }
        summary_rows.append(summary_row)

        prev_smell_counts = curr_smell_counts
        prev_smell_meta = curr_smell_meta
        prev_tag = rel.tag

    return summary_rows, lifecycle_detail_rows


def write_dicts_to_csv(csv_path: Path, rows: List[Dict[str, object]]) -> None:
    if not rows:
        return
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# ==============================================================================
# MAIN PIPELINE
# ==============================================================================
def main() -> None:
    if not JAVA_EXE.exists():
        raise FileNotFoundError(f"Eseguibile Java non trovato: {JAVA_EXE}")
    if not DESIGNITE_JAR.exists():
        raise FileNotFoundError(f"DesigniteJava.jar non trovato: {DESIGNITE_JAR}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    catalog = build_default_catalog()
    catalog = load_releases_from_excel_dir(RELEASES_DIR, catalog)

    all_summary_rows: List[Dict[str, object]] = []
    all_lifecycle_rows: List[Dict[str, str]] = []

    for repo in catalog:
        print(f"\n==================================================================")
        print(f"[REPO] {repo.display_name} ({repo.repo_key})")
        print(f"==================================================================")

        try:
            repo_path = ensure_repo_ready(repo, REPOS_DIR)
        except Exception as exc:
            print(f"  [ERRORE] Salto repository {repo.repo_key}: {exc}")
            continue

        releases_to_run = repo.releases
        if MAX_RELEASES_PER_REPO_TEST is not None:
            releases_to_run = releases_to_run[:MAX_RELEASES_PER_REPO_TEST]

        analyzed_releases: List[Tuple[ReleaseSpec, Path]] = []

        for rel in releases_to_run:
            safe_tag = sanitize_folder_name(rel.tag)
            rel_folder = f"{rel.order:02d}_{safe_tag}"
            rel_out_dir = OUTPUT_DIR / repo.repo_key / rel_folder
            raw_out_dir = rel_out_dir / DESIGNITE_RAW_SUBDIR
            arch_csv = raw_out_dir / "ArchitectureSmells.csv"

            if SKIP_IF_ALREADY_ANALYZED and arch_csv.exists():
                print(f"  [SKIP] {rel.tag} già analizzata -> {raw_out_dir}")
                analyzed_releases.append((rel, raw_out_dir))
                continue

            print(f"  [STEP {rel.order:02d}] Checkout {rel.tag} ({rel.commit_hash[:8]})...")
            try:
                target_ref = rel.commit_hash if rel.commit_hash else rel.tag
                git_checkout_target(repo_path, target_ref, clean_untracked=CLEAN_UNTRACKED_BEFORE_CHECKOUT)
            except Exception as exc:
                print(f"    [ERRORE GIT] {exc}")
                continue

            input_dir = repo_path / repo.subpath_in_repo if repo.subpath_in_repo else repo_path
            print(f"  [DESIGNITE] Analisi in corso -> {raw_out_dir}")
            ok, _ = run_designite(input_dir, rel_out_dir, raw_out_dir, JAVA_EXE, DESIGNITE_JAR)
            if ok:
                print(f"    [OK] ArchitectureSmells.csv generato in {raw_out_dir.name}/.")
                analyzed_releases.append((rel, raw_out_dir))
            else:
                print(f"    [ERRORE DESIGNITE] Controlla il log in {rel_out_dir / 'pipeline_designite_console.log'}")

        if analyzed_releases:
            repo_summary, repo_lifecycle = compute_lifecycle_and_metrics(repo, analyzed_releases)
            write_dicts_to_csv(OUTPUT_DIR / repo.repo_key / f"{repo.repo_key}_summary.csv", repo_summary)
            write_dicts_to_csv(OUTPUT_DIR / repo.repo_key / f"{repo.repo_key}_lifecycle.csv", repo_lifecycle)
            all_summary_rows.extend(repo_summary)
            all_lifecycle_rows.extend(repo_lifecycle)

    write_dicts_to_csv(OUTPUT_DIR / "global_architecture_smells_summary.csv", all_summary_rows)
    write_dicts_to_csv(OUTPUT_DIR / "global_architecture_smells_lifecycle.csv", all_lifecycle_rows)
    print(f"\n[COMPLETATO] Risultati salvati in: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()