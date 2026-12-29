import time
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException

from app.auth import MENAXHIMI, perdoruesi_aktual
from app.db import get_db


router = APIRouter(tags=["Raportet dhe alarmet"])


# ---------- Alarmet (krijohen nga konsumatori i Kafka-s) ----------

@router.get("/alarmet")
def alarmet(db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    return db.execute("""
        SELECT a.*, p.sku, p.emri, p.stoku AS stoku_tani, p.pragu_min
        FROM alarmet a JOIN produktet p ON p.id = a.produkt_id
        ORDER BY a.mbyllur IS NOT NULL, a.hapur DESC LIMIT 100""").fetchall()


def numero_alarmet(db):
    return db.execute("SELECT COUNT(*) AS n FROM alarmet WHERE mbyllur IS NULL").fetchone()["n"]


@router.get("/alarmet/numri")
def numri_i_alarmeve(db=Depends(get_db), _=Depends(MENAXHIMI)):
    """Rifresko vetëm treguesin e panelit ndërsa konsumatori përpunon ngjarjet."""
    return {"numri": numero_alarmet(db)}


# ---------- Paneli: agregime me filtra + cache ----------

CACHE: dict = {}        # {çelësi: (koha, rezultati)}
CACHE_SEKONDA = 60


def pastro_cache():
    CACHE.clear()


@router.get("/paneli")
def paneli(nga: date | None = None, deri: date | None = None, kategoria_id: int | None = None,
           db=Depends(get_db), _=Depends(MENAXHIMI)):
    deri = deri or date.today()
    nga = nga or deri - timedelta(days=29)
    if nga > deri:
        raise HTTPException(422, "Data 'nga' duhet të jetë para datës 'deri'")
    fillimi = time.perf_counter()
    celesi = (nga, deri, kategoria_id)
    ruajtur = CACHE.get(celesi)
    nga_cache = ruajtur is not None and time.monotonic() - ruajtur[0] < CACHE_SEKONDA
    if nga_cache:
        shitjet = ruajtur[1]
    else:
        shitjet = statistikat_e_shitjeve(db, nga, deri, kategoria_id)
        CACHE[celesi] = (time.monotonic(), shitjet)

    # Konsumatori i Kafka-s i përditëson alarmet pavarësisht nga shitjet në cache.
    return {**shitjet, "stoku": gjendja_e_stokut(db), "alarme_te_hapura": numero_alarmet(db), "nga_cache": nga_cache,
            "ms": round((time.perf_counter() - fillimi) * 1000, 1)}


def gjendja_e_stokut(db):
    """Gjendja e tanishme e të gjitha produkteve, pavarësisht periudhës së shitjeve."""
    totali = db.execute("""
        SELECT COUNT(*) AS produkte, COALESCE(SUM(stoku), 0) AS njesite,
               COALESCE(SUM(stoku * cmimi), 0) AS vlera, COUNT(*) FILTER (WHERE stoku = 0) AS jashte
        FROM produktet""").fetchone()
    kategorite = db.execute("""
        SELECT k.emri, COALESCE(SUM(p.stoku), 0) AS njesite
        FROM kategorite k LEFT JOIN produktet p ON p.kategoria_id = k.id
        GROUP BY k.id ORDER BY njesite DESC, k.emri""").fetchall()
    return {**totali, "kategorite": kategorite}


def statistikat_e_shitjeve(db, nga, deri, kategoria_id):
    filtri = """FROM shitjet s JOIN produktet p ON p.id = s.produkt_id JOIN kategorite k ON k.id = p.kategoria_id
                WHERE s.data >= %(nga)s AND s.data < %(deri)s::date + 1
                  AND (%(kat)s::int IS NULL OR p.kategoria_id = %(kat)s)"""
    v = {"nga": nga, "deri": deri, "kat": kategoria_id}
    return {
        "totali": db.execute(f"""SELECT COALESCE(SUM(s.sasia * s.cmimi), 0) AS te_ardhurat,
                                        COALESCE(SUM(s.sasia), 0) AS njesite,
                                        COUNT(DISTINCT s.fatura) AS faturat {filtri}""", v).fetchone(),
        "ditet": db.execute(f"""SELECT s.data::date AS dita, SUM(s.sasia * s.cmimi) AS te_ardhurat
                                {filtri} GROUP BY 1 ORDER BY 1""", v).fetchall(),
        "kategorite": db.execute(f"""SELECT k.emri, SUM(s.sasia * s.cmimi) AS te_ardhurat
                                     {filtri} GROUP BY 1 ORDER BY 2 DESC""", v).fetchall(),
        "top_produktet": db.execute(f"""SELECT p.emri, SUM(s.sasia) AS njesite, SUM(s.sasia * s.cmimi) AS te_ardhurat
                                        {filtri} GROUP BY p.id ORDER BY 3 DESC LIMIT 10""", v).fetchall(),
    }


# ---------- Rezultatet e Spark-ut dhe ML-së ----------

@router.get("/parashikimet")
def parashikimet(db=Depends(get_db), _=Depends(MENAXHIMI)):
    """Modeli jep kërkesën për 28 ditë. Porosia varet nga stoku dhe pragu i tanishëm."""
    return {
        "produktet": db.execute("""
            SELECT p.sku, p.emri, p.stoku, p.pragu_min, f.sasia_28, f.klasa_abc, f.krijuar,
                   GREATEST(0, CEIL(f.sasia_28 + p.pragu_min - p.stoku))::bigint AS rekomandimi
            FROM parashikimet f JOIN produktet p ON p.id = f.produkt_id
            ORDER BY rekomandimi DESC, f.sasia_28 DESC, p.sku""").fetchall(),
        "bashke_blihen": db.execute("""
            SELECT a.emri AS produkti_a, b.emri AS produkti_b, r.besueshmeria, r.lift
            FROM bashke_blihen r JOIN produktet a ON a.id = r.produkti_a JOIN produktet b ON b.id = r.produkti_b
            ORDER BY r.lift DESC""").fetchall(),
        "modeli": db.execute("SELECT rezultati, koha FROM ekzekutimet WHERE lloji = 'ml' ORDER BY id DESC LIMIT 1")
                    .fetchone(),
    }


@router.get("/importet")
def importet(db=Depends(get_db), _=Depends(MENAXHIMI)):
    return {
        "ekzekutimet": db.execute("SELECT * FROM ekzekutimet WHERE lloji = 'etl' ORDER BY id DESC LIMIT 10").fetchall(),
        "refuzimet": db.execute("SELECT * FROM refuzimet ORDER BY id DESC LIMIT 30").fetchall(),
    }
