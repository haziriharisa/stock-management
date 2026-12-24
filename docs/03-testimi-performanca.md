# Testimi dhe performanca

## Si ekzekutohen

```bash
docker compose -f docker-compose.test.yml run --rm --build api-teste     # 22 teste, ~1 s
docker compose -f docker-compose.test.yml run --rm --build spark-teste   # 5 teste, ~5 s
```

Testet e API-së punojnë mbi një bazë PostgreSQL të përkohshme (në memorie) dhe nuk e prekin bazën demo. Të njëjtat teste ekzekutohen automatikisht në GitHub Actions në çdo `push`.

## Rastet e testimit

| # | Testi | Hyrja | Rezultati i pritur | Rezultati i marrë |
|---|---|---|---|---|
| 1 | `test_hyrja` | fjalëkalim i gabuar / përdorues që s'ekziston / i saktë | 401 / 401 / 200 me token | ✔ |
| 2 | `test_pa_token_ose_me_token_te_rreme` | pa token; token i falsifikuar | 401, 401 | ✔ |
| 3 | `test_punonjesi_nuk_ka_qasje_te_menaxherit` | punonjësi: shton produkt, hap panelin, furnizon | 403 për të treja | ✔ |
| 3a | `test_depoisti_furnizon_por_nuk_shet` | depoisti: furnizim; shitje, produkt, shitjet, paneli | 200; 403 për të tjerat | ✔ |
| 3b | `test_vetem_admini_menaxhon_perdoruesit` | lista e përdoruesve si admin / menaxher / punonjës | 200 pa hash; 403; 403 | ✔ |
| 3c | `test_admini_krijon_dhe_fshin_perdorues` | krijo → hyr → fshij → hyr; fjalëkalim 6 shkronja; rol `shef`; fshi veten | 201, 200, 204, 401; 422; 422; 400 | ✔ |
| 4 | `test_sql_injection_nuk_funksionon` | kërkim `' OR 1=1 --` | 200, listë bosh | ✔ |
| 5 | `test_crud_i_produktit` | krijo `" tst-001 "` → lexo → ndrysho → fshij → lexo | SKU `TST-001`; 200; 204; 404 | ✔ |
| 6–11 | `test_validimi_refuzon_vlera_te_gabuara` | çmimi −1 dhe 0, SKU `ABC`, emri `x`, pragu −5, kategoria 0 | 422 me emrin e fushës | ✔ |
| 12 | `test_sku_e_dyfishte_dhe_kategoria_qe_nuk_ekziston` | SKU ekzistuese; kategoria 99999 | 409; 409 | ✔ |
| 13 | `test_shitja_ul_stokun_dhe_nuk_lejon_stok_negativ` | stoku 5: shit 3, pastaj 3 | 201 (stoku 2); 409, stoku mbetet 2 | ✔ |
| 14 | `test_shitjet_paralele_nuk_e_kalojne_stokun` | stoku 10, 20 shitje njëkohësisht | 10 × 201, 10 × 409, stoku 0 | ✔ |
| 15 | `test_produkti_me_shitje_nuk_fshihet` | fshirje e produktit me shitje | 409 | ✔ |
| 16 | `test_punonjesi_sheh_vetem_shitjet_e_veta` | lista e shitjeve si punonjës | vetëm shitësi `punonjes` | ✔ |
| 17 | `test_alarmi_hapet_dhe_mbyllet` | pragu 5: stoku 3, pastaj +10 | alarm i hapur (jo dy herë); i mbyllur | ✔ |
| 18 | `test_paneli_llogarit_totalin_dhe_perdor_cache` | 4 copë × 2.50 € | 10.00 €, 4 njësi; thirrja e 2-të nga cache | ✔ |
| 19 | `test_paneli_refuzon_periudhe_te_gabuar` | nga > deri | 422 | ✔ |
| 20 | `test_pastrimi_gjen_cdo_gabim` | 10 rreshta CSV (shih tabelën më poshtë) | çdo rresht me arsyen e duhur | ✔ |
| 21 | `test_klasa_abc` | të ardhura 80, 15, 4, 1, 0 | A, B, C, C, C | ✔ |
| 22 | `test_rekomandimi` | parashikimi 40.2, pragu 10, stoku 20 / 100 | 31 / 0 | ✔ |
| 23 | `test_parashikimi_kap_kerkesen_e_qendrueshme` | 2 dhe 10 copë/ditë | ≈ 56 dhe ≈ 280 | ✔ |
| 24 | `test_parashikimi_kerkon_histori_te_mjaftueshme` | 100 ditë histori | `ValueError` | ✔ |

