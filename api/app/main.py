"""API-ja REST (FastAPI). Dokumentacioni interaktiv: http://localhost:8080/docs

Çdo pyetje SQL është e parametrizuar (%s): vlerat e përdoruesit nuk bashkohen kurrë me tekstin e SQL-it,
prandaj SQL Injection nuk është i mundur.
"""
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import kafka_ngjarjet
from app.auth import (ADMIN, DEPOIST, MENAXHER, PUNONJES, hash_fjalekalimi, kontrollo_fjalekalimin, krijo_token,
                      lejo, perdoruesi_aktual, sekreti)
from app.db import get_db, krijo_skemen, pool
from app.schemas import Furnizimi, Hyrja, Kategoria, PerdoruesiRi, Produkti, Shitja

log = logging.getLogger("api")


@asynccontextmanager
async def jeta(app: FastAPI):
    sekreti()           # ndalet menjëherë nëse JWT_SECRET mungon
    pool.open(wait=True, timeout=60)
    krijo_skemen()
    yield
    pool.close()


app = FastAPI(title="StockFlow API", lifespan=jeta)

# Kush çfarë mund të bëjë (matrica e privilegjeve)
MENAXHIMI = lejo(ADMIN, MENAXHER)                   # produktet, paneli, analizat
FURNIZIMI = lejo(ADMIN, MENAXHER, DEPOIST)          # pranimi i mallit në depo
SHITJA = lejo(ADMIN, MENAXHER, PUNONJES)            # regjistrimi i shitjeve
VETEM_ADMINI = lejo(ADMIN)                          # përdoruesit


# ---------- Trajtimi i gabimeve: mesazhe të qarta, pa detaje të brendshme ----------

@app.exception_handler(HTTPException)
async def gabim_http(_: Request, e: HTTPException):
    return JSONResponse({"gabim": e.detail}, status_code=e.status_code)


@app.exception_handler(RequestValidationError)
async def gabim_validimi(_: Request, e: RequestValidationError):
    fushat = {".".join(str(x) for x in g["loc"][1:]): g["msg"] for g in e.errors()}
    return JSONResponse({"gabim": "Të dhëna të pavlefshme", "fushat": fushat}, status_code=422)


@app.exception_handler(psycopg.errors.UniqueViolation)
async def gabim_dyfishim(_: Request, e):
    return JSONResponse({"gabim": "Ekziston tashmë një rekord me këtë vlerë"}, status_code=409)


@app.exception_handler(psycopg.errors.ForeignKeyViolation)
async def gabim_lidhje(_: Request, e):
    return JSONResponse({"gabim": "Rekordi lidhet me të dhëna të tjera (p.sh. shitje) ose referenca nuk ekziston"},
                        status_code=409)


@app.exception_handler(Exception)
async def gabim_i_papritur(_: Request, e: Exception):
    log.exception("gabim i papritur")       # detajet vetëm në log, jo te përdoruesi
    return JSONResponse({"gabim": "Gabim i brendshëm i serverit"}, status_code=500)


# ---------- Kyçja ----------

@app.get("/api/shendeti")
def shendeti(db=Depends(get_db)):
    db.execute("SELECT 1")
    return {"statusi": "ok"}


@app.post("/api/hyrje")
def hyrje(t: Hyrja, db=Depends(get_db)):
    p = db.execute("SELECT * FROM perdoruesit WHERE username = %s", (t.username,)).fetchone()
    if p is None or not kontrollo_fjalekalimin(t.password, p["password_hash"]):
        raise HTTPException(401, "Emri ose fjalëkalimi është i gabuar")    # i njëjti mesazh në të dy rastet
    return {"token": krijo_token(p), "username": p["username"], "roli": p["roli"]}


@app.get("/api/une")
def une(p=Depends(perdoruesi_aktual)):
    return p


# ---------- Kategoritë dhe produktet (CRUD) ----------

