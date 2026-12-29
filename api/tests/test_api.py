"""Testet e API-së mbi një bazë PostgreSQL testuese (e zbrazur në fillim).

Nisja: docker compose -f docker-compose.test.yml run --rm api-teste
Çdo test ka në koment: hyrjen → rezultatin e pritur.
"""
import csv
import os
from decimal import Decimal
from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app import consumer
from app.auth import FURNIZIMI
from app.consumer import kontrollo_stokun
from app.db import lidhu
from app.main import app


@pytest.fixture(scope="session")
def client():
    with lidhu() as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    with TestClient(app) as c:
        yield c


def koka(client, roli: str) -> dict:
    r = client.post("/api/hyrje", json={"username": roli, "password": os.environ[f"DEMO_PASSWORD_{roli.upper()}"]})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def menaxher(client):
    return koka(client, "menaxher")


@pytest.fixture(scope="session")
def punonjes(client):
    return koka(client, "punonjes")


@pytest.fixture(scope="session")
def admin(client):
    return koka(client, "admin")


@pytest.fixture(scope="session")
def depoist(client):
    return koka(client, "depoist")


_numri = iter(range(100, 1000))


def produkt_i_ri(client, menaxher, stoku=0, **fusha) -> dict:
    kategoria = client.get("/api/kategorite", headers=menaxher).json()[0]["id"]
    te_dhenat = {"sku": f"TST-{next(_numri)}", "emri": "Produkt testues", "kategoria_id": kategoria,
                 "cmimi": "2.50", "pragu_min": 5, **fusha}
    r = client.post("/api/produktet", json=te_dhenat, headers=menaxher)
    assert r.status_code == 201, r.text
    if stoku:
        client.post(f"/api/produktet/{r.json()['id']}/furnizim", json={"sasia": stoku}, headers=menaxher)
    return client.get(f"/api/produktet/{r.json()['id']}", headers=menaxher).json()


# ---------- Siguria ----------

def test_hyrja(client):
    # fjalëkalim i saktë → 200 me token; i gabuar → 401
    assert client.post("/api/hyrje", json={"username": "menaxher", "password": "gabim"}).status_code == 401
    assert client.post("/api/hyrje", json={"username": "nuk-ekziston", "password": "x"}).status_code == 401
    r = client.post("/api/hyrje", json={"username": "menaxher", "password": os.environ["DEMO_PASSWORD_MENAXHER"]})
    assert r.status_code == 200 and r.json()["roli"] == "menaxher"


def test_pa_token_ose_me_token_te_rreme(client):
    # pa token → 401; token i falsifikuar → 401
    assert client.get("/api/produktet").status_code == 401
    assert client.get("/api/produktet", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_punonjesi_nuk_ka_qasje_te_menaxherit(client, punonjes):
    # punonjësi: lexon produktet (200), por nuk shton produkt, nuk sheh panelin, nuk furnizon (403)
    assert client.get("/api/produktet", headers=punonjes).status_code == 200
    assert client.post("/api/produktet", json={}, headers=punonjes).status_code == 403
    assert client.get("/api/paneli", headers=punonjes).status_code == 403
    assert client.post("/api/produktet/1/furnizim", json={"sasia": 5}, headers=punonjes).status_code == 403


def test_depoisti_furnizon_por_nuk_shet(client, menaxher, depoist):
    # depoisti: furnizim → 200; shitje, produkt i ri, lista e shitjeve, paneli → 403
    p = produkt_i_ri(client, menaxher)
    r = client.post(f"/api/produktet/{p['id']}/furnizim", json={"sasia": 5}, headers=depoist)
    assert r.status_code == 200 and r.json()["stoku"] == 5
    assert client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 1}, headers=depoist).status_code == 403
    assert client.post("/api/produktet", json={}, headers=depoist).status_code == 403
    assert client.get("/api/shitjet", headers=depoist).status_code == 403
    assert client.get("/api/paneli", headers=depoist).status_code == 403
    assert client.get("/api/alarmet", headers=depoist).status_code == 200


