# Testimi dhe performanca

## Si ekzekutohen

```bash
docker compose -f docker-compose.test.yml run --rm --build api-teste     # 38 teste
docker compose -f docker-compose.test.yml run --rm --build spark-teste   # 4 teste
```

Testet e API-së punojnë mbi një bazë PostgreSQL të përkohshme (në memorie) dhe nuk e prekin bazën demo. Të njëjtat teste ekzekutohen automatikisht në GitHub Actions për `push` në `main` dhe për kërkesat për bashkim.

## Rastet e testimit

| # | Testi | Hyrja | Rezultati i pritur | Rezultati i marrë |
|---|---|---|---|---|
| 1 | `test_hyrja` | fjalëkalim i gabuar / përdorues që s'ekziston / i saktë | 401 / 401 / 200 me token | ✔ |
| 2 | `test_pa_token_ose_me_token_te_rreme` | pa token; token i falsifikuar | 401, 401 | ✔ |
| 3 | `test_punonjesi_nuk_ka_qasje_te_menaxherit` | punonjësi: shton produkt, hap panelin, furnizon | 403 për të treja | ✔ |
| 4 | `test_depoisti_furnizon_por_nuk_shet` | depoisti: furnizim; shitje, produkt, shitjet, paneli | 200; 403 për të tjerat | ✔ |
| 5 | `test_vetem_admini_menaxhon_perdoruesit` | lista e përdoruesve si admin / menaxher / punonjës | 200 pa hash; 403; 403 | ✔ |
| 6 | `test_admini_krijon_dhe_fshin_perdorues` | krijo → hyr → fshij → hyr; fjalëkalim 6 shkronja; rol `shef`; fshi veten | 201, 200, 204, 401; 422; 422; 400 | ✔ |
| 7 | `test_sql_injection_nuk_funksionon` | kërkim `' OR 1=1 --` | 200, listë bosh | ✔ |
| 8 | `test_crud_i_produktit` | krijo `" tst-001 "` → lexo → ndrysho → fshij → lexo | SKU `TST-001`; 200; 204; 404 | ✔ |
| 9–14 | `test_validimi_refuzon_vlera_te_gabuara` | çmimi −1 dhe 0, SKU `ABC`, emri `x`, pragu −5, kategoria 0 | 422 me emrin e fushës | ✔ |
| 15 | `test_sku_e_dyfishte_dhe_kategoria_qe_nuk_ekziston` | SKU ekzistuese; kategoria 99999 | 409; 409 | ✔ |
| 16 | `test_shitja_ul_stokun_dhe_nuk_lejon_stok_negativ` | stoku 5: shit 3, pastaj 3 | 201 (stoku 2); 409, stoku mbetet 2 | ✔ |
| 17 | `test_shitjet_paralele_nuk_e_kalojne_stokun` | stoku 10, 20 shitje njëkohësisht | 10 × 201, 10 × 409, stoku 0 | ✔ |
| 18 | `test_produkti_me_shitje_nuk_fshihet` | fshirje e produktit me shitje | 409 | ✔ |
| 19 | `test_punonjesi_sheh_vetem_shitjet_e_veta` | lista e shitjeve si punonjës | vetëm shitësi `punonjes` | ✔ |
| 20 | `test_alarmi_hapet_dhe_mbyllet` | pragu 5: stoku 3, pastaj +10 | alarm i hapur (jo dy herë); i mbyllur | ✔ |
| 21 | `test_paneli_llogarit_totalin_dhe_perdor_cache` | 4 copë × 2.50 € | 10.00 €, 4 njësi; thirrja e 2-të nga cache | ✔ |
| 22 | `test_paneli_refuzon_periudhe_te_gabuar` | nga > deri | 422 | ✔ |
| 23 | `test_historiku_i_furnizimeve` | depoisti shton 4, menaxheri 6, provohet edhe sasia 0 | 10 njësi për menaxherin dhe adminin, 4 për depoistin, 403 për punonjësin, 422 për sasinë 0 | ✔ |
| 24 | `test_furnizimet_sipas_dates_dhe_faqes` | 51 hyrje nga 2 njësi dhe një hyrje në mesnatën e ditës pasuese | 102 njësi, 50 dhe 1 hyrje në dy faqet | ✔ |
| 25 | `test_furnizimi_anulohet_kur_deshton_historiku` | përdorues i panjohur, furnizim me 5 | 409 dhe stoku mbetet 0 | ✔ |
| 26 | `test_rikontrolli_pa_mesazhe` | ora e simuluar përparon 30 s pa mesazh | hapet alarmi | ✔ |
| 27 | `test_paneli_lexon_alarmet_edhe_me_cache` | mbyllja e një alarmi pas furnizimit | numri i alarmeve bie me 1 edhe kur shitjet lexohen nga cache | ✔ |
| 28 | `test_rekomandimi` | parashikimi 40.2, pragu 10, stoku 20 / 100 | 31 / 0 | ✔ |
| 29 | `test_porosite_me_stokun_aktual` | parashikimi 30, prag 5, furnizim 20, shitje 4, prag i ri 15 | porosia 35 → 15 → 19 → 29, renditja përditësohet | ✔ |
| 30 | `test_pastrimi_gjen_cdo_gabim` | 10 rreshta CSV (shih tabelën më poshtë) | çdo rresht me arsyen e duhur | ✔ |
| 31 | `test_klasa_abc` | të ardhura 80, 15, 4, 1, 0 | A, B, C, C, C | ✔ |
| 32 | `test_parashikimi_kap_kerkesen_e_qendrueshme` | 2 dhe 10 copë/ditë | ≈ 56 dhe ≈ 280 | ✔ |
| 33 | `test_parashikimi_kerkon_histori_te_mjaftueshme` | 100 ditë histori | `ValueError` | ✔ |
| 34 | `test_stoku_ne_panel` | furnizim 8 njësi me çmim 1.25 € | 8 njësi dhe 10 € më shumë, një produkt më pak pa stok | ✔ |
| 35 | `test_crud_furnitoret_dhe_rolet` | krijim, ndryshim, fshirje, role dhe email i përsëritur | 201, 200, 204, 403, 409 | ✔ |
| 36 | `test_validimi_i_furnitorit` | fusha bosh, email ose telefon i pavlefshëm | 422 | ✔ |
| 37 | `test_furnizimi_me_furnitor` | furnitor i panjohur, furnizim i vlefshëm, fshirje e furnitorit | 409, stoku 4, fshirja 409 | ✔ |
| 38 | `test_shitja_me_disa_artikuj` | dy produkte me 2 dhe 3 njësi | një faturë, 5.15 €, dy njoftime | ✔ |
| 39 | `test_fatura_anulohet_e_tera` | listë bosh, përsëritje, stok i pamjaftueshëm, produkt i panjohur | 422, 422, 409, 404 pa ndryshim stoku ose ngjarje | ✔ |
| 40 | `test_csv_produktet` | kërkim SKU, emër me presje, thonjëza dhe shenjën = | teksti ruhet si tekst dhe vlera del 10 € | ✔ |
| 41 | `test_csv_furnizimet` | depoist, menaxher, punonjës | një hyrje, dy hyrje, 403 | ✔ |
| 42 | `test_csv_shitjet` | 51 shitje të një produkti | 50 në ekran, 51 në CSV, me kontroll të rolit | ✔ |