@app.get("/api/kategorite")
def kategorite(db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    return db.execute("SELECT * FROM kategorite ORDER BY emri").fetchall()


@app.post("/api/kategorite", status_code=201)
def shto_kategori(k: Kategoria, db=Depends(get_db), _=Depends(MENAXHIMI)):
    return db.execute("INSERT INTO kategorite (emri) VALUES (%s) RETURNING *", (k.emri.strip(),)).fetchone()


PRODUKTET_SQL = """
    SELECT p.*, k.emri AS kategoria, (a.id IS NOT NULL) AS ka_alarm
    FROM produktet p
    JOIN kategorite k ON k.id = p.kategoria_id
    LEFT JOIN alarmet a ON a.produkt_id = p.id AND a.mbyllur IS NULL
"""


@app.get("/api/produktet")
def produktet(kerko: str = "", kategoria_id: int | None = None, db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    return db.execute(PRODUKTET_SQL + """
        WHERE (p.emri ILIKE %(kerko)s OR p.sku ILIKE %(kerko)s)
          AND (%(kat)s::int IS NULL OR p.kategoria_id = %(kat)s)
        ORDER BY p.sku""", {"kerko": f"%{kerko}%", "kat": kategoria_id}).fetchall()


def gjej_produktin(db, produkt_id: int) -> dict:
    p = db.execute(PRODUKTET_SQL + " WHERE p.id = %s", (produkt_id,)).fetchone()
    if p is None:
        raise HTTPException(404, "Produkti nuk u gjet")
    return p


@app.get("/api/produktet/{produkt_id}")
def produkti(produkt_id: int, db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    return gjej_produktin(db, produkt_id)


@app.post("/api/produktet", status_code=201)
def shto_produkt(p: Produkti, db=Depends(get_db), _=Depends(MENAXHIMI)):
    r = db.execute("""INSERT INTO produktet (sku, emri, kategoria_id, cmimi, pragu_min)
                      VALUES (%(sku)s, %(emri)s, %(kategoria_id)s, %(cmimi)s, %(pragu_min)s) RETURNING id""",
                   p.model_dump()).fetchone()
    db.commit()     # ngjarja dërgohet vetëm pasi produkti është ruajtur
    kafka_ngjarjet.dergo("produkt_i_ri", r["id"], 0, 0)       # stoku 0 → alarm
    return gjej_produktin(db, r["id"])


@app.put("/api/produktet/{produkt_id}")
def ndrysho_produkt(produkt_id: int, p: Produkti, db=Depends(get_db), _=Depends(MENAXHIMI)):
    """Stoku nuk ndryshohet këtu: vetëm me furnizim ose shitje, që çdo ndryshim të ketë arsye."""
    gjej_produktin(db, produkt_id)
    db.execute("""UPDATE produktet SET sku = %(sku)s, emri = %(emri)s, kategoria_id = %(kategoria_id)s,
                                       cmimi = %(cmimi)s, pragu_min = %(pragu_min)s
                  WHERE id = %(id)s""", {**p.model_dump(), "id": produkt_id})
    db.commit()
    kafka_ngjarjet.dergo("ndryshim", produkt_id, 0, 0)         # pragu mund të ketë ndryshuar
    return gjej_produktin(db, produkt_id)


@app.delete("/api/produktet/{produkt_id}", status_code=204)
def fshij_produkt(produkt_id: int, db=Depends(get_db), _=Depends(MENAXHIMI)):
    gjej_produktin(db, produkt_id)
    db.execute("DELETE FROM produktet WHERE id = %s", (produkt_id,))   # dështon me 409 nëse ka shitje


@app.post("/api/produktet/{produkt_id}/furnizim")
def furnizim(produkt_id: int, f: Furnizimi, db=Depends(get_db), _=Depends(FURNIZIMI)):
    r = db.execute("UPDATE produktet SET stoku = stoku + %s WHERE id = %s RETURNING stoku",
                   (f.sasia, produkt_id)).fetchone()
    if r is None:
        raise HTTPException(404, "Produkti nuk u gjet")
    db.commit()
    kafka_ngjarjet.dergo("furnizim", produkt_id, f.sasia, r["stoku"])
    return gjej_produktin(db, produkt_id)


# ---------- Shitjet ----------

@app.post("/api/shitjet", status_code=201)
def shit(s: Shitja, db=Depends(get_db), p=Depends(SHITJA)):
    # Një UPDATE i vetëm me kusht "stoku >= sasia": edhe me shumë shitje njëkohësisht stoku nuk bëhet negativ.
    r = db.execute("""UPDATE produktet SET stoku = stoku - %(sasia)s
                      WHERE id = %(id)s AND stoku >= %(sasia)s RETURNING stoku, cmimi""",
                   {"sasia": s.sasia, "id": s.produkt_id}).fetchone()
    if r is None:
        produkti = gjej_produktin(db, s.produkt_id)
        raise HTTPException(409, f"Stok i pamjaftueshëm: në stok janë vetëm {produkti['stoku']} copë")
    shitja = db.execute("""INSERT INTO shitjet (fatura, produkt_id, sasia, cmimi, burimi, perdoruesi_id)
                           VALUES (%s, %s, %s, %s, 'aplikacioni', %s) RETURNING *""",
                        (f"APP-{uuid.uuid4().hex[:10]}", s.produkt_id, s.sasia, r["cmimi"], p["id"])).fetchone()
    db.commit()     # së pari ruhet shitja, pastaj njoftohet Kafka
    kafka_ngjarjet.dergo("shitje", s.produkt_id, s.sasia, r["stoku"])
    CACHE.clear()
    return shitja


@app.get("/api/shitjet")
def shitjet(db=Depends(get_db), p=Depends(SHITJA)):
    """Punonjësi sheh vetëm shitjet e veta; admini dhe menaxheri shohin të gjitha."""
    vetem_te_mijat = p["roli"] == PUNONJES
    return db.execute("""
        SELECT s.id, s.fatura, s.data, s.sasia, s.cmimi, s.sasia * s.cmimi AS vlera, s.burimi,
               pr.sku, pr.emri AS produkti, u.username AS shitesi
        FROM shitjet s
        JOIN produktet pr ON pr.id = s.produkt_id
        LEFT JOIN perdoruesit u ON u.id = s.perdoruesi_id
        WHERE (NOT %(vetem)s OR s.perdoruesi_id = %(uid)s)
        ORDER BY s.data DESC, s.id DESC LIMIT 50""", {"vetem": vetem_te_mijat, "uid": p["id"]}).fetchall()


# ---------- Alarmet (krijohen nga konsumatori i Kafka-s) ----------

@app.get("/api/alarmet")
def alarmet(db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    return db.execute("""
        SELECT a.*, p.sku, p.emri, p.stoku AS stoku_tani, p.pragu_min
        FROM alarmet a JOIN produktet p ON p.id = a.produkt_id
        ORDER BY a.mbyllur IS NOT NULL, a.hapur DESC LIMIT 100""").fetchall()


# ---------- Paneli: agregime me filtra + cache ----------

CACHE: dict = {}        # {çelësi: (koha, rezultati)}
CACHE_SEKONDA = 60


@app.get("/api/paneli")
def paneli(nga: date | None = None, deri: date | None = None, kategoria_id: int | None = None,
           db=Depends(get_db), _=Depends(MENAXHIMI)):
    deri = deri or date.today()
    nga = nga or deri - timedelta(days=29)
    if nga > deri:
        raise HTTPException(422, "Data 'nga' duhet të jetë para datës 'deri'")
    celesi = (nga, deri, kategoria_id)
    if celesi in CACHE and time.time() - CACHE[celesi][0] < CACHE_SEKONDA:
        return {**CACHE[celesi][1], "nga_cache": True}

    fillimi = time.perf_counter()
    filtri = """FROM shitjet s JOIN produktet p ON p.id = s.produkt_id JOIN kategorite k ON k.id = p.kategoria_id
                WHERE s.data >= %(nga)s AND s.data < %(deri)s::date + 1
                  AND (%(kat)s::int IS NULL OR p.kategoria_id = %(kat)s)"""
    v = {"nga": nga, "deri": deri, "kat": kategoria_id}
    rezultati = {
        "totali": db.execute(f"""SELECT COALESCE(SUM(s.sasia * s.cmimi), 0) AS te_ardhurat,
                                        COALESCE(SUM(s.sasia), 0) AS njesite,
                                        COUNT(DISTINCT s.fatura) AS faturat {filtri}""", v).fetchone(),
        "ditet": db.execute(f"""SELECT s.data::date AS dita, SUM(s.sasia * s.cmimi) AS te_ardhurat
                                {filtri} GROUP BY 1 ORDER BY 1""", v).fetchall(),
        "kategorite": db.execute(f"""SELECT k.emri, SUM(s.sasia * s.cmimi) AS te_ardhurat
                                     {filtri} GROUP BY 1 ORDER BY 2 DESC""", v).fetchall(),
        "top_produktet": db.execute(f"""SELECT p.emri, SUM(s.sasia) AS njesite, SUM(s.sasia * s.cmimi) AS te_ardhurat
                                        {filtri} GROUP BY 1 ORDER BY 3 DESC LIMIT 10""", v).fetchall(),
        "alarme_te_hapura": db.execute("SELECT COUNT(*) AS n FROM alarmet WHERE mbyllur IS NULL").fetchone()["n"],
        "ms": round((time.perf_counter() - fillimi) * 1000, 1),
    }
    CACHE[celesi] = (time.time(), rezultati)
    return {**rezultati, "nga_cache": False}


# ---------- Rezultatet e Spark-ut dhe ML-së ----------

@app.get("/api/parashikimet")
def parashikimet(db=Depends(get_db), _=Depends(MENAXHIMI)):
    return {
        "produktet": db.execute("""
            SELECT p.sku, p.emri, p.stoku, p.pragu_min, f.sasia_28, f.rekomandimi, f.klasa_abc, f.krijuar
            FROM parashikimet f JOIN produktet p ON p.id = f.produkt_id
            ORDER BY f.rekomandimi DESC, f.sasia_28 DESC""").fetchall(),
        "bashke_blihen": db.execute("""
            SELECT a.emri AS produkti_a, b.emri AS produkti_b, r.besueshmeria, r.lift
            FROM bashke_blihen r JOIN produktet a ON a.id = r.produkti_a JOIN produktet b ON b.id = r.produkti_b
            ORDER BY r.lift DESC""").fetchall(),
        "modeli": db.execute("SELECT rezultati, koha FROM ekzekutimet WHERE lloji = 'ml' ORDER BY id DESC LIMIT 1")
                    .fetchone(),
    }


@app.get("/api/importet")
def importet(db=Depends(get_db), _=Depends(MENAXHIMI)):
    return {
        "ekzekutimet": db.execute("SELECT * FROM ekzekutimet WHERE lloji = 'etl' ORDER BY id DESC LIMIT 10").fetchall(),
        "refuzimet": db.execute("SELECT * FROM refuzimet ORDER BY id DESC LIMIT 30").fetchall(),
    }


# ---------- Përdoruesit (vetëm admini) ----------

@app.get("/api/perdoruesit")
def perdoruesit(db=Depends(get_db), _=Depends(VETEM_ADMINI)):
    return db.execute("SELECT id, username, roli FROM perdoruesit ORDER BY id").fetchall()   # pa password_hash


@app.post("/api/perdoruesit", status_code=201)
def shto_perdorues(u: PerdoruesiRi, db=Depends(get_db), _=Depends(VETEM_ADMINI)):
    return db.execute("""INSERT INTO perdoruesit (username, password_hash, roli) VALUES (%s, %s, %s)
                         RETURNING id, username, roli""", (u.username, hash_fjalekalimi(u.password), u.roli)).fetchone()


@app.delete("/api/perdoruesit/{perdorues_id}", status_code=204)
def fshij_perdorues(perdorues_id: int, db=Depends(get_db), admini=Depends(VETEM_ADMINI)):
    if perdorues_id == admini["id"]:
        raise HTTPException(400, "Nuk mund ta fshini llogarinë tuaj")
    if db.execute("DELETE FROM perdoruesit WHERE id = %s", (perdorues_id,)).rowcount == 0:
        raise HTTPException(404, "Përdoruesi nuk u gjet")      # me shitje → 409 (çelësi i huaj)


# Ndërfaqja (HTML/JS) shërbehet nga e njëjta API. Duhet të jetë e fundit, pas rrugëve /api.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
