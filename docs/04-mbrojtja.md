# Mbrojtja: skenari i demonstrimit dhe ushtrime për praktikë

## Skenari i demonstrimit (rreth 10 minuta)

| # | Çfarë tregon | Si |
|---|---|---|
| 1 | Sistemi punon | `docker compose ps`: postgres, kafka, api, consumer janë *running*; spark ka përfunduar |
| 2 | Kyçja dhe rolet | Hyr si `admin`: faqja *Përdoruesit*. Hyr si `depoist`: vetëm *Furnizo*, s'ka *Shit*. Hyr si `punonjes`: s'ka *Paneli*. Në `/docs` provo `GET /api/paneli` me tokenin e punonjësit → 403 |
| 3 | Burimi → rezultati (batch) | Hap `data/shembull_i_vogel.csv`, pastaj `docker compose run --rm spark`. Te *Importet*: 7 lexuar, 2 pranuar, arsyet e refuzimit |
| 4 | Stream (Kafka) | Si menaxher, te *Produktet* shit nga një produkt derisa stoku të bjerë nën prag. `docker compose logs consumer` tregon ngjarjen; te *Alarmet* shfaqet alarmi. *Furnizo* → kontrollo hyrjen te *Furnizimet*, mbylljen e alarmit në panel dhe porosinë e re te *Parashikimi* |
| 5 | Baza | `docker compose exec postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB'` → `\d produktet` tregon çelësat dhe CHECK-et |
| 6 | Integriteti | Shit më shumë se stoku → 409. Fshij një produkt me shitje → 409 |
| 7 | Analitika dhe ML | *Paneli*: filtro sipas kategorisë. *Parashikimi*: modeli vs metoda bazë, ABC, produktet që blihen bashkë |
| 8 | Testet | `docker compose -f docker-compose.test.yml run --rm api-teste` |
| 9 | Performanca | `docker compose exec api python -m app.matja` |

**Prova me faturë të përbashkët.** Te *Furnitorët* shto një furnitor. Përdore te *Furnizimet* dhe filtro hyrjet sipas emrit të tij. Te *Shitjet → Shitje e re* zgjidh dy produkte me *Shto produkt*. Kontrollo totalin te fatura, krahaso stokun në panel dhe trego në CSV dy rreshtat me të njëjtin numër fature.

**Një vendim teknik për ta arsyetuar.** Çdo artikull e ul stokun me një `UPDATE … WHERE stoku >= sasia` brenda transaksionit të përbashkët. Nëse një artikull mungon, të gjitha ndryshimet e faturës anulohen. Kështu baza garanton që dy shitje njëkohësisht nuk e kalojnë stokun, pa bllokime në kod (testi `test_shitjet_paralele_nuk_e_kalojne_stokun`). Ngjarja në Kafka dërgohet vetëm *pas* `COMMIT`, që konsumatori të mos shohë një shitje që mund të anulohet.

## Pyetje të mundshme dhe ku është përgjigjja

| Pyetja | Përgjigjja e shkurtër | Kodi |
|---|---|---|
| Si mbroheni nga SQL Injection? | Çdo vlerë kalon si parametër `%s`; teksti i SQL-it s'bashkohet kurrë me hyrjen | `routes/produktet.py`, `test_sql_injection...` |
| Ku janë fjalëkalimet? | Në `.env` (jashtë Git-it); në bazë ruhet vetëm hash PBKDF2 me kripë | `auth.py`, `.gitignore` |
| Çfarë ndodh nëse Kafka bie? | Shitja ruhet; ngjarja humbet, por konsumatori kontrollon gjithë stokun në nisje dhe çdo 30 sekonda | `kafka_ngjarjet.py`, `consumer.py` |
| Pse Spark dhe jo pandas? | Përpunon paralelisht dhe shkallëzohet në cluster pa ndryshuar kodin | `etl.py` |
| Si e dini që modeli është i mirë? | 28 ditët e fundit nuk përdoren në trajnim; MAE krahasohet me metodën bazë | `ml.py::parashiko` |
| Si shkallëzohet? | API pa gjendje → replika (Kubernetes HPA); pengesa është PostgreSQL | `k8s/aplikacioni.yaml` |

## Ushtrime për praktikë

Profesori mund të kërkojë ndryshime të vogla gjatë mbrojtjes. Provoji këto paraprakisht. Pas çdo ndryshimi në API:
`docker compose up -d --build api` dhe rifresko shfletuesin.

### 1. Shto një fushë të re: `njesia` e produktit (copë, kg, litër)

