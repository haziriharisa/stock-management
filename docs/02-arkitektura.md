# Arkitektura dhe modeli i të dhënave

## Shtresat

| Shtresa | Komponenti | Përgjegjësia |
|---|---|---|
| Ndërfaqja | `api/app/static/` (HTML + JS + Chart.js) | Shfaq të dhënat, dërgon kërkesa te API-ja |
| API / logjika | `api/app/main.py`, `api/app/routes/`, `auth.py`, `schemas.py` | Validim, autorizim, rregullat e biznesit (stoku s'bëhet negativ) |
| Përpunimi batch | `spark/` (Spark + scikit-learn) | ETL e CSV-ve, FP-Growth, parashikimi |
| Përpunimi stream | Kafka + `api/app/consumer.py` | Alarmet në kohë reale |
| Të dhënat | PostgreSQL 16 | Ruajtja, integriteti (çelësa, CHECK), indekset |

Arkitektura është **monolit i modularizuar plus dy procese përpunimi**. Nuk përdorim mikroshërbime sepse sistemi ka një bazë dhe një ekip të vogël; ndarja në module e mban kodin të qartë pa koston e shumë shërbimeve.

## Komponentët sipas rrjedhës së të dhënave

| Hapi | Batch (historiku) | Stream (shitje të reja) |
|---|---|---|
| Marrja | Spark lexon `data/*.csv` | `POST /api/shitjet` |
| Validimi | Spark: fusha bosh, data, sasia, çmimi, SKU, dyfishime | Pydantic: tipet dhe kufijtë; SQL: `stoku >= sasia` |
| Përpunimi | Normalizim, deduplikim, agregim, FP-Growth, ML | Konsumatori krahason stokun me pragun |
| Ruajtja | `shitjet`, `refuzimet`, `bashke_blihen`, `parashikimet` | `shitjet`, `produktet.stoku`, `alarmet` |
| Paraqitja | Faqet *Importet* dhe *Parashikimi* | Faqet *Paneli*, *Alarmet*, *Produktet* |

### Rrjedha e një shitjeje

1. Shfletuesi dërgon `POST /api/shitjet` me token JWT dhe listën e artikujve, p.sh. `{"artikujt":[{"produkt_id":1,"sasia":2},{"produkt_id":2,"sasia":3}]}`. API-ja pranon edhe formatin e mëparshëm për shitjen e një produkti.
2. API-ja kontrollon rolin, kërkon të paktën një artikull dhe refuzon përsëritjen e produktit ose sasinë jashtë kufijve 1–1000.
3. Artikujt përpunohen sipas ID-së që transaksionet paralele t’i përditësojnë produktet në të njëjtin rend. Secili `UPDATE` kërkon stok të mjaftueshëm. Nëse kjo dështon, API-ja kthen 409 dhe anulon çdo ndryshim të kësaj fature.
4. Për çdo artikull ruhet një rresht me çmimin në momentin e shitjes dhe të njëjtin numër fature. Të gjithë rreshtat konfirmohen me një `COMMIT`. Paneli numëron faturat me `COUNT(DISTINCT fatura)`. FP-Growth grupon produktet sipas fushës `fatura` gjatë ekzekutimit të radhës.
5. Për çdo produkt API-ja dërgon ngjarjen `{"lloji": "shitje", "produkt_id": …, "stoku": …}` në temën Kafka `levizjet-e-stokut`.
6. Konsumatori lexon stokun aktual në bazë. Kur `stoku <= pragu_min`, hap një alarm nëse mungon. Përndryshe e mbyll alarmin e hapur.

### Furnizimet dhe rekomandimet për porosi

`POST /api/produktet/{produkt_id}/furnizim` rrit stokun dhe shton një rresht në `furnizimet` brenda të njëjtit transaksion. Nëse njëri hap dështon, anulohen të dy. Pas konfirmimit dërgohet ngjarja në Kafka.

`GET /api/furnizimet` pranon filtrat `produkt_id`, `furnitor_id`, `nga`, `deri` dhe `faqja`. Datat kufitare përfshihen. Totali llogaritet për të gjitha rezultatet e filtruara, me 50 hyrje për faqe. Depoisti ka qasje vetëm në regjistrimet e veta. Administratori dhe menaxheri shohin gjithë historikun.

Spark ruan parashikimin për 28 ditë dhe klasën ABC. Kur hapet faqja *Parashikimi*, API-ja llogarit `max(0, ceil(sasia_28 + pragu_min − stoku))` nga vlerat aktuale. P.sh. me kërkesë 30, prag 5 dhe stok 0 duhen porositur 35 njësi. Pas një furnizimi me 20 njësi, porosia bie në 15 pa ritrajnuar modelin.

### Stoku aktual dhe eksporti

Paneli llogarit vlerën si `SUM(stoku * cmimi)` me çmimet aktuale. Numri i produkteve pa stok del nga kushti `stoku = 0`. Grafiku përfshin edhe kategoritë pa produkte me vlerë zero. Këto të dhëna lexohen nga baza sa herë hapet paneli.

Me `?eksporto=true`, rrugët `GET /api/produktet`, `GET /api/furnizimet` dhe `GET /api/shitjet` kthejnë CSV në UTF-8. Zbatohen të njëjtët filtra dhe të drejta si në ndërfaqe. Për çdo faturë në eksport ka një rresht për secilin artikull.

### Rrjedha e ETL-së (`spark/etl.py`)

1. **Extract:** CSV lexohet si tekst (çdo kolonë `string`), që asnjë gabim të mos humbasë.
2. **Transform:** heqja e hapësirave, SKU me shkronja të mëdha, dy formate datash, presja dhjetore → pikë; çdo rresht merr një `arsyeja` refuzimi ose `NULL`.
3. **Deduplikim:** për çdo `transaksioni` mbahet vetëm rreshti i parë i vlefshëm.
4. **Load:** në një transaksion: `COPY` në tabelë të përkohshme, pastaj `INSERT … ON CONFLICT DO NOTHING`. Ri-ekzekutimi nuk krijon dyfishime.

## Modeli i të dhënave

```
kategorite (id PK, emri UNIQUE)
     │ 1
     │ N
produktet (id PK, sku UNIQUE, emri, kategoria_id FK, cmimi>0, stoku>=0, pragu_min>=0)
     │ 1                    │ 1                │ 1               │ 1
     │ N                    │ N                │ 0..1            │ N
shitjet                  alarmet           parashikimet     bashke_blihen
(id PK, transaksioni     (id PK,           (produkt_id      (produkti_a FK,
 UNIQUE, fatura,          produkt_id FK,    PK FK, sasia_28,  produkti_b FK,
 produkt_id FK,           stoku, hapur,     klasa_abc,        besueshmeria, lift)
 sasia>0, cmimi>0, data,  mbyllur)          krijuar)
 burimi, perdoruesi_id FK)
     │ N
     │ 1
perdoruesit (id PK, username UNIQUE, password_hash, roli IN ('admin','menaxher','punonjes','depoist'))

produktet (1) ─── (N) furnizimet (N) ─── (1) perdoruesit
                      (id PK, produkt_id FK, sasia>0, data, perdoruesi_id FK, furnitor_id FK opsional)
furnitoret (0..1) ─── (N) furnizimet
(id PK, emri, email UNIQUE, telefoni, adresa)

refuzimet (rreshtat e refuzuar nga ETL)   ekzekutimet (rezultatet e çdo ekzekutimi të Spark-ut, JSONB)
```

**Normalizimi (3NF):** emri i kategorisë ruhet vetëm te `kategorite`; shitja ruan `produkt_id`, jo emrin e produktit. Çmimi ruhet edhe te shitja me qëllim: është çmimi *në momentin e shitjes* dhe nuk duhet të ndryshojë kur ndryshon çmimi i produktit.

**Kufizimet e integritetit:** `CHECK (stoku >= 0)`, `CHECK (sasia > 0)`, `CHECK (sku ~ '^[A-Z]{3}-[0-9]{3}$')`, `UNIQUE (transaksioni)`, indeks unik i pjesshëm që lejon vetëm një alarm të hapur për produkt.

**Burimi i të dhënave:** sintetike, nga `spark/gjenero.py` (seed 42, 365 ditë, ~59 000 rreshta, ~2% të prishura me qëllim). Skedari i vogël `data/shembull_i_vogel.csv` (7 rreshta) shërben për demonstrim.

## Arsyetimi i teknologjive

| Vendimi | Pse | Alternativa e refuzuar |
|---|---|---|
| PostgreSQL | Transaksione, çelësa të huaj, `CHECK`, indekse | MongoDB: s'ka integritet relacional |
| SQL i shkruar me dorë (psycopg) | Çdo pyetje shihet dhe shpjegohet; parametrat `%s` ndalojnë SQL Injection | ORM: fsheh SQL-in |
| Spark për ETL | Përpunim i paralelizuar; i njëjti kod funksionon me miliona rreshta | pandas: vetëm në memorien e një kompjuteri |
| Kafka për ngjarjet | API nuk pret për llogaritjen e alarmeve; konsumatorë të rinj shtohen pa ndryshuar API-në | Thirrje direkte: lidh fort API-në me alarmet |
| Regresion linear | I thjeshtë, i shpjegueshëm (koeficientët), krahasohet me metodë bazë | Rrjete neurale: të tepërta për 24 produkte |
| HTML + JS pa framework | S'ka nevojë për Node.js dhe build | React: më shumë kod dhe vegla |

## Kufizimet dhe shkallëzimi

- **API** nuk mban gjendje (stateless; tokeni JWT mban përdoruesin), prandaj shkallëzohet horizontalisht: Kubernetes ka 2–5 replika me `HorizontalPodAutoscaler`.
- **Cache** ruan statistikat e shitjeve për 60 sekonda në secilën replikë. Një shitje ose ndryshim produkti e pastron cache-in e asaj replike. Replikat e tjera mund të tregojnë vlerat e mëparshme deri në skadim. Numri i alarmeve lexohet drejtpërdrejt nga baza dhe paneli i hapur e rifreskon çdo 5 sekonda përmes `GET /api/alarmet/numri`.
- **PostgreSQL** është një nyje: pengesa kryesore. Hapi tjetër: replika vetëm për lexim për panelin.
- **Kafka** ka një nyje dhe një particion; për më shumë ngarkesë shtohen particione dhe konsumatorë në të njëjtin grup.
- **Spark** punon në modalitet `local[*]` (një makinë); i njëjti kod mund të dërgohet në një cluster Spark.
- Kafka mund të humbë një ngjarje. Konsumatori kontrollon stokun në nisje dhe çdo 30 sekonda. Ky kontroll korrigjon gjendjen aktuale të alarmeve. Një ulje dhe rikthim i stokut mes dy kontrolleve mund të kalojë pa alarm nëse humbin të dyja ngjarjet.
