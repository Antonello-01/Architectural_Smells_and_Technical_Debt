# Riepilogo D4 (Impatto su Modifiche e Bug) e D5 (Priorità di Refactoring)

## 1. Perimetro dell'estrazione Git e allineamento con DesigniteJava
- **Package di produzione estratti da Git (`src/main/java/`):** `486` package distinti lungo `12` repository.
- **Package hotspot di DesigniteJava analizzati:** `209` totali, di cui:
  - **`161` package di produzione** con attività Git mappata su `src/main/java/`.
  - **`48` voci con 0 commit** su `src/main/java/` (package di test o righe aggregate `<All packages>`).

---

## 2. Risposta a D4: I componenti con più problemi architetturali sono più modificati e soggetti a bug?

### A. Confronto tra package di produzione con smell (Hotspot) e senza smell
| Metrica (per singolo package) | Package Hotspot (`n = 161`) — Mediana (Media) | Package senza Smell (`n = 325`) — Mediana (Media) | Significatività ($p$-value) |
| :--- | :---: | :---: | :---: |
| Frequenza commit (`commit_frequency`) | **81.0** (177.9) | **1.0** (9.8) | 3.53e-59 |
| Line churn totale (`total_line_churn`) | **4338.0** (10767.1) | **93.0** (683.3) | 1.84e-52 |
| Commit di bug-fix (`bugfix_commits`) | **11.0** (25.7) | **0.0** (1.3) | 8.08e-60 |

### B. Correlazioni di Spearman dentro gli hotspot
| Coppia di metriche | Spearman tutti gli hotspot (`n = 209`) | Spearman solo produzione (`n = 161`) |
| :--- | :---: | :---: |
| Smell attivi cumulati vs Frequenza commit | 0.368 (p=4.03e-08) | **0.437** (p=6.74e-09) |
| Smell attivi cumulati vs Line churn totale | 0.389 (p=5.82e-09) | **0.471** (p=2.94e-10) |
| Smell attivi cumulati vs Commit bug-fix | 0.379 (p=1.46e-08) | **0.460** (p=8.42e-10) |
| Smell persistenti (`persistent_count`) vs Frequenza commit | 0.372 (p=2.85e-08) | **0.447** (p=2.69e-09) |
| Smell persistenti (`persistent_count`) vs Line churn totale | 0.392 (p=4.31e-09) | **0.480** (p=1.17e-10) |
| Smell persistenti (`persistent_count`) vs Commit bug-fix | 0.382 (p=1.11e-08) | **0.467** (p=4.15e-10) |
| Smell attivi ultima release vs Frequenza commit | 0.345 (p=3.18e-07) | **0.376** (p=8.58e-07) |
| Smell attivi ultima release vs Line churn totale | 0.363 (p=6.67e-08) | **0.405** (p=9.74e-08) |
| Smell attivi ultima release vs Commit bug-fix | 0.357 (p=1.11e-07) | **0.401** (p=1.35e-07) |

- Nei package hotspot di produzione, frequenza di modifica e commit di bug-fix sono allineati ($\rho = 0.931$, $p = 1.87e-71$), con una quota mediana del **13.5%** di commit classificati come bug-fix.

---

## 3. Top 10 Package Hotspot per numero di commit di Bug-fix
| # | Repository | Package | Smell Persistenti | Commit | Line Churn | Commit Bug-fix |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: |
| 1 | `commons-lang` | `org.apache.commons.lang3` | 138 | 1982 | 201254 | **268** |
| 2 | `graphhopper` | `com.graphhopper.routing.util` | 66 | 881 | 59968 | **197** |
| 3 | `graphhopper` | `com.graphhopper.util` | 60 | 831 | 36509 | **181** |
| 4 | `graphhopper` | `com.graphhopper` | 195 | 715 | 20221 | **153** |
| 5 | `gson` | `com.google.gson` | 72 | 672 | 62725 | **151** |
| 6 | `graphhopper` | `com.graphhopper.routing` | 262 | 678 | 44612 | **143** |
| 7 | `graphhopper` | `com.graphhopper.storage` | 53 | 662 | 54855 | **128** |
| 8 | `commons-io` | `org.apache.commons.io` | 98 | 955 | 53958 | **113** |
| 9 | `commons-csv` | `org.apache.commons.csv` | 9 | 969 | 44135 | **107** |
| 10 | `graphhopper` | `com.graphhopper.routing.ch` | 97 | 562 | 36957 | **97** |

