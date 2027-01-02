1. Google Gson (serializzazione/deserializzazione JSON)
Pagina: [https://github.com/google/gson](https://github.com/google/gson)
Clone: git clone [https://github.com/google/gson.git](https://github.com/google/gson.git)

2. coobird/thumbnailator (manipolazione e ridimensionamento immagini)
Pagina: [https://github.com/coobird/thumbnailator](https://github.com/coobird/thumbnailator)
Clone: git clone [https://github.com/coobird/thumbnailator.git](https://github.com/coobird/thumbnailator.git)

3. apache/commons-cli (parsing opzioni da riga di comando / CLI)
Pagina: [https://github.com/apache/commons-cli](https://github.com/apache/commons-cli)
Clone: git clone [https://github.com/apache/commons-cli.git](https://github.com/apache/commons-cli.git)

4. graphhopper/graphhopper (mappe e calcolo percorsi / routing)
Pagina: [https://github.com/graphhopper/graphhopper](https://github.com/graphhopper/graphhopper)
Clone: git clone [https://github.com/graphhopper/graphhopper.git](https://github.com/graphhopper/graphhopper.git)

5. apache/commons-lang (utility Java di uso generale)
Pagina: [https://github.com/apache/commons-lang](https://github.com/apache/commons-lang)
Clone: git clone [https://github.com/apache/commons-lang.git](https://github.com/apache/commons-lang.git)

6. apache/commons-validator (validazione dati, formati, email, URL, IBAN e regole di controllo)
Pagina: [https://github.com/apache/commons-validator](https://github.com/apache/commons-validator)
Clone: git clone [https://github.com/apache/commons-validator.git](https://github.com/apache/commons-validator.git)

7. junit-team/junit4 (framework per test unitari e runner di esecuzione test in Java)
Pagina: [https://github.com/junit-team/junit4](https://github.com/junit-team/junit4)
Clone: git clone [https://github.com/junit-team/junit4.git](https://github.com/junit-team/junit4.git)

8. apache/commons-io (utility di I/O, stream, file e gestione percorsi in Java)
Pagina: [https://github.com/apache/commons-io](https://github.com/apache/commons-io)
Clone: git clone [https://github.com/apache/commons-io.git](https://github.com/apache/commons-io.git)

9. apache/commons-compress (compressione, decompressione e gestione formati d'archivio come tar, zip, 7z, gzip)
Pagina: [https://github.com/apache/commons-compress](https://github.com/apache/commons-compress)
Clone: git clone [https://github.com/apache/commons-compress.git](https://github.com/apache/commons-compress.git)

10. jhy/jsoup (parsing HTML, estrazione dati DOM e web scraping in Java)
Pagina: https://github.com/jhy/jsoup
Clone: git clone [https://github.com/jhy/jsoup.git](https://github.com/jhy/jsoup.git)

11. apache/commons-text (manipolazione testo, escape e similarità stringhe)
Pagina: https://github.com/apache/commons-text
Clone: git clone https://github.com/apache/commons-text.git

12. apache/commons-csv (lettura e scrittura di file CSV)
Pagina: https://github.com/apache/commons-csv
Clone: git clone https://github.com/apache/commons-csv.git


-----
Durante il pre-screening abbiamo mantenuto invariato lo script di estrazione per preservare la coerenza e la riproducibilità rispetto alle 12 repository del dataset finale (120 release). In alcune repository candidate — come mybatis-3 e commons-collections — la selezione automatica delle ultime 10 release ha incluso tag appartenenti a linee di sviluppo non allineate (es. il passaggio da 3.5.19 a 3.6.0 e poi a 3.5.20): il calcolo direzionale degli intervalli tra tag ha restituito 0 commit, 0 file Java modificati e 0 churn. Anziché forzare patch sullo script a posteriori, abbiamo documentato questi casi come esclusioni di pre-screening e mantenuto il campione uniforme.
