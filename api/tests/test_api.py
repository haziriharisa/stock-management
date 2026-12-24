"""Testet e API-së mbi një bazë PostgreSQL testuese (e zbrazur në fillim).

Nisja: docker compose -f docker-compose.test.yml run --rm api-teste
Çdo test ka në koment: hyrjen → rezultatin e pritur.
"""
import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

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