### Rastet e ETL-së (testi 30)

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

## Prova e integrimit në Docker Compose

U përdor një bazë e veçuar me skemën e mëparshme, një kopje e të dhënave demo dhe shërbimet PostgreSQL, Kafka, API, konsumatori dhe Spark. API-ja përditësoi skemën dhe Spark përfundoi përpunimin. Në Chrome u provua një furnizim me rolin e menaxherit. Vlerat varen nga historiku i gjeneruar.

| Hapi | Rezultati i pritur | Rezultati i marrë |
|---|---|---|
| Furnizo produktin USH-005 me 20 njësi | Stoku rritet me 20 dhe porosia ulet me 20 | Stoku 12 → 32, porosia 366 → 346 |
| Hap *Furnizimet* dhe filtro sipas produktit dhe një date para furnizimit | Hyrja nuk shfaqet deri në heqjen e filtrit | Pas heqjes së filtrit u shfaqën sasia 20 dhe përdoruesi `menaxher` |
| Hyr si depoist, pastaj si punonjës | Depoisti nuk sheh hyrjet e menaxherit. Punonjësi nuk sheh menynë *Furnizimet* | Të dy kontrollet kaluan |
| Hap panelin ndërsa Kafka përpunon ndryshimin | Numri i alarmeve bie sapo rifreskohet treguesi | 3 → 2 pa ringarkuar faqen |
| Në bazën e provës vendos stokun e USH-001 në prag dhe më pas riktheje mbi prag, pa ngjarje në Kafka | Kontrolli periodik hap dhe mbyll alarmin | U hap pas 21 s dhe u mbyll 30 s pas rikthimit të stokut |