---

## 4. Risposta a D5: Backlog di Refactoring Prioritario (Smell Persistenti + Churn + Bug-fix)
| Priorità | Repository | Package | Smell Persistenti (Ultima Rel.) | Commit | Line Churn | Bug-fix | Smell Dominanti -> Azione Consigliata |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| 1 | `commons-lang` | `org.apache.commons.lang3` | 138 (16) | 1982 | 201254 | 268 | Cyclic Dependency (105); God Component (20) -> **Spezzare i cicli con interfacce / Dependency Inversion (DIP); Scomporre il componente in moduli più coesi e snelli** |
| 2 | `graphhopper` | `com.graphhopper` | 195 (25) | 715 | 20221 | 153 | Cyclic Dependency (120); Scattered Functionality (84) -> **Spezzare i cicli con interfacce / Dependency Inversion (DIP); Consolidare le responsabilità funzionali disperse** |
| 3 | `graphhopper` | `com.graphhopper.routing` | 262 (32) | 678 | 44612 | 143 | Scattered Functionality (244); Cyclic Dependency (22) -> **Consolidare le responsabilità funzionali disperse; Spezzare i cicli con interfacce / Dependency Inversion (DIP)** |
| 4 | `commons-io` | `org.apache.commons.io` | 98 (10) | 955 | 53958 | 113 | Cyclic Dependency (70); Scattered Functionality (20) -> **Spezzare i cicli con interfacce / Dependency Inversion (DIP); Consolidare le responsabilità funzionali disperse** |
| 5 | `graphhopper` | `com.graphhopper.routing.util` | 66 (7) | 881 | 59968 | 197 | Scattered Functionality (41); Cyclic Dependency (12) -> **Consolidare le responsabilità funzionali disperse; Spezzare i cicli con interfacce / Dependency Inversion (DIP)** |
| 6 | `gson` | `com.google.gson` | 72 (9) | 672 | 62725 | 151 | Cyclic Dependency (35); Scattered Functionality (20) -> **Spezzare i cicli con interfacce / Dependency Inversion (DIP); Consolidare le responsabilità funzionali disperse** |
| 7 | `graphhopper` | `com.graphhopper.util` | 60 (9) | 831 | 36509 | 181 | Scattered Functionality (29); Cyclic Dependency (10) -> **Consolidare le responsabilità funzionali disperse; Spezzare i cicli con interfacce / Dependency Inversion (DIP)** |
| 8 | `graphhopper` | `com.graphhopper.routing.ch` | 97 (10) | 562 | 36957 | 97 | Scattered Functionality (80); Cyclic Dependency (12) -> **Consolidare le responsabilità funzionali disperse; Spezzare i cicli con interfacce / Dependency Inversion (DIP)** |
| 9 | `jsoup` | `org.jsoup.parser` | 73 (10) | 558 | 30848 | 78 | Scattered Functionality (64); God Component (10) -> **Consolidare le responsabilità funzionali disperse; Scomporre il componente in moduli più coesi e snelli** |
| 10 | `graphhopper` | `com.graphhopper.storage` | 53 (5) | 662 | 54855 | 128 | Scattered Functionality (35); God Component (10) -> **Consolidare le responsabilità funzionali disperse; Scomporre il componente in moduli più coesi e snelli** |

---

## 5. Note metodologiche e cautele (Threats to Validity)
1. **Perimetro produzione vs. test:** escludere i package di test e le righe globali `<All packages>` evita di introdurre zeri spuri nel confronto con i commit di `src/main/java/`.
2. **Proxy per i bug a livello di package:** `bugfix_commits` identifica i commit i cui messaggi contengono parole chiave di correzione (`fix`, `bug`, `issue`, `defect`, `error`, `patch`, `regression`).
3. **Correlazione e bidirezionalità:** la relazione tra smell architetturali e churn può essere bidirezionale.