def test_vetem_admini_menaxhon_perdoruesit(client, admin, menaxher, punonjes):
    # admini → 200 me 4 përdoruesit demo, pa hash-in e fjalëkalimit; menaxheri dhe punonjësi → 403
    r = client.get("/api/perdoruesit", headers=admin)
    assert r.status_code == 200
    assert {u["roli"] for u in r.json()} >= {"admin", "menaxher", "punonjes", "depoist"}
    assert all("password_hash" not in u for u in r.json())
    assert client.get("/api/perdoruesit", headers=menaxher).status_code == 403
    assert client.get("/api/perdoruesit", headers=punonjes).status_code == 403
    assert client.get("/api/paneli", headers=admin).status_code == 200      # admini sheh edhe panelin


def test_admini_krijon_dhe_fshin_perdorues(client, admin):
    # krijo → hyr me të → fshij → hyrja dështon; fjalëkalim i shkurtër / rol i panjohur → 422; vetja → 400
    i_ri = {"username": "arta.k", "password": "fjalekalim-i-gjate", "roli": "depoist"}
    r = client.post("/api/perdoruesit", json=i_ri, headers=admin)
    assert r.status_code == 201 and r.json()["roli"] == "depoist"
    assert client.post("/api/perdoruesit", json=i_ri, headers=admin).status_code == 409     # ekziston
    assert client.post("/api/hyrje", json=i_ri).status_code == 200
    assert client.delete(f"/api/perdoruesit/{r.json()['id']}", headers=admin).status_code == 204
    assert client.post("/api/hyrje", json=i_ri).status_code == 401
    assert client.post("/api/perdoruesit", json={**i_ri, "password": "shkurt"}, headers=admin).status_code == 422
    assert client.post("/api/perdoruesit", json={**i_ri, "roli": "shef"}, headers=admin).status_code == 422
    une = client.get("/api/une", headers=admin).json()
    assert client.delete(f"/api/perdoruesit/{une['id']}", headers=admin).status_code == 400


def test_sql_injection_nuk_funksionon(client, menaxher):
    # kërkim me "' OR 1=1 --" → 200 dhe asnjë rezultat (trajtohet si tekst i zakonshëm)
    r = client.get("/api/produktet", params={"kerko": "' OR 1=1 --"}, headers=menaxher)
    assert r.status_code == 200 and r.json() == []


# ---------- CRUD dhe validimi ----------

def test_crud_i_produktit(client, menaxher):
    # krijim → lexim → ndryshim → fshirje → 404
    p = produkt_i_ri(client, menaxher, sku=" tst-001 ")
    assert p["sku"] == "TST-001" and p["stoku"] == 0          # SKU normalizohet
    p_ri = {**{k: p[k] for k in ("sku", "kategoria_id", "pragu_min")}, "emri": "Emër i ri", "cmimi": "3.10"}
    r = client.put(f"/api/produktet/{p['id']}", json=p_ri, headers=menaxher)
    assert r.status_code == 200 and r.json()["emri"] == "Emër i ri" and float(r.json()["cmimi"]) == 3.10
    assert client.delete(f"/api/produktet/{p['id']}", headers=menaxher).status_code == 204
    assert client.get(f"/api/produktet/{p['id']}", headers=menaxher).status_code == 404


@pytest.mark.parametrize("fusha, vlera", [("cmimi", "-1"), ("cmimi", "0"), ("sku", "ABC"), ("emri", "x"),
                                          ("pragu_min", -5), ("kategoria_id", 0)])
def test_validimi_refuzon_vlera_te_gabuara(client, menaxher, fusha, vlera):
    # vlerë e pavlefshme → 422 dhe emri i fushës së gabuar në përgjigje
    te_dhenat = {"sku": "TST-999", "emri": "Test", "kategoria_id": 1, "cmimi": "1.00", fusha: vlera}
    r = client.post("/api/produktet", json=te_dhenat, headers=menaxher)
    assert r.status_code == 422 and fusha in r.json()["fushat"]


