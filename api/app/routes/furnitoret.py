from fastapi import APIRouter, Depends, HTTPException

from app.auth import DEPOIST, FURNIZIMI, MENAXHIMI
from app.db import get_db
from app.schemas import Furnitori

router = APIRouter(tags=["Furnitorët"])


@router.get("/furnitoret")
def furnitoret(db=Depends(get_db), p=Depends(FURNIZIMI)):
    # Për regjistrimin në depo mjaftojnë emrat.
    if p["roli"] == DEPOIST:
        return db.execute("SELECT id, emri FROM furnitoret ORDER BY emri").fetchall()
    return db.execute("SELECT * FROM furnitoret ORDER BY emri").fetchall()


@router.post("/furnitoret", status_code=201)
def shto_furnitor(f: Furnitori, db=Depends(get_db), _=Depends(MENAXHIMI)):
    return db.execute("""INSERT INTO furnitoret (emri, email, telefoni, adresa)
                         VALUES (%(emri)s, %(email)s, %(telefoni)s, %(adresa)s) RETURNING *""",
                      f.model_dump()).fetchone()


@router.put("/furnitoret/{furnitor_id}")
def ndrysho_furnitor(furnitor_id: int, f: Furnitori, db=Depends(get_db), _=Depends(MENAXHIMI)):
    r = db.execute("""UPDATE furnitoret SET emri = %(emri)s, email = %(email)s,
                         telefoni = %(telefoni)s, adresa = %(adresa)s WHERE id = %(id)s RETURNING *""",
                   {**f.model_dump(), "id": furnitor_id}).fetchone()
    if not r:
        raise HTTPException(404, "Furnitori nuk u gjet")
    return r


@router.delete("/furnitoret/{furnitor_id}", status_code=204)
def fshij_furnitor(furnitor_id: int, db=Depends(get_db), _=Depends(MENAXHIMI)):
    if db.execute("SELECT 1 FROM furnizimet WHERE furnitor_id = %s LIMIT 1", (furnitor_id,)).fetchone():
        raise HTTPException(409, "Ky furnitor ka furnizime të regjistruara dhe nuk mund të fshihet")
    if not db.execute("DELETE FROM furnitoret WHERE id = %s", (furnitor_id,)).rowcount:
        raise HTTPException(404, "Furnitori nuk u gjet")
