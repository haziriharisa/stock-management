# Arkitektura dhe modeli i të dhënave

## Shtresat

| Shtresa | Komponenti | Përgjegjësia |
|---|---|---|
| Ndërfaqja | `api/app/static/` (HTML + JS + Chart.js) | Shfaq të dhënat, dërgon kërkesa te API-ja |
| API / logjika | `api/app/main.py`, `auth.py`, `schemas.py` | Validim, autorizim, rregullat e biznesit (stoku s'bëhet negativ) |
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

1. Shfletuesi dërgon `POST /api/shitjet {produkt_id, sasia}` me token JWT.
2. API kontrollon tokenin dhe validon trupin (Pydantic).
3. Një `UPDATE produktet SET stoku = stoku - x WHERE id = ? AND stoku >= x`. Nëse s'ka stok, kthen 409.
4. Shitja ruhet në `shitjet`, transaksioni bën `COMMIT`.
5. API dërgon ngjarjen `{"lloji": "shitje", "produkt_id": …, "stoku": …}` në temën Kafka `levizjet-e-stokut`.
6. Konsumatori e lexon; nëse `stoku <= pragu_min`, shton një rresht në `alarmet`.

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
 produkt_id FK,           stoku, hapur,     rekomandimi,      besueshmeria, lift)
 sasia>0, cmimi>0, data,  mbyllur)          klasa_abc)
 burimi, perdoruesi_id FK)
     │ N
     │ 1
perdoruesit (id PK, username UNIQUE, password_hash, roli IN ('admin','menaxher','punonjes','depoist'))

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
- **Cache** e panelit është në memorien e secilës replikë (60 sekonda). Me shumë replika secila ka cache-in e vet; zgjidhja do të ishte Redis.
- **PostgreSQL** është një nyje: pengesa kryesore. Hapi tjetër: replika vetëm për lexim për panelin.
- **Kafka** ka një nyje dhe një particion; për më shumë ngarkesë shtohen particione dhe konsumatorë në të njëjtin grup.
- **Spark** punon në modalitet `local[*]` (një makinë); i njëjti kod mund të dërgohet në një cluster Spark.
- Ngjarjet e Kafka-s mund të humbin nëse Kafka bie pikërisht gjatë shitjes; konsumatori e kompenson duke kontrolluar gjithë stokun sa herë niset.