### Rastet e ETL-së (testi 20)

| Rreshti në CSV | Arsyeja e pritur |
|---|---|
| `T1,F1,2026-12-01 10:00:00,USH-001,2,0.85` | pranohet |
| `T2,F1,01/12/2026 10:00, ush-002 ,1,"1,15"` | pranohet pas normalizimit |
| `T1,…` (i njëjti transaksion) | dyfishim |
| data `2026-13-45` | datë e pavlefshme |
| data `2099-01-01` | datë në të ardhmen |
| sasia `-2`, sasia `dy` | sasi e pavlefshme |
| çmimi `0` | çmim i pavlefshëm |
| SKU `XXX-999` | SKU e panjohur |
| SKU bosh | fushë e zbrazët |

## Rezultatet e përpunimit me të dhënat demo

| Skedari | Lexuar | Pranuar | Refuzuar sipas arsyes |
|---|---|---|---|
| `shembull_i_vogel.csv` | 7 | 2 | dyfishim 1, SKU e panjohur 1, fushë e zbrazët 1, sasi e pavlefshme 1, datë e pavlefshme 1 |
| `shitjet_historike.csv` | 59 479 | 58 267 | dyfishim 266, sasi 247, SKU 187, datë 174, fushë bosh 173, çmim 165 |

- **FP-Growth** gjeti 8 rregulla (4 çifte në të dy drejtimet), pikërisht çiftet që gjeneratori i futi me qëllim, p.sh. *Detergjent rrobash → Zbutës rrobash* (besueshmëria 51%, lift 10.6).
- **Parashikimi:** gabimi mesatar absolut (MAE) në 28 ditët e fundit, që nuk u përdorën për trajnim: modeli **24.3** copë, metoda bazë (mesatarja e 28 ditëve × 28) **29.0** copë. Modeli është rreth 16% më i saktë.
- **ABC:** 13 produkte A, 8 B, 3 C.

## Performanca

Matur në MacBook me Docker Desktop, 58 270 shitje.

| Operacioni | Koha |
|---|---|
| Pyetja e panelit për 30 ditë, me indeks `idx_shitjet_data` | 1.1 ms (Index Scan) |
| E njëjta pyetje pa indeks | 7.2 ms (Seq Scan), rreth 7 herë më e ngadaltë |
| Paneli i plotë (4 pyetje), 30 ditë | 11 ms pa cache, 2 ms me cache |
| Paneli i plotë, 1 vit | 75 ms pa cache, 3 ms me cache |
| ETL me Spark, 59 479 rreshta | 2.1 s |
| FP-Growth | 1.4 s |

Matja e indeksit: `docker compose exec api python -m app.matja`. Koha e panelit shfaqet në vetë faqen (*Pyetja: X ms*) dhe në fushën `ms` të përgjigjes.

**Optimizimet e bëra:** indekse mbi `shitjet(data)` dhe `shitjet(produkt_id, data)`; cache 60 s për panelin; pool lidhjesh me bazën; `COPY` në vend të `INSERT` rresht për rresht në ETL; *broadcast join* në Spark për tabelën e vogël të produkteve.

## Gabime të gjetura gjatë zhvillimit dhe si u trajtuan

| Gabimi | Shkaku | Zgjidhja |
|---|---|---|
| Spark i refuzonte të gjitha shitjet si "SKU e panjohur" | Rreshtat nga baza vinin si fjalorë me çelësin `id`, ndërsa skema e Spark-ut priste `produkt_id` | Rreshtat kthehen në tupla `(sku, id)` para `createDataFrame` |
| Alarmi nuk hapej menjëherë pas shitjes së parë | Konsumatori e kërkonte temën e re të Kafka-s vetëm çdo 5 minuta | `topic.metadata.refresh.interval.ms = 5000` |

**Rrezik i parandaluar që në projektim:** nëse stoku lexohet në një hap dhe ulet në një tjetër, dy shitje njëkohësisht mund ta bëjnë negativ. Prandaj shitja përdor një `UPDATE … WHERE stoku >= sasia` të vetëm, plus `CHECK (stoku >= 0)` në bazë. Testi 14 e vërteton me 20 shitje paralele.
