"""Përpunimi i vazhdueshëm (stream): lexon ngjarjet nga Kafka dhe hap/mbyll alarmet e stokut.

Nisja: python -m app.consumer
"""
import json
import logging
import os
import time

import psycopg
from confluent_kafka import Consumer

from app.db import lidhu
from app.kafka_ngjarjet import TEMA

log = logging.getLogger("konsumatori")
INTERVALI_SEKONDA = 30


def kontrollo_stokun(conn: psycopg.Connection, produkt_id: int) -> str:
    """Hap alarm kur stoku <= pragu; e mbyll kur stoku kalon pragun. Kthen çfarë ndodhi."""
    p = conn.execute("SELECT stoku, pragu_min FROM produktet WHERE id = %s", (produkt_id,)).fetchone()
    if p is None:
        return "produkt i panjohur"
    if p["stoku"] <= p["pragu_min"]:
        u = conn.execute("""INSERT INTO alarmet (produkt_id, stoku) VALUES (%s, %s)
                            ON CONFLICT (produkt_id) WHERE mbyllur IS NULL DO NOTHING""", (produkt_id, p["stoku"]))
        return "alarm i hapur" if u.rowcount else "alarmi ishte hapur"
    u = conn.execute("UPDATE alarmet SET mbyllur = localtimestamp WHERE produkt_id = %s AND mbyllur IS NULL",
                     (produkt_id,))
    return "alarm i mbyllur" if u.rowcount else "në rregull"


def kontrollo_te_gjitha(conn: psycopg.Connection) -> None:
    """Krahason alarmet me stokun aktual edhe kur mungon një ngjarje."""
    for r in conn.execute("SELECT id FROM produktet").fetchall():
        kontrollo_stokun(conn, r["id"])


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    while True:     # prit derisa baza dhe tabelat të jenë gati
        try:
            conn = lidhu()
            kontrollo_te_gjitha(conn)
            break
        except psycopg.Error:
            log.info("baza ende nuk është gati; provoj pas 3 s")
            time.sleep(3)

    consumer = Consumer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP"], "group.id": "alarmet",
                         "auto.offset.reset": "earliest", "allow.auto.create.topics": True,
                         "topic.metadata.refresh.interval.ms": 5000})    # e gjen shpejt temën kur krijohet
    consumer.subscribe([TEMA])
    log.info("duke dëgjuar temën %s", TEMA)
    degjo(consumer, conn)


def degjo(consumer, conn):
    kontrolli_tjeter = time.monotonic() + INTERVALI_SEKONDA
    while True:
        # Kontrollo edhe nëse nuk vijnë mesazhe ose Kafka jep gabime.
        if time.monotonic() >= kontrolli_tjeter:
            kontrollo_te_gjitha(conn)
            kontrolli_tjeter = time.monotonic() + INTERVALI_SEKONDA
        msg = consumer.poll(1.0)
        if msg is None:
            continue
        if msg.error():
            log.warning("kafka: %s", msg.error())
            time.sleep(1)
            continue
        try:
            ngjarja = json.loads(msg.value())
            rezultati = kontrollo_stokun(conn, int(ngjarja["produkt_id"]))
            log.info("%s → %s", ngjarja, rezultati)
        except (ValueError, KeyError, TypeError):
            log.error("mesazh i pavlefshëm u anashkalua: %r", msg.value())


if __name__ == "__main__":
    main()
