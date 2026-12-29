"""Autentikimi (fjalëkalime të hash-uara + JWT) dhe autorizimi sipas roleve."""
import hashlib
import hmac
import os
import secrets
import time

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# Rolet, nga më i fuqishmi te më i kufizuari
ADMIN, MENAXHER, PUNONJES, DEPOIST = "admin", "menaxher", "punonjes", "depoist"
ROLET = (ADMIN, MENAXHER, PUNONJES, DEPOIST)

ITERACIONE = 200_000      # PBKDF2: sa më shumë përsëritje, aq më i ngadaltë sulmi me provë
ORET_E_TOKENIT = 8


def sekreti() -> str:
    s = os.environ.get("JWT_SECRET", "")
    if len(s) < 32:
        raise RuntimeError("JWT_SECRET mungon ose është më i shkurtër se 32 karaktere")
    return s


def hash_fjalekalimi(fjalekalimi: str) -> str:
    """Ruhet vetëm "kripa$hash", kurrë fjalëkalimi vetë."""
    kripa = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", fjalekalimi.encode(), kripa, ITERACIONE)
    return f"{kripa.hex()}${h.hex()}"


def kontrollo_fjalekalimin(fjalekalimi: str, ruajtur: str) -> bool:
    kripa, h = ruajtur.split("$")
    prove = hashlib.pbkdf2_hmac("sha256", fjalekalimi.encode(), bytes.fromhex(kripa), ITERACIONE)
    return hmac.compare_digest(prove.hex(), h)      # krahasim në kohë konstante


def krijo_token(perdoruesi: dict) -> str:
    te_dhenat = {"sub": str(perdoruesi["id"]), "username": perdoruesi["username"], "roli": perdoruesi["roli"],
                 "exp": int(time.time()) + ORET_E_TOKENIT * 3600}
    return jwt.encode(te_dhenat, sekreti(), algorithm="HS256")


_bearer = HTTPBearer(auto_error=False)


def perdoruesi_aktual(kredencialet: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    """Varësi (dependency) e FastAPI: çdo rrugë që e përdor kërkon token të vlefshëm."""
    if kredencialet is None:
        raise HTTPException(401, "Duhet të kyçeni")
    try:
        t = jwt.decode(kredencialet.credentials, sekreti(), algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Sesioni ka skaduar ose është i pavlefshëm") from None
    return {"id": int(t["sub"]), "username": t["username"], "roli": t["roli"]}


def lejo(*rolet: str):
    """Krijon një varësi që lejon vetëm rolet e dhëna. P.sh. Depends(lejo(ADMIN, MENAXHER)).
    Roli kontrollohet në server; fshehja e butonave në ndërfaqe nuk mjafton."""
    def kontrollo(perdoruesi: dict = Depends(perdoruesi_aktual)) -> dict:
        if perdoruesi["roli"] not in rolet:
            raise HTTPException(403, "Roli juaj nuk e lejon këtë veprim")
        return perdoruesi
    return kontrollo


# Kush çfarë mund të bëjë (matrica e privilegjeve)
MENAXHIMI = lejo(ADMIN, MENAXHER)                   # produktet, paneli, analizat
FURNIZIMI = lejo(ADMIN, MENAXHER, DEPOIST)          # pranimi i mallit në depo
SHITJA = lejo(ADMIN, MENAXHER, PUNONJES)            # regjistrimi i shitjeve
VETEM_ADMINI = lejo(ADMIN)                          # përdoruesit