def test_sku_e_dyfishte_dhe_kategoria_qe_nuk_ekziston(client, menaxher):
    # SKU që ekziston → 409; kategori që s'ekziston → 409
    p = produkt_i_ri(client, menaxher)
    te_dhenat = {"sku": p["sku"], "emri": "Tjetër", "kategoria_id": p["kategoria_id"], "cmimi": "1.00"}
    assert client.post("/api/produktet", json=te_dhenat, headers=menaxher).status_code == 409
    te_dhenat = {**te_dhenat, "sku": "TST-998", "kategoria_id": 99999}
    assert client.post("/api/produktet", json=te_dhenat, headers=menaxher).status_code == 409


# ---------- Stoku dhe shitjet ----------

def test_shitja_ul_stokun_dhe_nuk_lejon_stok_negativ(client, menaxher, punonjes):
    # stoku 5, shitje 3 → stoku 2; shitje 3 tjetër → 409 dhe stoku mbetet 2
    p = produkt_i_ri(client, menaxher, stoku=5)
    r = client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 3}, headers=punonjes)
    assert r.status_code == 201 and r.json()["burimi"] == "aplikacioni"
    r = client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 3}, headers=punonjes)
    assert r.status_code == 409 and "2" in r.json()["gabim"]
    assert client.get(f"/api/produktet/{p['id']}", headers=menaxher).json()["stoku"] == 2


def test_shitjet_paralele_nuk_e_kalojne_stokun(client, menaxher, punonjes):
    # stoku 10, 20 shitje nga 1 copë njëkohësisht → saktësisht 10 kalojnë, stoku 0
    p = produkt_i_ri(client, menaxher, stoku=10)
    with ThreadPoolExecutor(8) as ex:
        kodet = list(ex.map(lambda _: client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 1},
                                                  headers=punonjes).status_code, range(20)))
    assert kodet.count(201) == 10 and kodet.count(409) == 10
    assert client.get(f"/api/produktet/{p['id']}", headers=menaxher).json()["stoku"] == 0


def test_produkti_me_shitje_nuk_fshihet(client, menaxher):
    # produkt me shitje → fshirja kthen 409 (çelësi i huaj e mbron historikun)
    p = produkt_i_ri(client, menaxher, stoku=1)
    client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 1}, headers=menaxher)
    assert client.delete(f"/api/produktet/{p['id']}", headers=menaxher).status_code == 409


def test_punonjesi_sheh_vetem_shitjet_e_veta(client, menaxher, punonjes):
    p = produkt_i_ri(client, menaxher, stoku=2)
    client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 1}, headers=menaxher)
    shitesit = {s["shitesi"] for s in client.get("/api/shitjet", headers=punonjes).json()}
    assert shitesit == {"punonjes"}
    assert "menaxher" in {s["shitesi"] for s in client.get("/api/shitjet", headers=menaxher).json()}


# ---------- Historiku i furnizimeve ----------

def test_historiku_i_furnizimeve(client, menaxher, admin, depoist, punonjes):
    produkt = produkt_i_ri(client, menaxher)
    url = f"/api/produktet/{produkt['id']}/furnizim"
    filtri = {"produkt_id": produkt["id"]}
    assert client.post(url, json={"sasia": 4}, headers=depoist).json()["stoku"] == 4
    assert client.post(url, json={"sasia": 6}, headers=menaxher).json()["stoku"] == 10
    assert client.post(url, json={"sasia": 0}, headers=depoist).status_code == 422

    for k in (menaxher, admin):
        r = client.get("/api/furnizimet", params=filtri, headers=k).json()
        assert r["totali"] == {"numri": 2, "njesite": 10}
        assert [(f["perdoruesi"], f["sasia"]) for f in r["furnizimet"]] == [("menaxher", 6), ("depoist", 4)]
        assert all(f["sku"] == produkt["sku"] and f["data"] for f in r["furnizimet"])
    veta = client.get("/api/furnizimet", params=filtri, headers=depoist).json()
    assert veta["totali"] == {"numri": 1, "njesite": 4}
    assert veta["furnizimet"][0]["perdoruesi"] == "depoist"
    assert client.get("/api/furnizimet", headers=punonjes).status_code == 403
    assert client.get("/api/furnizimet").status_code == 401
    assert client.delete(f"/api/produktet/{produkt['id']}", headers=admin).status_code == 409


