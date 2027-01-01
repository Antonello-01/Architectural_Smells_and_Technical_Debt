# Analisi Empirica dell'Evoluzione degli Architecture Smells, del Debito Tecnico e dell'Impatto sulle Modifiche nelle Release Software

> **Studio Longitudinale su 120 Release di 12 Repository Java Open-Source**  
> *Corso di Evoluzione e Qualità del Software — Università degli Studi del Sannio, Benevento*  
> **Autori:** Antonello Maddalena, Antonella Capone, Gianluca Fasano

---

## 📌 Panoramica del Progetto

Questo repository ospita la suite di analisi, i dataset e la documentazione dello studio empirico sull'evoluzione della qualità architetturale e del debito tecnico nel software Java. 

La ricerca esamina **120 release** appartenenti a **12 progetti Java open-source consolidati**, tracciando il comportamento nel tempo degli **Architecture Smells** (difetti strutturali a livello di package e moduli) in relazione al **debito tecnico locale** (modello SQALE di SonarQube) e all'**impatto manutentivo reale** estratto dallo storico dei commit Git.

### Scopo della Ricerca
Mentre l'analisi statica industriale si concentra tradizionalmente su metriche locali a livello di singola classe o metodo, questo studio dimostra che la salute di un sistema software dipende fortemente dalle dinamiche di accoppiamento e modularità. Attraverso l'integrazione di **DesigniteJava**, **SonarQube** e il **mining dei log di Git**, la ricerca misura l'inerzia strutturale dei componenti e fornisce un criterio quantitativo per prioritizzare gli interventi di refactoring.

---

## 🔑 Risultati Chiave dello Studio

1. **Drammatica Inerzia Strutturale:** Nel passaggio tra le release si registrano **4.718 occorrenze PERSISTENT** e **740 introduzioni NEW**, a fronte di sole **114 risoluzioni (RESOLVED)**. Meno del 2,5% degli smell architetturali viene rimosso durante l'evoluzione del codice.
2. **Disaccoppiamento tra SonarQube e DesigniteJava:** La correlazione tra gli Architecture Smells totali e le ore di debito SQALE di SonarQube è praticamente nulla a livello lineare ($r = 0{,}09$) e solo moderata per rango ($\rho = 0{,}40$). Ridurre il debito di codice locale non garantisce il risanamento dell'architettura.
3. **I Package Hotspot sono Attrattori di Instabilità:** I package affetti da smell architetturali registrano un'attività manutentiva enormemente superiore rispetto ai package puliti: **81,0 commit mediani** (vs 1,0), **4.338,0 righe modificate mediane** (vs 93,0) e **11,0 commit di bug-fix mediani** (vs 0,0).
4. **Forte Correlazione tra Modifiche e Bug:** All'interno dei package hotspot, la frequenza di modifica totale e il numero di commit dedicati alla correzione di bug mostrano una correlazione di Spearman quasi perfetta ($\rho = 0{,}931$).

---

## 🔬 Domande di Ricerca e Risultati Empirici

### D1 (Evoluzione) — Come evolvono gli architecture smells nel tempo reale?
* **Conteggio Assoluto:** La media degli smell nei repository cresce da **40,92 (r01)** a **52,17 (r10)**. La regressione OLS sulle date effettive dei commit evidenzia un accumulo annuo positivo e statisticamente significativo ($p < 0{,}05$) in **8 progetti su 12** (guidati da *graphhopper* con +9,83 smell/anno e *jsoup* con +6,87 smell/anno).
* **Densità ($Smells / KLOC$):** A causa della rapida espansione delle righe di codice ($NCLOC$), la densità rimane stabile in 8 progetti, diminuisce in 3 (*junit4*, *gson*, *commons-codec*) e cresce solo in *thumbnailator* (+0,10/anno).

### D2 (Hotspot) — Quali repository e componenti accumulano maggiori criticità?
* In valore assoluto, *graphhopper* guida con una media di **195,5 smell/release**.
* Normalizzando per dimensione ($KLOC = NCLOC / 1000$), *junit4* presenta la **densità più elevata** in assoluto (**11,81 smell/KLOC**).
* I progetti dell'ecosistema **Apache Commons** mostrano una densità media significativamente inferiore rispetto ai progetti indipendenti non-Apache ($U = 0, p = 0{,}0025$).

### D3 (Correlazione) — Qual è la relazione tra Architecture Smells e Debito di Codice?
* Gli Architecture Smells correlano fortemente con la dimensione del codice ($NCLOC$, $r = 0{,}74, \rho = 0{,}72$) e con la complessità ciclomatica ($r = 0{,}70, \rho = 0{,}70$).
* Tipologie specifiche come *Cyclic Dependency* e *God Component* mostrano una fortissima associazione di rango sia con i KLOC ($\rho = 0{,}82$ e $\rho = 0{,}85$) sia con i bug rilevati da SonarQube ($\rho = 0{,}75$ e $\rho = 0{,}73$).

### D4 (Impatto) — I package hotspot subiscono più modifiche e bug-fix?
L'analisi condotta su **486 package di produzione** suddivisi tra 161 hotspot e 325 puliti conferma tramite il test non parametrico di Mann-Whitney U differenze sistematiche:

