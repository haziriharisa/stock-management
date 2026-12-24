"""Testet e ETL-së (Spark) dhe të ML-së. Nuk kërkojnë bazë të dhënash.

Nisja: docker compose -f docker-compose.test.yml run --rm spark-teste
"""
import numpy as np
import pandas as pd
import pytest
from pyspark.sql import SparkSession

from etl import KOLONAT, pastro
from ml import HORIZONTI, klasa_abc, parashiko, rekomandimi


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[1]").config("spark.ui.enabled", "false")
         .config("spark.sql.legacy.timeParserPolicy", "CORRECTED").getOrCreate())
    yield s
    s.stop()


# hyrja → arsyeja e pritur (None = rreshti pranohet)
RASTET = [
    (["T1", "F1", "2026-12-01 10:00:00", "USH-001", "2", "0.85"], None),
    (["T2", "F1", "01/12/2026 10:00", " ush-002 ", "1", "1,15"], None),          # normalizohet dhe pranohet
    (["T1", "F1", "2026-12-01 10:00:00", "USH-001", "2", "0.85"], "dyfishim"),
    (["T3", "F2", "2026-13-45 10:00:00", "USH-001", "1", "0.85"], "datë e pavlefshme"),
    (["T4", "F2", "2099-01-01 10:00:00", "USH-001", "1", "0.85"], "datë në të ardhmen"),
    (["T5", "F2", "2026-12-01 10:00:00", "USH-001", "-2", "0.85"], "sasi e pavlefshme"),
    (["T6", "F2", "2026-12-01 10:00:00", "USH-001", "dy", "0.85"], "sasi e pavlefshme"),
    (["T7", "F2", "2026-12-01 10:00:00", "USH-001", "1", "0"], "çmim i pavlefshëm"),
    (["T8", "F2", "2026-12-01 10:00:00", "XXX-999", "1", "0.85"], "SKU e panjohur"),
    (["T9", "F2", "2026-12-01 10:00:00", "", "1", "0.85"], "fushë e zbrazët"),
]


def test_pastrimi_gjen_cdo_gabim(spark):
    df = spark.createDataFrame([r for r, _ in RASTET], KOLONAT)
    produktet = spark.createDataFrame([("USH-001", 1), ("USH-002", 2)], "sku string, produkt_id int")
    rezultati = pastro(df, produktet, "2026-12-24").orderBy("_rendi").collect()
    assert [r["arsyeja"] for r in rezultati] == [a for _, a in RASTET]
    rreshti_2 = rezultati[1]
    assert rreshti_2["sku"] == "USH-002" and rreshti_2["produkt_id"] == 2
    assert float(rreshti_2["cmimi_n"]) == 1.15 and str(rreshti_2["koha"]) == "2026-12-01 10:00:00"


def test_klasa_abc():
    # 80 + 15 + 4 + 1 = 100 → A, B, C, C ; produkti pa të ardhura → C
    te_ardhurat = pd.Series({1: 80.0, 2: 15.0, 3: 4.0, 4: 1.0, 5: 0.0})
    assert klasa_abc(te_ardhurat).tolist() == ["A", "B", "C", "C", "C"]


def test_rekomandimi():
    assert rekomandimi(40.2, pragu=10, stoku=20) == 31      # 40.2 + 10 − 20 → 31 (rrumbullakim lart)
    assert rekomandimi(5, pragu=10, stoku=100) == 0         # stok i mjaftueshëm → 0


def test_parashikimi_kap_kerkesen_e_qendrueshme():
    # produkti 1 shet 2 copë në ditë, produkti 2 shet 10 → parashikimi ≈ 56 dhe ≈ 280 për 28 ditë
    tabela = np.array([[2.0] * 200, [10.0] * 200])
    parashikimi, metrikat = parashiko(tabela)
    assert parashikimi == pytest.approx([2 * HORIZONTI, 10 * HORIZONTI], rel=0.01)
    assert metrikat["mae_modeli"] < 1


def test_parashikimi_kerkon_histori_te_mjaftueshme():
    with pytest.raises(ValueError):
        parashiko(np.ones((2, 100)))
