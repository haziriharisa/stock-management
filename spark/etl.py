"""ETL me Apache Spark: Extract (CSV) → Transform (validim, normalizim, deduplikim) → Load (PostgreSQL).
Plus data mining: FP-Growth gjen produktet që blihen bashkë.
"""
from pathlib import Path

import psycopg
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

KOLONAT = ["transaksioni", "fatura", "data", "sku", "sasia", "cmimi"]


def lexo(spark: SparkSession, skedari: str) -> DataFrame:
    """EXTRACT: çdo kolonë lexohet si tekst, që asnjë vlerë e gabuar të mos humbasë pa u vënë re."""
    skema = StructType([StructField(k, StringType()) for k in KOLONAT])
    return spark.read.csv(skedari, header=True, schema=skema)


def pastro(df: DataFrame, produktet: DataFrame, sot: str) -> DataFrame:
    """TRANSFORM: kthen të gjithë rreshtat me kolonën `arsyeja` (NULL = i pranuar)."""
    df = df.withColumn("rreshti", F.concat_ws(",", *[F.coalesce(F.col(k), F.lit("")) for k in KOLONAT]))
    df = df.withColumn("_rendi", F.monotonically_increasing_id())
    for k in KOLONAT:
        df = df.withColumn(k, F.trim(k))

    # Normalizimi: SKU me shkronja të mëdha, dy formate datash, presje dhjetore → pikë
    df = (df.withColumn("sku", F.upper("sku"))
            .withColumn("koha", F.coalesce(F.to_timestamp("data", "yyyy-MM-dd HH:mm:ss"),
                                           F.to_timestamp("data", "dd/MM/yyyy HH:mm")))
            .withColumn("sasia_n", F.when(F.col("sasia").rlike(r"^\d{1,6}$"), F.col("sasia").cast("int")))
            .withColumn("cmimi_n", F.regexp_replace("cmimi", ",", ".").cast("decimal(10,2)")))

    # Lidhja me produktet (tabelë e vogël → broadcast join, pa lëvizje të të dhënave në rrjet)
    df = df.join(F.broadcast(produktet), "sku", "left")

    mungon = F.lit(False)
    for k in KOLONAT:
        mungon = mungon | F.col(k).isNull() | (F.col(k) == "")
    df = df.withColumn("arsyeja",
                       F.when(mungon, "fushë e zbrazët")
                        .when(F.col("koha").isNull(), "datë e pavlefshme")
                        .when(F.to_date("koha") > F.lit(sot).cast("date"), "datë në të ardhmen")
                        .when(F.col("sasia_n").isNull() | (F.col("sasia_n") <= 0), "sasi e pavlefshme")
                        .when(F.col("cmimi_n").isNull() | (F.col("cmimi_n") <= 0), "çmim i pavlefshëm")
                        .when(F.col("produkt_id").isNull(), "SKU e panjohur"))

    # Deduplikimi: nga rreshtat e vlefshëm me të njëjtin transaksion mbetet vetëm i pari
    dritarja = Window.partitionBy("transaksioni", F.col("arsyeja").isNull()).orderBy("_rendi")
    df = df.withColumn("_nr", F.row_number().over(dritarja))
    return df.withColumn("arsyeja", F.when(F.col("arsyeja").isNull() & (F.col("_nr") > 1), "dyfishim")
                                     .otherwise(F.col("arsyeja")))


def ngarko(conn: psycopg.Connection, te_pranuara: list, te_refuzuara: list, emri: str) -> int:
    """LOAD: në një transaksion të vetëm. Transaksionet që janë ngarkuar më parë anashkalohen,
    prandaj ri-ekzekutimi i të njëjtit skedar nuk krijon dyfishime."""
    with conn.transaction():
        conn.execute("CREATE TEMP TABLE tmp (LIKE shitjet INCLUDING DEFAULTS) ON COMMIT DROP")
        with conn.cursor().copy("COPY tmp (transaksioni, fatura, data, produkt_id, sasia, cmimi, burimi) "
                                "FROM STDIN") as copy:
            for r in te_pranuara:
                copy.write_row((*r, "importi"))
        shtuar = conn.execute("""INSERT INTO shitjet (transaksioni, fatura, data, produkt_id, sasia, cmimi, burimi)
                                 SELECT transaksioni, fatura, data, produkt_id, sasia, cmimi, burimi FROM tmp
                                 ON CONFLICT (transaksioni) DO NOTHING""").rowcount
        conn.execute("DELETE FROM refuzimet WHERE skedari = %s", (emri,))
        with conn.cursor().copy("COPY refuzimet (skedari, arsyeja, rreshti) FROM STDIN") as copy:
            for arsyeja, rreshti in te_refuzuara:
                copy.write_row((emri, arsyeja, rreshti))
    return shtuar


def ekzekuto(spark: SparkSession, conn: psycopg.Connection, skedari: str) -> dict:
    produktet = spark.createDataFrame([(r["sku"], r["id"]) for r in conn.execute("SELECT sku, id FROM produktet")],
                                      "sku string, produkt_id int")
    sot = str(conn.execute("SELECT current_date AS d").fetchone()["d"])
    rezultati = pastro(lexo(spark, skedari), produktet, sot).cache()

    # Agregim me Spark: sa rreshta për secilën arsye refuzimi
    numrat = {r["arsyeja"]: r["count"] for r in rezultati.groupBy("arsyeja").count().collect()}
    te_pranuara = rezultati.where("arsyeja IS NULL").select(
        "transaksioni", "fatura", F.date_format("koha", "yyyy-MM-dd HH:mm:ss"), "produkt_id", "sasia_n",
        "cmimi_n").collect()
    te_refuzuara = rezultati.where("arsyeja IS NOT NULL").select("arsyeja", "rreshti").collect()
    rezultati.unpersist()

    shtuar = ngarko(conn, te_pranuara, te_refuzuara, Path(skedari).name)
    te_pranuar = numrat.pop(None, 0)
    return {"skedari": Path(skedari).name, "lexuar": te_pranuar + sum(numrat.values()), "pranuar": te_pranuar,
            "shtuar_te_reja": shtuar, "ishin_ngarkuar_me_pare": te_pranuar - shtuar,
            "refuzuar": dict(sorted(numrat.items()))}


def produktet_bashke(spark: SparkSession, conn: psycopg.Connection) -> int:
    """DATA MINING: FP-Growth mbi faturat. Ruhen rregullat "kush blen A, blen edhe B" me lift > 1.5."""
    from pyspark.ml.fpm import FPGrowth
    rreshtat = conn.execute("SELECT fatura, produkt_id FROM shitjet").fetchall()
    if not rreshtat:
        return 0
    df = spark.createDataFrame([(r["fatura"], r["produkt_id"]) for r in rreshtat], "fatura string, produkt_id int")
    shportat = df.groupBy("fatura").agg(F.collect_set("produkt_id").alias("artikujt"))
    modeli = FPGrowth(itemsCol="artikujt", minSupport=0.005, minConfidence=0.2).fit(shportat)
    rregullat = (modeli.associationRules
                 .where((F.size("antecedent") == 1) & (F.size("consequent") == 1) & (F.col("lift") > 1.5))
                 .select(F.col("antecedent")[0], F.col("consequent")[0], "confidence", "lift").collect())
    with conn.transaction():
        conn.execute("DELETE FROM bashke_blihen")
        for a, b, besueshmeria, lift in rregullat:
            conn.execute("INSERT INTO bashke_blihen VALUES (%s, %s, %s, %s)", (a, b, besueshmeria, lift))
    return len(rregullat)
