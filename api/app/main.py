"""Nisja e API-së REST, trajtimi i gabimeve dhe ndërfaqja web. Dokumentacioni te /docs."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.auth import sekreti
from app.db import get_db, krijo_skemen, pool
from app.routes import furnitoret, perdoruesit, produktet, raportet, shitjet

log = logging.getLogger("api")


@asynccontextmanager
async def jeta(app: FastAPI):
    sekreti()           # ndalet menjëherë nëse JWT_SECRET mungon
    pool.open(wait=True, timeout=60)
    krijo_skemen()
    yield
    pool.close()


app = FastAPI(title="StockFlow API", lifespan=jeta)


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
    return JSONResponse({"gabim": "Rekordi lidhet me të dhëna të tjera (p.sh. shitje ose furnizime) ose referenca nuk ekziston"},
                        status_code=409)


@app.exception_handler(Exception)
async def gabim_i_papritur(_: Request, e: Exception):
    log.exception("gabim i papritur")       # detajet vetëm në log, jo te përdoruesi
    return JSONResponse({"gabim": "Gabim i brendshëm i serverit"}, status_code=500)


@app.get("/api/shendeti")
def shendeti(db=Depends(get_db)):
    db.execute("SELECT 1")
    return {"statusi": "ok"}


app.include_router(perdoruesit.router, prefix="/api")
app.include_router(produktet.router, prefix="/api")
app.include_router(furnitoret.router, prefix="/api")
app.include_router(shitjet.router, prefix="/api")
app.include_router(raportet.router, prefix="/api")

# Ndërfaqja (HTML/JS) shërbehet nga e njëjta API. Duhet të jetë e fundit, pas rrugëve /api.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