def test_furnizimet_sipas_dates_dhe_faqes(client, menaxher):
    p = produkt_i_ri(client, menaxher)
    uid = client.get("/api/une", headers=menaxher).json()["id"]
    with lidhu() as conn:
        conn.execute("""INSERT INTO furnizimet (produkt_id, sasia, perdoruesi_id, data)
                        SELECT %s, 2, %s, timestamp '2026-12-01 23:59:09' + i * interval '1 second'
                        FROM generate_series(0, 51) AS i""", (p["id"], uid))
    # Nga 52 hyrje, e fundit bie në mesnatën e ditës tjetër.
    filtri = {"produkt_id": p["id"], "nga": "2026-12-01", "deri": "2026-12-01"}
    r = client.get("/api/furnizimet", params=filtri, headers=menaxher).json()
    assert r["totali"] == {"numri": 51, "njesite": 102} and len(r["furnizimet"]) == 50
    r2 = client.get("/api/furnizimet", params={**filtri, "faqja": 2}, headers=menaxher).json()
    assert len(r2["furnizimet"]) == 1 and r2["furnizimet"][0]["data"] < r["furnizimet"][-1]["data"]
    assert client.get("/api/furnizimet?nga=2026-12-02&deri=2026-12-01", headers=menaxher).status_code == 422


def test_furnizimi_anulohet_kur_deshton_historiku(client, menaxher, monkeypatch):
    p = produkt_i_ri(client, menaxher)
    # ID e panjohur → çelësi i huaj refuzon INSERT dhe zhbëhet edhe UPDATE i stokut.
    monkeypatch.setitem(app.dependency_overrides, FURNIZIMI, lambda: {"id": -1})
    url = f"/api/produktet/{p['id']}"
    assert client.post(url + "/furnizim", json={"sasia": 5}, headers=menaxher).status_code == 409
    assert client.get(url, headers=menaxher).json()["stoku"] == 0


# ---------- Alarmet (logjika e konsumatorit të Kafka-s) ----------

def test_alarmi_hapet_dhe_mbyllet(client, menaxher):
    # pragu 5: stoku 3 → alarm i hapur; stoku 13 → alarm i mbyllur
    p = produkt_i_ri(client, menaxher, stoku=3, pragu_min=5)
    with lidhu() as conn:
        assert kontrollo_stokun(conn, p["id"]) == "alarm i hapur"
        assert kontrollo_stokun(conn, p["id"]) == "alarmi ishte hapur"     # jo dy alarme
        client.post(f"/api/produktet/{p['id']}/furnizim", json={"sasia": 10}, headers=menaxher)
        assert kontrollo_stokun(conn, p["id"]) == "alarm i mbyllur"
    alarmi = [a for a in client.get("/api/alarmet", headers=menaxher).json() if a["produkt_id"] == p["id"]]
    assert len(alarmi) == 1 and alarmi[0]["mbyllur"] is not None


def test_rikontrolli_pa_mesazhe(client, menaxher, monkeypatch):
    p = produkt_i_ri(client, menaxher)
    # Simulo kalimin e 30 sekondave pa pritur në test.
    ora = Mock()
    ora.monotonic.side_effect = [0, 0, 30, 30]
    monkeypatch.setattr(consumer, "time", ora)
    kafka = Mock()
    kafka.poll.side_effect = [None, StopIteration]
    with lidhu() as conn:
        with pytest.raises(StopIteration):
            consumer.degjo(kafka, conn)
        assert kontrollo_stokun(conn, p["id"]) == "alarmi ishte hapur"


# ---------- Paneli ----------

