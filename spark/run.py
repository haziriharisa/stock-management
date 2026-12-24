"""Procesi batch: (1) gjeneron historikun nëse mungon, (2) ETL me Spark për çdo CSV në /data,
(3) FP-Growth, (4) trajnimi i modelit ML. Rezultatet ruhen në tabelën `ekzekutimet`.

Nisja: docker compose run --rm spark
"""
import json
import os
import time
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pyspark.sql import SparkSession

import etl
import ml
from gjenero import gjenero

DOSJA = Path(os.environ.get("DATA_DIR", "/data"))


def lidhu() -> psycopg.Connection:
    e = os.environ
    adresa = make_conninfo(host=e["POSTGRES_HOST"], port=e.get("POSTGRES_PORT", "5432"), dbname=e["POSTGRES_DB"],
                           user=e["POSTGRES_USER"], password=e["POSTGRES_PASSWORD"])
    for _ in range(60):         # prit derisa API-ja të krijojë tabelat
        try:
            conn = psycopg.connect(adresa, row_factory=dict_row, autocommit=True)
            conn.execute("SELECT 1 FROM produktet LIMIT 1")
            return conn
        except psycopg.Error:
            time.sleep(3)
    raise SystemExit("Baza nuk u bë gati")


def ruaj(conn: psycopg.Connection, lloji: str, rezultati: dict) -> None:
    conn.execute("INSERT INTO ekzekutimet (lloji, rezultati) VALUES (%s, %s)", (lloji, Jsonb(rezultati)))
    print(f"[{lloji}] {json.dumps(rezultati, ensure_ascii=False)}", flush=True)


def main() -> None:
    conn = lidhu()
    historiku = DOSJA / "shitjet_historike.csv"
    if not historiku.exists():
        cmimet = {r["sku"]: float(r["cmimi"]) for r in conn.execute("SELECT sku, cmimi FROM produktet")}
        print(f"U gjeneruan {gjenero(cmimet, str(historiku))} rreshta në {historiku}", flush=True)

    spark = (SparkSession.builder.master("local[*]").appName("stockflow")
             .config("spark.sql.shuffle.partitions", "4").config("spark.ui.enabled", "false")
             .config("spark.sql.legacy.timeParserPolicy", "CORRECTED").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")

    for skedari in sorted(DOSJA.glob("*.csv")):
        fillimi = time.perf_counter()
        rezultati = etl.ekzekuto(spark, conn, str(skedari))
        rezultati["sekonda"] = round(time.perf_counter() - fillimi, 1)
        ruaj(conn, "etl", rezultati)

    fillimi = time.perf_counter()
    rregulla = etl.produktet_bashke(spark, conn)
    ruaj(conn, "fp-growth", {"rregulla": rregulla, "sekonda": round(time.perf_counter() - fillimi, 1)})

    fillimi = time.perf_counter()
    rezultati = ml.ekzekuto(conn)
    rezultati["sekonda"] = round(time.perf_counter() - fillimi, 1)
    ruaj(conn, "ml", rezultati)
    spark.stop()
    print("Përpunimi përfundoi.", flush=True)


if __name__ == "__main__":
    main()
