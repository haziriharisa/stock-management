# StockFlow: sistem për menaxhimin e stokut

Projekt për lëndën *Sistemet e procesimit të të dhënave Dizajnuese*. Menaxhon produktet, stokun dhe shitjet e një dyqani. Historikun e shitjeve e pastron me **Apache Spark**, ngjarjet e reja i përpunon me **Kafka** dhe me **Machine Learning** parashikon sa duhet porositur.

## Nisja

Duhet vetëm [Docker Desktop](https://www.docker.com/products/docker-desktop/) (me së paku 4 GB memorie) dhe Python 3.

```bash
python3 scripts/setup_env.py     # krijon .env me fjalëkalime të rastësishme
docker compose up -d --build     # nis gjithçka
docker compose logs -f spark     # prit "Përpunimi përfundoi." (rreth 1 minutë), pastaj Ctrl+C
```

Hape <http://localhost:8080>. Dokumentacioni i API-së: <http://localhost:8080/docs>.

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
| Furnizon stokun | ✔ | ✔ | | ✔ |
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
2. **Stream (Kafka):** çdo shitje ose furnizim dërgon një ngjarje. Konsumatori e lexon dhe hap alarm kur stoku bie nën pragun minimal.
3. **API + ndërfaqja:** CRUD për produktet, shitjet, paneli me grafikë dhe filtra, rezultatet e ML-së.

## Struktura

```
api/app/main.py            të gjitha rrugët e API-së (HTTP → SQL)
api/app/auth.py            fjalëkalimet, JWT, rolet
api/app/schemas.py         validimi i të dhënave hyrëse
api/app/skema.sql          tabelat, çelësat, kufizimet, indekset
api/app/te_dhenat.sql      kategoritë dhe produktet fillestare
api/app/kafka_ngjarjet.py  dërgimi i ngjarjeve në Kafka
api/app/consumer.py        konsumatori i Kafka-s → alarmet
api/app/matja.py           matja e performancës (me/pa indeks)
api/app/static/            ndërfaqja: index.html, app.js, style.css
api/tests/test_api.py      22 teste të API-së
spark/etl.py               ETL me Spark + FP-Growth
spark/ml.py                parashikimi, klasifikimi ABC, rekomandimi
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
docker compose -f docker-compose.test.yml run --rm --build api-teste     # 22 teste të API-së
docker compose -f docker-compose.test.yml run --rm --build spark-teste   # 5 teste të Spark/ML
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