### Faturat dhe analiza e blerjeve

Në një bazë tjetër prove me skemën e mëparshme, një furnizim pa furnitor mbeti i dukshëm pas përditësimit. Në Chrome u krijua dhe u ndryshua një furnitor, u regjistrua furnizimi me 12 njësi dhe u shkarkuan tre raportet CSV. Fatura me 2 pako miell nga 0.85 € dhe 3 pako sheqer nga 1.15 € dha 5.15 €. Dy rreshtat e eksportit kishin të njëjtin numër fature.

Për të provuar FP-Growth u përdorën dy fatura me këtë çift dhe katër fatura me produkte të tjera veçmas. Spark identifikoi lidhjen në të dy drejtimet me `lift = 3.00`. Ky rezultat vlen për gjashtë faturat e kontrolluara. Në të dhënat demo lidhjet varen nga shpeshtësia e blerjeve.

## Rezultatet e përpunimit me të dhënat demo

| Skedari | Lexuar | Pranuar | Refuzuar sipas arsyes |
|---|---|---|---|
| `shembull_i_vogel.csv` | 7 | 2 | dyfishim 1, SKU e panjohur 1, fushë e zbrazët 1, sasi e pavlefshme 1, datë e pavlefshme 1 |
| `shitjet_historike.csv` | 59 485 | 58 260 | dyfishim 264, sasi 253, SKU 184, datë 181, fushë bosh 173, çmim 170 |

- **FP-Growth** gjeti 8 rregulla. Një shembull është *Detergjent rrobash → Zbutës rrobash* me besueshmëri 51.5% dhe lift 10.64.
- **Parashikimi** u vlerësua mbi 28 ditët e fundit, të veçuara nga trajnimi gjatë testit. Gabimi mesatar absolut (MAE) ishte **22.2** njësi për modelin dhe **25.21** për metodën bazë. Për këtë grup të dhënash modeli e uli gabimin me rreth 12%.
- **ABC:** 13 produkte A, 8 B, 3 C.

## Performanca

Matje lokale me Docker Desktop në bazën e provës me 58 263 shitje. Për panelin u lexua fusha `ms` në dy kërkesa të njëpasnjëshme për secilën periudhë deri dje. Kjo është koha e përpunimit në server dhe mund të ndryshojë sipas ngarkesës.

| Operacioni | Koha |
|---|---|
| Pyetja e panelit për 30 ditë, me indeks `idx_shitjet_data` | 1.17 ms (Index Scan) |
| E njëjta pyetje pa indeks | 8.17 ms (Seq Scan), rreth 7 herë më ngadalë |
| Paneli, 30 ditë | 10 ms pa cache, 0.2 ms me cache |
| Paneli, 365 ditë | 83.2 ms pa cache, 0.2 ms me cache |
| ETL me Spark, 59 485 rreshta | 2.2 s |
| FP-Growth | 1.6 s |

Matja e indeksit: `docker compose exec api python -m app.matja`. Koha e panelit shfaqet në vetë faqen dhe në fushën `ms` të përgjigjes.

**Optimizimet e bëra:** indekse mbi `shitjet(data)` dhe `shitjet(produkt_id, data)`; cache 60 s vetëm për statistikat e shitjeve; pool lidhjesh me bazën; `COPY` në vend të `INSERT` rresht për rresht në ETL; *broadcast join* në Spark për tabelën e vogël të produkteve.

## Gabime të gjetura gjatë zhvillimit dhe si u trajtuan

| Gabimi | Shkaku | Zgjidhja |
|---|---|---|
| Spark i refuzonte të gjitha shitjet si "SKU e panjohur" | Rreshtat nga baza vinin si fjalorë me çelësin `id`, ndërsa skema e Spark-ut priste `produkt_id` | Rreshtat kthehen në tupla `(sku, id)` para `createDataFrame` |
| Alarmi nuk hapej menjëherë pas shitjes së parë | Konsumatori e kërkonte temën e re të Kafka-s vetëm çdo 5 minuta | `topic.metadata.refresh.interval.ms = 5000` |

**Rrezik i parandaluar që në projektim:** nëse stoku lexohet në një hap dhe ulet në një tjetër, dy shitje njëkohësisht mund ta bëjnë negativ. Prandaj shitja përdor një `UPDATE … WHERE stoku >= sasia` të vetëm, plus `CHECK (stoku >= 0)` në bazë. Testi 17 e vërteton me 20 shitje paralele.
