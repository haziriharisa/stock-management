"""Dërgimi i ngjarjeve në Kafka sa herë ndryshon stoku (shitje ose furnizim)."""
import json
import logging
import os

from confluent_kafka import KafkaException, Producer

TEMA = "levizjet-e-stokut"
log = logging.getLogger("kafka")
_producer: Producer | None = None


def dergo(lloji: str, produkt_id: int, sasia: int, stoku: int) -> None:
    """Nëse Kafka nuk punon, shitja NUK dështon: ngjarja humbet, por konsumatori
    e kontrollon gjithë stokun sa herë niset, prandaj alarmi nuk humbet përgjithmonë."""
    global _producer
    adresa = os.environ.get("KAFKA_BOOTSTRAP")
    if not adresa:          # në teste Kafka është e çaktivizuar
        return
    try:
        if _producer is None:
            _producer = Producer({"bootstrap.servers": adresa, "message.timeout.ms": 10_000})
        ngjarja = {"lloji": lloji, "produkt_id": produkt_id, "sasia": sasia, "stoku": stoku}
        _producer.produce(TEMA, key=str(produkt_id), value=json.dumps(ngjarja))
        _producer.poll(0)
    except (KafkaException, BufferError):
        log.warning("Kafka e paarritshme; ngjarja %s për produktin %s nuk u dërgua", lloji, produkt_id)