def test_paneli_llogarit_totalin_dhe_perdor_cache(client, menaxher):
    # kategori e re, produkt 2.50 €, shitje 4 copë → të ardhurat 10.00, njësitë 4
    kat = client.post("/api/kategorite", json={"emri": "Kategori testuese"}, headers=menaxher).json()
    p = produkt_i_ri(client, menaxher, stoku=10, kategoria_id=kat["id"])
    client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 4}, headers=menaxher)
    r = client.get("/api/paneli", params={"kategoria_id": kat["id"]}, headers=menaxher).json()
    assert float(r["totali"]["te_ardhurat"]) == 10.0 and r["totali"]["njesite"] == 4 and not r["nga_cache"]
    r = client.get("/api/paneli", params={"kategoria_id": kat["id"]}, headers=menaxher).json()
    assert r["nga_cache"]                                                   # thirrja e dytë nga cache


def test_paneli_refuzon_periudhe_te_gabuar(client, menaxher):
    # nga > deri → 422
    r = client.get("/api/paneli", params={"nga": "2026-12-10", "deri": "2026-12-01"}, headers=menaxher)
    assert r.status_code == 422


def test_paneli_lexon_alarmet_edhe_me_cache(client, menaxher):
    p = produkt_i_ri(client, menaxher)
    with lidhu() as conn:
        kontrollo_stokun(conn, p["id"])
        para = client.get("/api/paneli", headers=menaxher).json()
        client.post(f"/api/produktet/{p['id']}/furnizim", json={"sasia": 20}, headers=menaxher)
        kontrollo_stokun(conn, p["id"])
        pas = client.get("/api/paneli", headers=menaxher).json()
    assert pas["nga_cache"] and pas["alarme_te_hapura"] == para["alarme_te_hapura"] - 1
    assert client.get("/api/alarmet/numri", headers=menaxher).json()["numri"] == pas["alarme_te_hapura"]


def test_rekomandimi(client, menaxher):
    p = produkt_i_ri(client, menaxher, pragu_min=10, stoku=20)
    with lidhu() as conn:
        conn.execute("INSERT INTO parashikimet (produkt_id, sasia_28, klasa_abc) VALUES (%s, 40.2, 'A')", (p["id"],))
    r = client.get("/api/parashikimet", headers=menaxher).json()["produktet"]
    assert next(x for x in r if x["sku"] == p["sku"])["rekomandimi"] == 31
    client.post(f"/api/produktet/{p['id']}/furnizim", json={"sasia": 80}, headers=menaxher)
    r = client.get("/api/parashikimet", headers=menaxher).json()["produktet"]
    assert next(x for x in r if x["sku"] == p["sku"])["rekomandimi"] == 0


def test_porosite_me_stokun_aktual(client, menaxher):
    p = produkt_i_ri(client, menaxher, pragu_min=5)
    tjeter = produkt_i_ri(client, menaxher, pragu_min=5)
    with lidhu() as conn:
        conn.execute("""INSERT INTO parashikimet (produkt_id, sasia_28, klasa_abc)
                        VALUES (%s, 30, 'A'), (%s, 20, 'B')""", (p["id"], tjeter["id"]))

    def porosite():
        r = client.get("/api/parashikimet", headers=menaxher).json()["produktet"]
        return [x["rekomandimi"] for x in r if x["sku"] in (p["sku"], tjeter["sku"])]

    url = f"/api/produktet/{p['id']}"
    assert porosite() == [35, 25]
    client.post(url + "/furnizim", json={"sasia": 20}, headers=menaxher)
    assert porosite() == [25, 15]
    client.post("/api/shitjet", json={"produkt_id": p["id"], "sasia": 4}, headers=menaxher)
    assert porosite() == [25, 19]
    client.put(url, json={**p, "pragu_min": 15}, headers=menaxher)
    assert porosite() == [29, 25]


# ---------- Stoku, furnitorët dhe faturat ----------

