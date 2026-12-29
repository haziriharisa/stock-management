"""Shtresa e të dhënave: lidhja me PostgreSQL dhe krijimi i skemës."""
import os
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.auth import ROLET, hash_fjalekalimi

DOSJA = Path(__file__).parent


def adresa() -> str:
    """Kredencialet lexohen nga variablat e mjedisit (.env), kurrë nga kodi."""
    e = os.environ
    return make_conninfo(host=e["POSTGRES_HOST"], port=e.get("POSTGRES_PORT", "5432"), dbname=e["POSTGRES_DB"],
                         user=e["POSTGRES_USER"], password=e["POSTGRES_PASSWORD"])


# Pool: lidhjet ripërdoren në vend që të hapet një lidhje e re për çdo kërkesë.
pool = ConnectionPool(adresa(), min_size=1, max_size=10, kwargs={"row_factory": dict_row}, open=False)


def get_db():
    """Një lidhje për çdo kërkesë HTTP. Në fund bën COMMIT; nëse ndodh gabim, ROLLBACK."""
    with pool.connection() as conn:
        yield conn


def lidhu() -> psycopg.Connection:
    """Lidhje e veçantë për procese që nuk janë kërkesa HTTP (p.sh. konsumatori i Kafka-s)."""
    return psycopg.connect(adresa(), row_factory=dict_row, autocommit=True)


def krijo_skemen() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(42)")    # dy replika të API-së nuk e krijojnë njëkohësisht
        krijohen_furnitoret = conn.execute("SELECT to_regclass('furnitoret') IS NULL AS e_re").fetchone()["e_re"]
        conn.execute((DOSJA / "skema.sql").read_text(encoding="utf-8"))
        if krijohen_furnitoret:
            conn.execute((DOSJA / "furnitoret_demo.sql").read_text(encoding="utf-8"))
        if conn.execute("SELECT count(*) AS n FROM kategorite").fetchone()["n"] == 0:
            conn.execute((DOSJA / "te_dhenat.sql").read_text(encoding="utf-8"))
        for roli in ROLET:     # një llogari demo për çdo rol, me fjalëkalimin nga .env
            fjalekalimi = os.environ.get(f"DEMO_PASSWORD_{roli.upper()}")
            if fjalekalimi:
                conn.execute("""INSERT INTO perdoruesit (username, password_hash, roli) VALUES (%s, %s, %s)
                                ON CONFLICT (username) DO NOTHING""",
                             (roli, hash_fjalekalimi(fjalekalimi), roli))
