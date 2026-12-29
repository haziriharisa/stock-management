# Analiza e problemit dhe kërkesat

## Problemi

Një dyqan e mban stokun në tabela të ndara. Nuk e di sasinë e saktë në çdo moment, e vëren mungesën vetëm kur malli ka mbaruar dhe porosit me hamendje. Të dhënat e shitjeve ekzistojnë, por janë të papastra dhe nuk përdoren për vendime.

**Objektivat:**
1. Një burim i vetëm dhe i saktë për stokun.
2. Alarm automatik para se malli të mbarojë.
3. Historik i pastruar i shitjeve.
4. Rekomandim se sa duhet porositur.

## Aktorët

| Aktori | Nevoja |
|---|---|
| Administratori | Krijon dhe fshin llogaritë e përdoruesve; ka të gjitha të drejtat |
| Menaxheri | Menaxhon produktet, furnizon stokun, analizon panelin dhe parashikimet |
| Punonjësi | Regjistron shitje shpejt; nuk sheh panelin dhe analizat |
| Depoisti | Pranon mall në depo (furnizim) dhe ndjek alarmet; nuk shet |
| Spark (proces automatik) | Pastron CSV-të, gjen produktet që blihen bashkë, trajnon modelin |
| Konsumatori i Kafka-s (proces automatik) | Hap dhe mbyll alarmet e stokut |

## Kërkesat funksionale

| ID | Kërkesa | Ku është në kod | Testi |
|---|---|---|---|
| F1 | Kyçja dhe qasja sipas katër roleve; admini menaxhon përdoruesit | `api/app/auth.py`, `routes/perdoruesit.py` | `test_hyrja`, `test_punonjesi_nuk_ka_qasje...`, `test_depoisti_furnizon_por_nuk_shet`, `test_vetem_admini...`, `test_admini_krijon_dhe_fshin_perdorues` |
| F2 | CRUD për produktet, listim dhe shtim kategorish | `api/app/routes/produktet.py` | `test_crud_i_produktit` |
| F3 | Shitja ul stokun dhe nuk lejon më shumë se gjendja | `routes/shitjet.py::shit` | `test_shitja_ul_stokun...`, `test_shitjet_paralele...` |
| F4 | Furnizimi rrit stokun dhe ruan sasinë, datën dhe përdoruesin në të njëjtin transaksion | `routes/produktet.py` | `test_historiku_i_furnizimeve`, `test_furnizimi_anulohet_kur_deshton_historiku` |
| F5 | Alarm automatik kur stoku ≤ pragu (Kafka) | `api/app/consumer.py` | `test_alarmi_hapet_dhe_mbyllet` |
| F6 | Importi i shitjeve nga CSV me validim, normalizim, deduplikim (Spark) | `spark/etl.py` | `test_pastrimi_gjen_cdo_gabim` |
| F7 | Paneli me tregues, grafikë dhe filtra | `routes/raportet.py::paneli` | `test_paneli_llogarit_totalin...` |
| F8 | Parashikimi për 28 ditë dhe porosia sipas stokut aktual | `spark/ml.py`, `routes/raportet.py` | `test_parashikimi_...`, `test_rekomandimi` |
| F9 | Klasifikimi ABC dhe produktet që blihen bashkë (Data Mining) | `ml.py`, `etl.py` | `test_klasa_abc` |
| F10 | Stoku aktual, vlera e inventarit dhe sasia sipas kategorive | `routes/raportet.py` | `test_stoku_ne_panel` |
| F11 | Menaxhimi i furnitorëve dhe lidhja me furnizimet | `routes/furnitoret.py`, `routes/produktet.py` | `test_crud_furnitoret_dhe_rolet`, `test_validimi_i_furnitorit`, `test_furnizimi_me_furnitor` |
| F12 | Shitja me disa artikuj në një faturë | `routes/shitjet.py`, `static/levizjet.js` | `test_shitja_me_disa_artikuj`, `test_fatura_anulohet_e_tera` |
| F13 | Eksporti CSV me filtra dhe kufizime sipas rolit | `api/app/eksporti.py` | `test_csv_produktet`, `test_csv_shitjet`, `test_csv_furnizimet` |

## Kërkesat jofunksionale

| ID | Kërkesa e matshme | Si verifikohet |
|---|---|---|
| J1 Siguria | Rrugët e të dhënave kërkojnë token; roli kontrollohet në server; pyetje të parametrizuara; asnjë fjalëkalim në kod | Testet 401/403, `test_sql_injection_nuk_funksionon` |
| J2 Performanca | Paneli (30 ditë) përgjigjet nën 100 ms; me cache nën 5 ms | `ms` në përgjigjen e panelit, `python -m app.matja` |
| J3 Besueshmëria | Kur Kafka nuk punon, shitja ruhet gjithsesi; konsumatori rikontrollon stokun në nisje dhe çdo 30 sekonda | `kafka_ngjarjet.py`, `consumer.py::kontrollo_te_gjitha` |
| J4 Integriteti | Stoku kurrë negativ; SKU unike; ruhet historiku i shitjeve dhe furnizimeve | `CHECK`, `UNIQUE`, `REFERENCES` në `skema.sql`; testet |
| J5 Mirëmbajtshmëria | Kod i ndarë në module; teste automatike; CI në çdo push | `.github/workflows/ci.yml` |