def test_stoku_ne_panel(client, menaxher):
    p = produkt_i_ri(client, menaxher, cmimi="1.25")
    para = client.get("/api/paneli", headers=menaxher).json()["stoku"]
    client.post(f"/api/produktet/{p['id']}/furnizim", json={"sasia": 8}, headers=menaxher)
    pas = client.get("/api/paneli", headers=menaxher).json()["stoku"]
    assert pas["produkte"] == para["produkte"]
    assert pas["jashte"] == para["jashte"] - 1
    assert pas["njesite"] == para["njesite"] + 8
    assert Decimal(str(pas["vlera"])) == Decimal(str(para["vlera"])) + 10
    assert sum(k["njesite"] for k in pas["kategorite"]) == pas["njesite"]
    produktet = client.get("/api/produktet", headers=menaxher).json()
    assert len(produktet) == pas["produkte"]
    assert pas["jashte"] == sum(r["stoku"] == 0 for r in produktet)
    assert Decimal(str(pas["vlera"])) == sum(r["stoku"] * Decimal(str(r["cmimi"])) for r in produktet)


FURNITOR = {"emri": "Firma Test", "email": "Test@firma.example", "telefoni": "+383 44 000 999", "adresa": "Prishtinë"}


def test_crud_furnitoret_dhe_rolet(client, admin, menaxher, depoist, punonjes):
    url = "/api/furnitoret"
    r = client.post(url, headers=menaxher, json=FURNITOR)
    assert r.status_code == 201 and r.json()["email"] == "test@firma.example"
    lidhja = f"{url}/{r.json()['id']}"
    assert client.post(url, headers=admin, json=FURNITOR).status_code == 409
    assert client.get(url, headers=punonjes).status_code == 403
    assert all(set(f) == {"id", "emri"} for f in client.get(url, headers=depoist).json())
    assert client.post(url, headers=depoist, json=FURNITOR).status_code == 403
    assert client.put(lidhja, headers=depoist, json=FURNITOR).status_code == 403
    assert client.delete(lidhja, headers=depoist).status_code == 403
    ndryshimi = client.put(lidhja, headers=admin, json={**FURNITOR, "emri": "Emër i ndryshuar"})
    assert ndryshimi.json()["emri"] == "Emër i ndryshuar"
    assert client.delete(lidhja, headers=menaxher).status_code == 204
    assert client.delete(lidhja, headers=menaxher).status_code == 404


def test_validimi_i_furnitorit(client, menaxher):
    for fusha, vlera in [("emri", "  "), ("email", "pa-adrese"), ("telefoni", "123"), ("adresa", "")]:
        r = client.post("/api/furnitoret", headers=menaxher, json={**FURNITOR, fusha: vlera})
        assert r.status_code == 422 and fusha in r.json()["fushat"]


def test_furnizimi_me_furnitor(client, menaxher, depoist):
    f = client.post("/api/furnitoret", headers=menaxher, json={**FURNITOR, "email": "tjeter@firma.example"}).json()
    p = produkt_i_ri(client, menaxher)
    url = f"/api/produktet/{p['id']}/furnizim"
    assert client.post(url, json={"sasia": 2, "furnitor_id": 999999}, headers=depoist).status_code == 409
    r = client.post(url, json={"sasia": 4, "furnitor_id": f["id"]}, headers=depoist)
    assert r.json()["stoku"] == 4
    hyrjet = client.get("/api/furnizimet", params={"furnitor_id": f["id"]}, headers=menaxher).json()
    assert hyrjet["totali"]["njesite"] == 4 and hyrjet["furnizimet"][0]["furnitori"] == f["emri"]
    assert client.delete(f"/api/furnitoret/{f['id']}", headers=menaxher).status_code == 409


def test_shitja_me_disa_artikuj(client, menaxher, punonjes, monkeypatch):
    kat = client.post("/api/kategorite", json={"emri": "Faturat test"}, headers=menaxher).json()["id"]
    a = produkt_i_ri(client, menaxher, stoku=2, kategoria_id=kat, cmimi="0.85")
    b = produkt_i_ri(client, menaxher, stoku=5, kategoria_id=kat, cmimi="1.15")
    dergo = Mock()
    monkeypatch.setattr("app.kafka_ngjarjet.dergo", dergo)
    artikujt = [{"produkt_id": b["id"], "sasia": 3}, {"produkt_id": a["id"], "sasia": 2}]
    r = client.post("/api/shitjet", json={"artikujt": artikujt}, headers=punonjes)
    assert r.status_code == 201 and r.json()["totali"] == 5.15
    fatura = r.json()["fatura"]
    historia = client.get("/api/shitjet", headers=punonjes).json()
    assert {h["sku"] for h in historia if h["fatura"] == fatura} == {a["sku"], b["sku"]}
    assert dergo.call_count == 2
    dergo.assert_any_call("shitje", a["id"], 2, 0)
    dergo.assert_any_call("shitje", b["id"], 3, 2)
    paneli = client.get("/api/paneli", params={"kategoria_id": kat}, headers=menaxher).json()
    assert paneli["totali"] == {"faturat": 1, "njesite": 5, "te_ardhurat": 5.15}


