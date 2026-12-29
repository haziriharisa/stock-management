# StockFlow: sistem për menaxhimin e stokut

Projekt për lëndën *Sistemet e procesimit të të dhënave Dizajnuese*. Menaxhon produktet, stokun dhe shitjet e një dyqani. Historikun e shitjeve e pastron me **Apache Spark**, ngjarjet e reja i përpunon me **Kafka** dhe me **Machine Learning** parashikon sa duhet porositur.

## Nisja

Duhet vetëm [Docker Desktop](https://www.docker.com/products/docker-desktop/) (me së paku 4 GB memorie) dhe Python 3.

```bash
python3 scripts/setup_env.py     # krijon .env me fjalëkalime të rastësishme
docker compose up -d --build     # nis gjithçka
docker compose logs -f spark     # prit "Përpunimi përfundoi." (rreth 1 minutë), pastaj Ctrl+C
```

Nëse ke një instalim të mëparshëm, ruaj skedarin `.env` dhe volumin e PostgreSQL. Nis sërish shërbimet me `docker compose up -d --build`. API-ja përditëson skemën në nisje. Hyrjet e regjistruara më herët ruhen me fushën e furnitorit bosh. Kur krijohet tabela e furnitorëve shtohen pesë shembuj me kontakte sintetike.

Porta përcaktohet nga `WEB_PORT` në `.env`. Si parazgjedhje, faqja hapet në <http://localhost:8080> dhe dokumentacioni në <http://localhost:8080/docs>. Nëse porta 8080 është e zënë, cakto `WEB_PORT=8081`, ekzekuto `docker compose up -d` dhe hap <http://localhost:8081>.

| Përdoruesi | Roli | Çfarë mund të bëjë |
|---|---|---|
| `admin` | Administrator | Gjithçka, plus krijimi dhe fshirja e përdoruesve |
| `menaxher` | Menaxher | Produktet, furnizimi, shitjet, paneli, parashikimi, importet |
| `punonjes` | Punonjës | Sheh produktet dhe alarmet, regjistron shitje, sheh vetëm shitjet e veta |
| `depoist` | Depoist | Sheh produktet dhe alarmet, furnizon stokun; nuk shet dhe nuk sheh analizat |

Fjalëkalimet janë në skedarin `.env` (`DEMO_PASSWORD_ADMIN`, `DEMO_PASSWORD_MENAXHER`, `DEMO_PASSWORD_PUNONJES`, `DEMO_PASSWORD_DEPOIST`).

| Veprimi | admin | menaxher | punonjes | depoist |
|---|---|---|---|---|
| Sheh produktet dhe alarmet | ✔ | ✔ | ✔ | ✔ |
| Shton, ndryshon, fshin produkte | ✔ | ✔ | | |
| Menaxhon furnitorët | ✔ | ✔ | | |
| Furnizon stokun | ✔ | ✔ | | ✔ |
| Historiku i furnizimeve | të gjitha | të gjitha | | vetëm të vetat |
| Regjistron shitje | ✔ | ✔ | ✔ | |
| Paneli, parashikimi, importet | ✔ | ✔ | | |
| Menaxhon përdoruesit | ✔ | | | |

## Si funksionon

```
                     ┌──────────── Shfletuesi (HTML + JS) ────────────┐
                     │                                                 │
                     ▼                                                 │
 data/*.csv ──► Spark (batch) ──►  PostgreSQL  ◄── API (FastAPI) ◄─────┘
               ETL + FP-Growth       ▲    ▲          │
               + ML (sklearn)        │    │          │ shitje / furnizim
                                     │    │          ▼
                                     │    └──── Konsumatori ◄── Kafka
                                     │         (hap/mbyll alarmet)
```

1. **Batch (Spark):** lexon CSV-të nga `data/`, i pastron (validim, normalizim, deduplikim) dhe i ngarkon në bazë. Pastaj gjen produktet që blihen bashkë (FP-Growth) dhe trajnon modelin e parashikimit.
2. **Stream (Kafka):** çdo shitje ose furnizim dërgon një ngjarje. Konsumatori hap alarm kur stoku është në pragun minimal ose më poshtë. E mbyll kur stoku e kalon pragun. Ai rikontrollon edhe gjithë stokun çdo 30 sekonda.
3. **API dhe ndërfaqja** llogarisin porosinë nga parashikimi 28-ditor, pragu minimal dhe stoku aktual. Pas shitjes ose furnizimit, rihap *Parashikimi* për të parë sasinë e re. Paneli rifreskon numrin e alarmeve çdo 5 sekonda.

## Përdorimi

- **Paneli** paraqet numrin e produkteve, njësitë, vlerën e stokut në euro, produktet pa stok dhe sasinë sipas kategorive. Filtrat e periudhës dhe kategorisë zbatohen vetëm te seksioni i shitjeve.
- **Furnitorët** mund të kërkohen, shtohen, ndryshohen dhe fshihen nga menaxheri e administratori. Furnitorët me hyrje të regjistruara mbrohen nga fshirja.
- **Furnizimet** regjistrohen nga *Produktet → Furnizo* ose *Furnizimet → Furnizim i ri*. Furnitori është opsional. Depoisti mund të zgjedhë furnitorin me emër dhe sheh vetëm furnizimet e veta.
- **Shitjet** regjistrohen nga *Produktet → Shit* ose *Shitjet → Shitje e re*. Zgjidh produktin dhe sasinë, pastaj *Shto produkt* për artikullin tjetër. Me *Ruaj* regjistrohet një faturë e përbashkët. Nëse mungon stoku për një artikull, anulohet e gjithë fatura.
- **Eksporto CSV** shkarkon produktet sipas kërkimit, furnizimet sipas filtrave të zbatuar ose të gjitha shitjet që lejon roli. Eksporti përfshin edhe faqet e tjera. Artikujt e së njëjtës faturë kanë të njëjtin numër dhe nga një rresht në CSV.

Për të përfshirë faturat e reja në analizën *Blihen bashkë*, ekzekuto `docker compose run --rm spark`. FP-Growth shfaq vetëm lidhjet që kalojnë pragjet statistikore.

## Struktura

```
api/app/main.py            nisja e aplikacionit, trajtimi i gabimeve dhe regjistrimi i rrugëve
api/app/routes/            produktet, furnizimet, furnitorët, shitjet, raportet, përdoruesit
api/app/eksporti.py         raportet CSV në UTF-8
api/app/auth.py            fjalëkalimet, JWT, rolet
api/app/schemas.py         validimi i të dhënave hyrëse
api/app/skema.sql          tabelat, çelësat, kufizimet, indekset
api/app/te_dhenat.sql      kategoritë dhe produktet fillestare
api/app/kafka_ngjarjet.py  dërgimi i ngjarjeve në Kafka
api/app/consumer.py        konsumatori i Kafka-s → alarmet
api/app/matja.py           matja e performancës (me/pa indeks)
api/app/static/            ndërfaqja, formularët e shitjeve dhe furnizimeve, furnitorët
api/tests/test_api.py      38 teste të API-së
spark/etl.py               ETL me Spark + FP-Growth
spark/ml.py                parashikimi i kërkesës, klasifikimi ABC
spark/gjenero.py           gjeneratori i të dhënave sintetike
spark/run.py               rendi i hapave të përpunimit
spark/tests/test_spark.py  testet e ETL-së dhe ML-së
data/                      CSV-të që përpunon Spark
k8s/                       manifestet e Kubernetes
.github/workflows/ci.yml   CI/CD
docs/                      dokumentacioni
```

## Teknologjitë

| Pjesa | Teknologjia | Versioni |
|---|---|---|
| API | Python, FastAPI, Pydantic, psycopg | 3.12, 0.115, 2.11, 3.2 |
| Baza | PostgreSQL | 16.8 |
| Batch | Apache Spark (PySpark) | 3.5.5 |
| Stream | Apache Kafka | 3.9.0 |
| ML | scikit-learn, pandas | 1.6.1, 2.2.3 |
| Ndërfaqja | HTML, JavaScript, Chart.js | 4.4.7 |
| Vendosja | Docker Compose, Kubernetes, GitHub Actions | |

Versionet e sakta të paketave: `api/requirements.txt` dhe `spark/requirements.txt`.

## Testet dhe matjet

```bash
docker compose -f docker-compose.test.yml run --rm --build api-teste     # 38 teste të API-së
docker compose -f docker-compose.test.yml run --rm --build spark-teste   # 4 teste të Spark/ML
docker compose exec api python -m app.matja                              # koha e pyetjes me dhe pa indeks
```

## Komanda të dobishme

```bash
docker compose ps                         # çfarë po punon
docker compose logs -f api consumer       # logjet
docker compose run --rm spark             # ri-ekzekuto Spark-un (p.sh. pas një CSV të re në data/)
docker compose up -d --build api          # pas një ndryshimi në kodin e API-së
docker compose down                       # ndal, të dhënat ruhen
docker compose down -v                    # ndal dhe FSHI të gjitha të dhënat
```

Kubernetes (p.sh. me Docker Desktop):

```bash
docker compose build && docker tag stockflow-api stockflow-api:local && docker tag stockflow-spark stockflow-spark:local
cp .env k8s/secrets.env && kubectl apply -k k8s
# hape http://localhost:30080
```

## Dokumentacioni

- [docs/01-kerkesat.md](docs/01-kerkesat.md): problemi, aktorët, kërkesat
- [docs/02-arkitektura.md](docs/02-arkitektura.md): arkitektura, modeli i të dhënave, rrjedha
- [docs/03-testimi-performanca.md](docs/03-testimi-performanca.md): rastet e testimit dhe matjet
- [docs/04-mbrojtja.md](docs/04-mbrojtja.md): skenari i demonstrimit dhe ushtrime për praktikë
