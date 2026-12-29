from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app import kafka_ngjarjet
from app.auth import DEPOIST, FURNIZIMI, MENAXHIMI, perdoruesi_aktual
from app.db import get_db
from app.eksporti import eksporto_csv
from app.routes.raportet import pastro_cache
from app.schemas import Furnizimi, Kategoria, Produkti


router = APIRouter(tags=["Produktet dhe furnizimet"])


# ---------- Kategoritë dhe produktet (CRUD) ----------

@router.get("/kategorite")
def kategorite(db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    return db.execute("SELECT * FROM kategorite ORDER BY emri").fetchall()


@router.post("/kategorite", status_code=201)
def shto_kategori(k: Kategoria, db=Depends(get_db), _=Depends(MENAXHIMI)):
    return db.execute("INSERT INTO kategorite (emri) VALUES (%s) RETURNING *", (k.emri.strip(),)).fetchone()


PRODUKTET_SQL = """
    SELECT p.*, k.emri AS kategoria, (a.id IS NOT NULL) AS ka_alarm
    FROM produktet p
    JOIN kategorite k ON k.id = p.kategoria_id
    LEFT JOIN alarmet a ON a.produkt_id = p.id AND a.mbyllur IS NULL
"""


@router.get("/produktet")
def produktet(kerko: str = "", kategoria_id: int | None = None, eksporto: bool = False,
              db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    rreshtat = db.execute(PRODUKTET_SQL + """
        WHERE (strpos(lower(p.emri), lower(%(kerko)s)) > 0 OR strpos(lower(p.sku), lower(%(kerko)s)) > 0)
          AND (%(kat)s::int IS NULL OR p.kategoria_id = %(kat)s)
        ORDER BY p.sku""", {"kerko": kerko, "kat": kategoria_id})
    if eksporto:
        kolonat = {"sku": "SKU", "emri": "Produkti", "kategoria": "Kategoria", "cmimi": "Çmimi (EUR)",
                   "stoku": "Stoku", "pragu_min": "Pragu minimal", "vlera": "Vlera e stokut (EUR)"}
        return eksporto_csv("produktet", kolonat, ({**r, "vlera": r["stoku"] * r["cmimi"]} for r in rreshtat))
    return rreshtat.fetchall()


def gjej_produktin(db, produkt_id: int) -> dict:
    p = db.execute(PRODUKTET_SQL + " WHERE p.id = %s", (produkt_id,)).fetchone()
    if p is None:
        raise HTTPException(404, "Produkti nuk u gjet")
    return p


@router.get("/produktet/{produkt_id}")
def produkti(produkt_id: int, db=Depends(get_db), _=Depends(perdoruesi_aktual)):
    return gjej_produktin(db, produkt_id)


@router.post("/produktet", status_code=201)
def shto_produkt(p: Produkti, db=Depends(get_db), _=Depends(MENAXHIMI)):
    r = db.execute("""INSERT INTO produktet (sku, emri, kategoria_id, cmimi, pragu_min)
                      VALUES (%(sku)s, %(emri)s, %(kategoria_id)s, %(cmimi)s, %(pragu_min)s) RETURNING id""",
                   p.model_dump()).fetchone()
    db.commit()     # ngjarja dërgohet vetëm pasi produkti është ruajtur
    kafka_ngjarjet.dergo("produkt_i_ri", r["id"], 0, 0)       # stoku 0 → alarm
    return gjej_produktin(db, r["id"])


@router.put("/produktet/{produkt_id}")
def ndrysho_produkt(produkt_id: int, p: Produkti, db=Depends(get_db), _=Depends(MENAXHIMI)):
    """Stoku nuk ndryshohet këtu: vetëm me furnizim ose shitje, që çdo ndryshim të ketë arsye."""
    gjej_produktin(db, produkt_id)
    db.execute("""UPDATE produktet SET sku = %(sku)s, emri = %(emri)s, kategoria_id = %(kategoria_id)s,
                                       cmimi = %(cmimi)s, pragu_min = %(pragu_min)s
                  WHERE id = %(id)s""", {**p.model_dump(), "id": produkt_id})
    db.commit()
    pastro_cache()     # emri ose kategoria mund të ketë ndryshuar në raporte
    kafka_ngjarjet.dergo("ndryshim", produkt_id, 0, 0)         # pragu mund të ketë ndryshuar
    return gjej_produktin(db, produkt_id)


@router.delete("/produktet/{produkt_id}", status_code=204)
def fshij_produkt(produkt_id: int, db=Depends(get_db), _=Depends(MENAXHIMI)):
    gjej_produktin(db, produkt_id)
    db.execute("DELETE FROM produktet WHERE id = %s", (produkt_id,))   # 409 nëse ka shitje ose furnizime


@router.post("/produktet/{produkt_id}/furnizim")
def furnizim(produkt_id: int, f: Furnizimi, db=Depends(get_db), p=Depends(FURNIZIMI)):
    # Stoku dhe historiku ruhen në të njëjtin transaksion.
    r = db.execute("UPDATE produktet SET stoku = stoku + %s WHERE id = %s RETURNING stoku",
                   (f.sasia, produkt_id)).fetchone()
    if r is None:
        raise HTTPException(404, "Produkti nuk u gjet")
    db.execute("""INSERT INTO furnizimet (produkt_id, sasia, perdoruesi_id, furnitor_id)
                  VALUES (%s, %s, %s, %s)""", (produkt_id, f.sasia, p["id"], f.furnitor_id))
    db.commit()
    kafka_ngjarjet.dergo("furnizim", produkt_id, f.sasia, r["stoku"])
    return gjej_produktin(db, produkt_id)


@router.get("/furnizimet")
def furnizimet(nga: date | None = None, deri: date | None = None, produkt_id: int | None = None,
               furnitor_id: int | None = None, eksporto: bool = False,
               faqja: int = Query(1, ge=1), db=Depends(get_db), p=Depends(FURNIZIMI)):
    """Depoisti sheh hyrjet e veta. Menaxheri dhe administratori shohin të gjitha hyrjet."""
    if nga and deri and nga > deri:
        raise HTTPException(422, "Data e fillimit nuk mund të jetë pas datës së fundit")
    madhesia = 50
    v = {"uid": p["id"] if p["roli"] == DEPOIST else None, "produkti": produkt_id,
         "nga": nga, "deri": deri, "furnitori": furnitor_id, "kufiri": madhesia, "fillimi": (faqja - 1) * madhesia}
    filtri = """WHERE (%(uid)s::int IS NULL OR f.perdoruesi_id = %(uid)s)
                  AND (%(produkti)s::int IS NULL OR f.produkt_id = %(produkti)s)
                  AND (%(furnitori)s::int IS NULL OR f.furnitor_id = %(furnitori)s)
                  AND (%(nga)s::date IS NULL OR f.data >= %(nga)s)
                  AND (%(deri)s::date IS NULL OR f.data < %(deri)s::date + 1)"""
    pyetja = f"""
        SELECT f.*, pr.sku, pr.emri AS produkti, u.username AS perdoruesi, fr.emri AS furnitori
        FROM furnizimet f
        JOIN produktet pr ON pr.id = f.produkt_id
        JOIN perdoruesit u ON u.id = f.perdoruesi_id
        LEFT JOIN furnitoret fr ON fr.id = f.furnitor_id
        {filtri}
        ORDER BY f.data DESC, f.id DESC"""
    if eksporto:
        kolonat = {"data": "Data", "sku": "SKU", "produkti": "Produkti", "furnitori": "Furnitori",
                   "sasia": "Sasia", "perdoruesi": "Regjistruar nga"}
        return eksporto_csv("furnizimet", kolonat, db.execute(pyetja, v))
    totali = db.execute(f"""SELECT COUNT(*) AS numri, COALESCE(SUM(f.sasia), 0) AS njesite
                            FROM furnizimet f {filtri}""", v).fetchone()
    hyrjet = db.execute(pyetja + " LIMIT %(kufiri)s OFFSET %(fillimi)s", v).fetchall()
    return {"furnizimet": hyrjet, "totali": totali, "per_faqe": madhesia}
