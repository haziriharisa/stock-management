import uuid

from fastapi import APIRouter, Depends, HTTPException

from app import kafka_ngjarjet
from app.auth import PUNONJES, SHITJA
from app.db import get_db
from app.eksporti import eksporto_csv
from app.routes.produktet import gjej_produktin
from app.routes.raportet import pastro_cache
from app.schemas import Fatura, Shitja

router = APIRouter(tags=["Shitjet"])


@router.post("/shitjet", status_code=201)
def shit(s: Fatura | Shitja, db=Depends(get_db), p=Depends(SHITJA)):
    """Pranon një faturë me disa artikuj ose formatin e vjetër me një produkt."""
    artikujt = s.artikujt if isinstance(s, Fatura) else [s]
    fatura = f"APP-{uuid.uuid4().hex[:16].upper()}"
    rreshtat = []
    ngjarjet = []

    # Rendi i njëjtë i produkteve shmang bllokimin mes faturave paralele.
    # Nëse dështon një artikull, PostgreSQL anulon tërë faturën.
    with db.transaction():
        for a in sorted(artikujt, key=lambda x: x.produkt_id):
            r = db.execute("""UPDATE produktet SET stoku = stoku - %(sasia)s
                              WHERE id = %(produkt_id)s AND stoku >= %(sasia)s
                              RETURNING stoku, cmimi""", a.model_dump()).fetchone()
            if r is None:
                produkti = gjej_produktin(db, a.produkt_id)
                raise HTTPException(409, f"Stok i pamjaftueshëm për {produkti['emri']}. Në stok janë {produkti['stoku']} copë.")
            shitja = db.execute("""INSERT INTO shitjet (fatura, produkt_id, sasia, cmimi, burimi, perdoruesi_id)
                                   VALUES (%s, %s, %s, %s, 'aplikacioni', %s) RETURNING *""",
                                (fatura, a.produkt_id, a.sasia, r["cmimi"], p["id"])).fetchone()
            rreshtat.append(shitja)
            ngjarjet.append((a.produkt_id, a.sasia, r["stoku"]))

    # Kafka njoftohet vetëm pasi janë ruajtur të gjitha ndryshimet.
    pastro_cache()
    for produkt_id, sasia, stoku in ngjarjet:
        kafka_ngjarjet.dergo("shitje", produkt_id, sasia, stoku)
    if isinstance(s, Shitja):
        return rreshtat[0]
    totali = sum(r["sasia"] * r["cmimi"] for r in rreshtat)
    return {"fatura": fatura, "artikujt": rreshtat, "totali": totali}


@router.get("/shitjet")
def shitjet(eksporto: bool = False, db=Depends(get_db), p=Depends(SHITJA)):
    """Ekrani tregon 50 faturat e fundit të plota. CSV përfshin gjithë historikun e lejuar."""
    uid = p["id"] if p["roli"] == PUNONJES else None
    filtri = "(%(uid)s::int IS NULL OR s.perdoruesi_id = %(uid)s)"
    pyetja = f"""
        SELECT s.id, s.fatura, s.data, s.sasia, s.cmimi, s.sasia * s.cmimi AS vlera, s.burimi,
               pr.sku, pr.emri AS produkti, u.username AS shitesi
        FROM shitjet s
        JOIN produktet pr ON pr.id = s.produkt_id
        LEFT JOIN perdoruesit u ON u.id = s.perdoruesi_id
        WHERE {filtri}"""
    if not eksporto:
        pyetja += f""" AND s.fatura IN (
            SELECT s.fatura FROM shitjet s WHERE {filtri}
            GROUP BY s.fatura ORDER BY MAX(s.data) DESC, MAX(s.id) DESC LIMIT 50)"""
    rezultatet = db.execute(pyetja + " ORDER BY s.data DESC, s.id DESC", {"uid": uid})
    if eksporto:
        kolonat = {"data": "Data", "fatura": "Fatura", "sku": "SKU", "produkti": "Produkti",
                   "sasia": "Sasia", "cmimi": "Çmimi (EUR)", "vlera": "Vlera (EUR)",
                   "burimi": "Burimi", "shitesi": "Shitësi"}
        return eksporto_csv("shitjet", kolonat, rezultatet)
    return rezultatet.fetchall()