| Metrica Git (Mediane) | Package Puliti ($n=325$) | Package Hotspot ($n=161$) | Mann-Whitney U ($p$-value) |
| :--- | :--- | :--- | :--- |
| **Frequenza di Commit** | 1,0 commit | 81,0 commit | $p = 3{,}53 \times 10^{-59}$ |
| **Line Churn (Righe)** | 93,0 righe | 4.338,0 righe | $p = 1{,}84 \times 10^{-52}$ |
| **Commit di Bug-Fix** | 0,0 bug-fix | 11,0 bug-fix | $p = 8{,}08 \times 10^{-60}$ |

### D5 (Azione) — Quali interventi di refactoring offrono il maggior ROI?
Integrando la persistenza degli smell con la frequenza di commit e i bug-fix tramite **ranghi percentili**, lo studio formalizza lo **Score di Priorità di Refactoring**:

$$\text{Score} = \text{Percentile}(\text{Persistenza}) + \text{Percentile}(\text{Commit}) + \text{Percentile}(\text{Bug-Fix})$$

---

## 📊 Dataset dei 12 Repository (120 Release)

La tabella seguente riassume i dati medi integrati lungo le 10 release ($r01 \rightarrow r10$) analizzate per ciascun progetto:

| Repository | Ecosistema | NCLOC Medio | Ore SQALE | Bug Medi | Smell r01 → r10 | Smell Medi | Densità (Smell/KLOC) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **graphhopper** | Non-Apache | 56.763 | 8,12 h | 27,4 | 174 → 217 | 195,5 | 3,44 |
| **junit4** | Non-Apache | 8.274 | 8,57 h | 8,6 | 80 → 119 | 95,4 | 11,81 |
| **commons-compress** | Apache | 44.805 | 14,22 h | 338,0 | 63 → 70 | 61,6 | 1,37 |
| **jsoup** | Non-Apache | 17.820 | 10,88 h | 6,1 | 55 → 69 | 58,5 | 3,28 |
| **gson** | Non-Apache | 10.357 | 3,23 h | 8,3 | 33 → 49 | 42,0 | 4,15 |
| **commons-lang** | Apache | 32.710 | 46,21 h | 42,0 | 33 → 37 | 34,5 | 1,05 |
| **commons-io** | Apache | 19.397 | 10,83 h | 37,0 | 23 → 27 | 24,7 | 1,27 |
| **thumbnailator** | Non-Apache | 4.813 | 1,60 h | 6,7 | 13 → 20 | 15,5 | 3,23 |
| **commons-text** | Apache | 10.775 | 2,67 h | 2,0 | 8 → 9 | 8,4 | 0,78 |
| **commons-codec** | Apache | 10.572 | 7,53 h | 3,5 | 6 → 5 | 5,9 | 0,56 |
| **commons-cli** | Apache | 2.807 | 3,72 h | 0,0 | 2 → 2 | 2,0 | 0,72 |
| **commons-csv** | Apache | 2.552 | 2,17 h | 3,5 | 1 → 2 | 1,8 | 0,70 |

---

## 🎯 Top 8 Backlog di Refactoring Prioritario

La prioritizzazione basata su **Persistenza + Churn + Bug-Fix** individua i seguenti target principali di ristrutturazione architetturale:

1. **`org.apache.commons.lang3` (`commons-lang`) — Priorità #1**
   * *Metriche:* 138 smell persistenti, 1.982 commit, 268 bug-fix.
   * *Smell Dominanti:* Cyclic Dependency (105), God Component (20).
   * *Azione Consigliata:* Inversione delle dipendenze (DIP) tramite interfacce; suddivisione del modulo.
2. **`com.graphhopper` (`graphhopper`)**
   * *Metriche:* 195 smell persistenti, 715 commit, 153 bug-fix.
   * *Smell Dominanti:* Cyclic Dependency (120), Scattered Functionality (84).
   * *Azione Consigliata:* Applicare DIP e definire confini modulari netti.
3. **`com.graphhopper.routing` (`graphhopper`)**
   * *Metriche:* 262 smell persistenti, 678 commit, 143 bug-fix.
   * *Smell Dominanti:* Scattered Functionality (244), Cyclic Dependency (22).
   * *Azione Consigliata:* Consolidare le responsabilità di routing disperse.
4. **`org.apache.commons.io` (`commons-io`)**
   * *Azione Consigliata:* Disaccoppiare il core dai sottopackage.
5. **`com.graphhopper.routing.util` (`graphhopper`)**
   * *Azione Consigliata:* Scomporre le utility trasversali.
6. **`com.google.gson` (`gson`)**
   * *Azione Consigliata:* Separare l'API pubblica dagli adapter interni.
7. **`com.graphhopper.util` (`graphhopper`)**
   * *Azione Consigliata:* Raggruppare le utility per dominio funzionale.
8. **`com.graphhopper.routing.ch` (`graphhopper`)**
   * *Azione Consigliata:* Isolare la logica delle Contraction Hierarchies.