def test_fatura_anulohet_e_tera(client, menaxher, monkeypatch):
    a = produkt_i_ri(client, menaxher, stoku=5)
    b = produkt_i_ri(client, menaxher, stoku=1)
    dergo = Mock()
    monkeypatch.setattr("app.kafka_ngjarjet.dergo", dergo)
    artikull = {"produkt_id": a["id"], "sasia": 2}
    for artikujt, kodi in [
        ([], 422), ([artikull, artikull], 422), ([artikull, {"produkt_id": b["id"], "sasia": 2}], 409),
        ([artikull, {"produkt_id": 999999, "sasia": 1}], 404),
    ]:
        r = client.post("/api/shitjet", json={"artikujt": artikujt}, headers=menaxher)
        assert r.status_code == kodi
    dergo.assert_not_called()
    assert client.get(f"/api/produktet/{a['id']}", headers=menaxher).json()["stoku"] == 5
    with lidhu() as conn:
        assert not conn.execute("SELECT id FROM shitjet WHERE produkt_id IN (%s, %s)", (a["id"], b["id"])).fetchone()


def lexo_csv(client, emri, koka, **filtrat):
    r = client.get("/api/" + emri, headers=koka, params={"eksporto": True, **filtrat})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert f'{emri}.csv' in r.headers["content-disposition"]
    return list(csv.DictReader(StringIO(r.content.decode("utf-8-sig"))))


def test_csv_produktet(client, menaxher):
    p = produkt_i_ri(client, menaxher, stoku=4, emri='=Test, "Çaj"')
    r = lexo_csv(client, "produktet", menaxher, kerko=p["sku"])
    assert len(r) == 1 and r[0]["Produkti"] == "'" + p["emri"]
    assert Decimal(r[0]["Vlera e stokut (EUR)"]) == 10


def test_csv_furnizimet(client, menaxher, depoist, punonjes):
    p = produkt_i_ri(client, menaxher, stoku=1)
    f = client.get("/api/furnitoret", headers=depoist).json()[0]
    client.post(f"/api/produktet/{p['id']}/furnizim", headers=depoist, json={"sasia": 3, "furnitor_id": f["id"]})
    r = lexo_csv(client, "furnizimet", depoist, produkt_id=p["id"])
    assert len(r) == 1 and r[0]["Furnitori"] == f["emri"] and r[0]["Sasia"] == "3"
    assert len(lexo_csv(client, "furnizimet", menaxher, produkt_id=p["id"])) == 2
    assert client.get("/api/furnizimet?eksporto=true", headers=punonjes).status_code == 403


def test_csv_shitjet(client, menaxher, punonjes, depoist):
    p = produkt_i_ri(client, menaxher, stoku=55)
    for _ in range(51):
        r = client.post("/api/shitjet", headers=menaxher, json={"produkt_id": p["id"], "sasia": 1})
        assert r.status_code == 201
    assert len([s for s in client.get("/api/shitjet", headers=menaxher).json() if s["sku"] == p["sku"]]) == 50
    assert len([s for s in lexo_csv(client, "shitjet", menaxher) if s["SKU"] == p["sku"]]) == 51
    assert all(s["Shitësi"] == "punonjes" for s in lexo_csv(client, "shitjet", punonjes))
    assert client.get("/api/shitjet?eksporto=true", headers=depoist).status_code == 403