1. **Baza:** në fund të `api/app/skema.sql` shto:
   ```sql
   ALTER TABLE produktet ADD COLUMN IF NOT EXISTS njesia TEXT NOT NULL DEFAULT 'copë'
       CHECK (njesia IN ('copë', 'kg', 'litër'));
   ```
   (`CREATE TABLE IF NOT EXISTS` nuk e ndryshon një tabelë ekzistuese, prandaj duhet `ALTER TABLE`.)
2. **Validimi:** te `api/app/schemas.py`, në klasën `Produkti`:
   `njesia: Literal["copë", "kg", "litër"] = "copë"` (dhe `from typing import Literal` lart).
3. **SQL:** te `routes/produktet.py`, në `shto_produkt` dhe `ndrysho_produkt` shto `njesia` në listën e kolonave dhe `%(njesia)s` te vlerat.
4. **Ndërfaqja:** te `app.js`, në `formaProduktit` shto një `<select name="njesia">`, dhe në tabelën e produkteve një kolonë `${esc(p.njesia)}`.
5. **Prova:** krijo produkt me `"njesia": "ton"` në `/docs` → duhet 422.

### 2. Ndrysho një filtër: paneli pa filtër të tregojë 7 ditë në vend të 30

Te `routes/raportet.py::paneli`: `nga = nga or deri - timedelta(days=6)`. Ndrysho edhe tekstin "Periudha fillestare është 30 ditë" te `app.js`.

### 3. Shto filtër të ri: kërkimi i produkteve vetëm me stok të ulët

Te `routes/produktet.py::produktet` shto parametrin `vetem_alarm: bool = False` dhe në `WHERE`:
`AND (NOT %(alarm)s OR p.stoku <= p.pragu_min)` me `"alarm": vetem_alarm` te parametrat.
Provo: `GET /api/produktet?vetem_alarm=true`.

### 4. Korrigjo një validim: sasia maksimale e një shitjeje të jetë 50

Te `schemas.py`, klasa `Shitja`: `sasia: int = Field(gt=0, le=50)`. Provo: shitje me 51 → 422.
Shto edhe një test te `test_api.py`:
```python
def test_shitja_mbi_50_refuzohet(client, menaxher):
    p = produkt_i_ri(client, menaxher, stoku=100)
    r = client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 51}, headers=menaxher)
    assert r.status_code == 422
```

### 5. Shto një rregull të ri në ETL: sasia mbi 100 në një rresht refuzohet si "sasi e dyshimtë"

Te `spark/etl.py::pastro`, pas rreshtit për `sasi e pavlefshme`:
`.when(F.col("sasia_n") > 100, "sasi e dyshimtë")`.
Shto rastin te `RASTET` në `spark/tests/test_spark.py` dhe ekzekuto testet.

### 6. Ekzekuto një pyetje të re në bazë

```bash
docker compose exec postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB'
```
```sql
-- të ardhurat sipas ditës së javës
SELECT to_char(data, 'Day') AS dita, round(SUM(sasia * cmimi), 2) AS te_ardhurat
FROM shitjet GROUP BY 1, extract(isodow FROM data) ORDER BY extract(isodow FROM data);

-- produktet nën prag
SELECT sku, emri, stoku, pragu_min FROM produktet WHERE stoku <= pragu_min;

-- a përdor indeksin?
EXPLAIN ANALYZE SELECT * FROM shitjet WHERE data >= now() - interval '7 days';
```

### 7. Shto një rrugë të re në API: shitjet e një produkti

```python
@router.get("/produktet/{produkt_id}/shitjet")
def shitjet_e_produktit(produkt_id: int, db=Depends(get_db), _=Depends(MENAXHIMI)):
    return db.execute("""SELECT data::date AS dita, SUM(sasia) AS njesite FROM shitjet
                         WHERE produkt_id = %s GROUP BY 1 ORDER BY 1 DESC LIMIT 30""", (produkt_id,)).fetchall()
```
Vendose në `api/app/routes/produktet.py`. Parashtesën `/api` e shton `main.py` kur regjistron rrugët.

### 8. Ndrysho modelin ML

Te `spark/ml.py` zëvendëso `LinearRegression()` me `RandomForestRegressor(n_estimators=100, random_state=42)` (`from sklearn.ensemble import RandomForestRegressor`). Hiq rreshtin me `koeficientet` (RandomForest s'ka `coef_`). Ekzekuto `docker compose run --rm --build spark` dhe krahaso MAE te faqja *Parashikimi*.
