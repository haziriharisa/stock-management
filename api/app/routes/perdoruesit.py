from fastapi import APIRouter, Depends, HTTPException

from app.auth import VETEM_ADMINI, hash_fjalekalimi, kontrollo_fjalekalimin, krijo_token, perdoruesi_aktual
from app.db import get_db
from app.schemas import Hyrja, PerdoruesiRi


router = APIRouter(tags=["Kyçja dhe përdoruesit"])


@router.post("/hyrje")
def hyrje(t: Hyrja, db=Depends(get_db)):
    p = db.execute("SELECT * FROM perdoruesit WHERE username = %s", (t.username,)).fetchone()
    if p is None or not kontrollo_fjalekalimin(t.password, p["password_hash"]):
        raise HTTPException(401, "Emri ose fjalëkalimi është i gabuar")    # i njëjti mesazh në të dy rastet
    return {"token": krijo_token(p), "username": p["username"], "roli": p["roli"]}


@router.get("/une")
def une(p=Depends(perdoruesi_aktual)):
    return p


# ---------- Përdoruesit (vetëm admini) ----------

@router.get("/perdoruesit")
def perdoruesit(db=Depends(get_db), _=Depends(VETEM_ADMINI)):
    return db.execute("SELECT id, username, roli FROM perdoruesit ORDER BY id").fetchall()   # pa password_hash


@router.post("/perdoruesit", status_code=201)
def shto_perdorues(u: PerdoruesiRi, db=Depends(get_db), _=Depends(VETEM_ADMINI)):
    return db.execute("""INSERT INTO perdoruesit (username, password_hash, roli) VALUES (%s, %s, %s)
                         RETURNING id, username, roli""", (u.username, hash_fjalekalimi(u.password), u.roli)).fetchone()


@router.delete("/perdoruesit/{perdorues_id}", status_code=204)
def fshij_perdorues(perdorues_id: int, db=Depends(get_db), admini=Depends(VETEM_ADMINI)):
    if perdorues_id == admini["id"]:
        raise HTTPException(400, "Nuk mund ta fshini llogarinë tuaj")
    if db.execute("DELETE FROM perdoruesit WHERE id = %s", (perdorues_id,)).rowcount == 0:
        raise HTTPException(404, "Përdoruesi nuk u gjet")      # me shitje ose furnizime → 409 (çelësi i huaj)
