# Fase 5 — Riepilogo Integrato, Spiegazione e Conclusioni

## 1. Perimetro dell'analisi e significato delle metriche
- **Dataset analizzato:** `100` release complessive (`10` repository Java x 10 release storiche).
- **Normalizzazione per KLOC (`ncloc / 1000`):** rapporta metriche e smell ogni **1.000 righe di codice non commentato**, permettendo un confronto equo tra progetti grandi e progetti compatti.
- **Pearson vs. Spearman:** Pearson misura la correlazione **lineare** sui valori reali; Spearman misura la correlazione **per rango** (piu robusta in presenza di valori estremi o distribuzioni sbilanciate).

## 2. Cosa emerge dalle correlazioni (SonarQube vs. DesigniteJava)
- **Taglia vs. smell architetturali:** `total_architecture_smells` correla positivamente con `ncloc` (Pearson = 0.72, Spearman = 0.64): progetti piu grandi tendono ad avere piu smell in valore assoluto.
- **Smell architetturali vs. debito tecnico (`sqale_hours`) e `bugs`:** sul totale degli smell la correlazione con `sqale_hours` e debole (Pearson = 0.00, Spearman = 0.22) e moderata/bassa con `bugs` (Pearson = 0.09, Spearman = 0.44). Questo conferma che **SonarQube** (qualita del codice e debito tecnico) e **DesigniteJava** (struttura e dipendenze architetturali) forniscono **prospettive complementari** e non ridondanti.
- **Dipendenze cicliche (`Cyclic Dependency`):** correlazione marcata con la dimensione `ncloc` (Spearman = 0.82) e positiva con i `bugs` (Pearson = 0.57, Spearman = 0.69), indicando che i cicli tra package si associano a maggiore complessita e fragilita.

## 3. Confronto integrato tra le 10 repository
- **Volume assoluto piu alto di smell architetturali:** `graphhopper` (media `195.5` smell su `56763` NCLOC).
- **Densita piu alta per KLOC:** `junit4` (`11.81` smell/KLOC), a dimostrazione che un progetto piu compatto puo avere una densita strutturale elevata.
- **Debito tecnico medio (`sqale_hours`) piu elevato:** `commons-lang` (`46.21` ore medie), pur con una densita architetturale contenuta (`1.05` smell/KLOC).

| Repository | NCLOC medio | Ore SQALE medie | Bug totali | Arch. Smells (r1 -> r10) | Arch. Smells media | Arch. Smells / KLOC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `graphhopper` | 56763.1 | 8.12 | 274 | 174 -> 217 | 195.5 | 3.44 |
| `junit4` | 8273.7 | 8.57 | 86 | 80 -> 119 | 95.4 | 11.81 |
| `commons-compress` | 44804.6 | 14.22 | 3380 | 63 -> 70 | 61.6 | 1.37 |
| `jsoup` | 17820.2 | 10.88 | 61 | 55 -> 69 | 58.5 | 3.28 |
| `gson` | 10356.7 | 3.23 | 83 | 33 -> 49 | 42.0 | 4.15 |
| `commons-lang` | 32710.5 | 46.21 | 420 | 33 -> 37 | 34.5 | 1.05 |
| `commons-io` | 19397.4 | 10.83 | 370 | 23 -> 27 | 24.7 | 1.27 |
| `thumbnailator` | 4812.6 | 1.60 | 67 | 13 -> 20 | 15.5 | 3.23 |
| `commons-codec` | 10571.5 | 7.53 | 35 | 6 -> 5 | 5.9 | 0.56 |
| `commons-cli` | 2806.7 | 3.72 | 0 | 2 -> 2 | 2.0 | 0.72 |

## 4. Evoluzione storica sulle release e caso di studio `google/gson`
- **Andamento lungo le 10 release:** nella maggior parte delle repository la crescita del codice (`ncloc`) si accompagna a un aumento graduale degli smell architetturali, con prevalenza di smell **persistenti** rispetto a quelli **risolti**.
- **Focus su `gson`:** passa da `7746` a `14655` righe di codice non commentato (`NCLOC`) e da `33` a `49` *architecture smells* (media `42.0`, densita `4.15` smell/KLOC, ore SQALE medie `3.23`, bug cumulati `83`). Gli smell introdotti tendono a stratificarsi nel tempo senza essere riassorbiti completamente.

## 5. Persistenza e package hotspot (priorita di refactoring)
Incrociando il ciclo di vita (`NEW`, `PERSISTENT`, `RESOLVED`) e gli hotspot di package, emergono i moduli che accumulano piu criticita persistenti lungo le release:
  - `graphhopper` -> `com.graphhopper.routing` (PERSISTENT: 262, NEW: 34, RESOLVED: 2)
  - `graphhopper` -> `com.graphhopper` (PERSISTENT: 195, NEW: 29, RESOLVED: 4)
  - `commons-lang` -> `org.apache.commons.lang3` (PERSISTENT: 138, NEW: 16, RESOLVED: 0)
  - `graphhopper` -> `com.graphhopper.reader.osm` (PERSISTENT: 113, NEW: 19, RESOLVED: 4)
  - `commons-io` -> `org.apache.commons.io` (PERSISTENT: 98, NEW: 12, RESOLVED: 2)

## 6. Conclusioni finali in sintesi
1. **Strumenti complementari:** unire SonarQube e DesigniteJava evita punti ciechi perche il debito tecnico a livello di codice non coincide automaticamente con gli smell architetturali.
2. **Importanza della normalizzazione per KLOC:** guardare solo i numeri assoluti penalizza i progetti grandi e nasconde l'alta densita strutturale di progetti piu piccoli.
3. **Persistenza nel tempo:** gli smell architetturali tendono a rimanere nelle release successive piu spesso di quanto vengano risolti, come confermato dall'evoluzione di `gson` e dei principali hotspot.
4. **Interventi mirati:** i package con alta persistenza rappresentano il punto di partenza piu efficace per pianificare attivita di refactoring.
